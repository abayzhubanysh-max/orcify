"""Orcify-дың Modal-дағы бөлігі: видеокартадағы Gemma 4 және жария сайт шлюзі.

Модель жергілікті нұсқадағыдай: сол GGUF файлы (SHA-256 тексеріледі), сол llama.cpp
нұсқасы, сол контекст. Модельдің жалпыға ашық мекенжайы жоқ, оны тек шлюз шақырады.

backend папкасынан (Modal бөлек орнатылады: pip install modal, modal setup):
    modal run modal_service/service.py::fetch_model      # салмақтар, бір рет
    modal secret create orcify-telegram TELEGRAM_BOT_API_KEY=   # ботсыз нұсқа үшін бос құпия, бір рет
    modal deploy modal_service/service.py                # жариялау
    python modal_service/connect_bot.py                  # жария Telegram-ботты қосу (терезе ашылады)
    modal run modal_service/service.py::bot              # боттың байланысын тексеру
    modal app stop orcify                                # толық тоқтату
"""

from __future__ import annotations

import hashlib
import subprocess
import time
from pathlib import Path

import modal

BACKEND = Path(__file__).resolve().parents[1]
ALIAS = "unsloth/gemma-4-E4B-it-GGUF"
REVISION = "bfc15c382204943c3a8fff0c750b94ae2364d7a3"
MODEL_FILE = "gemma-4-E4B-it-UD-Q4_K_XL.gguf"
MODEL_SHA256 = "3cf61de12daa015ee0f7b68e7b7c541405bf220e1e942bad8b47cab827d7df80"
RELEASE = "https://github.com/ggml-org/llama.cpp/releases/download/b13689/"
LLAMA = {
    "llama-b13689-bin-ubuntu-cuda-12.8-x64.tar.gz": "ffa0bc3461b9b395b26bacfe1eae9510725985e4f11042863e1df27ca1d423c0",
    "cudart-llama-b13689-bin-ubuntu-cuda-12.8-x64.tar.gz": "69ce15cf83e070d65208ad14df7edf9944b88873cf4e4c33c43f17541d2dc512",
}

GPU = "A10"
SLOTS = 4  # қатар жауап беретін сұраныс саны; әрқайсысының контексті 8192
IDLE_S = 120
# Күніне 35 минут карта + тәулік бойы оянып тұрған шлюз = айына ең көбі ~28 $, Modal-дың тегін 30 $-ынан аз.
DAILY_GPU_S = 2100
ORIGINS = ["https://orcify.vercel.app", "http://localhost:4173", "http://127.0.0.1:4173"]
URL = "http://127.0.0.1:8080"

app = modal.App("orcify")
weights = modal.Volume.from_name("orcify-weights", create_if_missing=True)
usage = modal.Dict.from_name("orcify-gpu-usage", create_if_missing=True)
telegram = modal.Secret.from_name("orcify-telegram", required_keys=["TELEGRAM_BOT_API_KEY"])

gemma_image = (
    modal.Image.from_registry("ubuntu:24.04", add_python="3.12")
    .apt_install("ca-certificates", "curl", "libgomp1")
    .run_commands(
        "mkdir -p /opt/llama",
        *(
            f"curl -fsSL -o /tmp/a.tgz {RELEASE}{name} && echo '{sha}  /tmp/a.tgz' | sha256sum -c - "
            "&& tar -xzf /tmp/a.tgz -C /opt/llama && rm /tmp/a.tgz"
            for name, sha in LLAMA.items()
        ),
    )
    .uv_pip_install("httpx>=0.28")
)
site_image = (
    modal.Image.debian_slim(python_version="3.12")
    .uv_pip_install(requirements=[str(BACKEND / "requirements.txt")])
    .env({"PYTHONPATH": "/srv"})
    .add_local_dir(BACKEND / "app", "/srv/app", ignore=["**/__pycache__/**"])
    .add_local_dir(BACKEND / "prompts", "/srv/prompts")
    .add_local_dir(BACKEND / "assets", "/srv/assets")
    .add_local_dir(BACKEND / "templates", "/srv/templates")
)


@app.function(image=modal.Image.debian_slim(python_version="3.12").uv_pip_install("httpx>=0.28"),
              volumes={"/models": weights}, timeout=1800)
def fetch_model() -> str:
    """Салмақтарды Volume-ға бір рет жүктейді. Хэші сәйкес келмесе, файл сақталмайды."""
    import httpx

    target, part = Path("/models") / MODEL_FILE, Path("/models") / (MODEL_FILE + ".part")
    if target.is_file():
        return "already there"
    digest = hashlib.sha256()
    source = f"https://huggingface.co/{ALIAS}/resolve/{REVISION}/{MODEL_FILE}"
    with httpx.stream("GET", source, follow_redirects=True, timeout=60) as reply, part.open("wb") as out:
        reply.raise_for_status()
        for chunk in reply.iter_bytes(8 << 20):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != MODEL_SHA256:
        part.unlink()
        raise RuntimeError("model checksum mismatch")
    part.rename(target)
    weights.commit()
    return "downloaded, checksum ok"


@app.cls(image=gemma_image, gpu=GPU, cpu=2, memory=8192, volumes={"/models": weights.read_only()},
         max_containers=1, scaledown_window=IDLE_S, startup_timeout=300, timeout=180)
@modal.concurrent(max_inputs=SLOTS)
class Gemma:
    @modal.enter()
    def start(self) -> None:
        import httpx

        started = time.monotonic()
        server = next(Path("/opt/llama").rglob("llama-server"))
        # Журнал контейнердің ішінде қалады: сұраныс мәтіні Modal логына түспейді.
        journal = open("/tmp/llama.log", "wb")
        self.process = subprocess.Popen(
            [str(server), "-m", f"/models/{MODEL_FILE}", "--alias", ALIAS, "--host", "127.0.0.1", "--port", "8080",
             "-c", str(8192 * SLOTS), "-np", str(SLOTS), "-ngl", "99", "--reasoning-budget", "0"],
            env={"LD_LIBRARY_PATH": ":".join(sorted({str(p.parent) for p in Path("/opt/llama").rglob("*.so*")}))},
            stdout=journal, stderr=subprocess.STDOUT,
        )
        while True:
            try:
                if httpx.get(URL + "/health", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if self.process.poll() is not None or time.monotonic() - started > 280:
                raise RuntimeError("llama-server failed: " + Path("/tmp/llama.log").read_text(errors="replace")[-3000:])
            time.sleep(0.25)
        self.load_s = round(time.monotonic() - started, 1)
        self.http = httpx.AsyncClient(base_url=URL, timeout=170)

    @modal.method()
    async def chat(self, body: bytes) -> tuple[int, bytes]:
        reply = await self.http.post("/v1/chat/completions", content=body, headers={"Content-Type": "application/json"})
        return reply.status_code, reply.content

    @modal.method()
    def about(self) -> dict[str, str | float]:
        """Қай карта және модель қанша секундта жүктелгені (өлшем хаттамасы үшін)."""
        smi = ["nvidia-smi", "--query-gpu=name,driver_version,memory.used", "--format=csv,noheader"]
        offload = [line for line in Path("/tmp/llama.log").read_text(errors="replace").splitlines() if "offloaded" in line]
        return {"gpu": subprocess.run(smi, capture_output=True, text=True).stdout.strip(), "load_s": self.load_s,
                "offload": offload[-1][-80:] if offload else ""}

    @modal.exit()
    def stop(self) -> None:
        self.process.terminate()


@app.function(image=site_image, secrets=[telegram], timeout=120)
async def bot() -> str:
    """Жария ботты сайт шлюзіне байлайды және күйін қайтарады. Қайта іске қосу қауіпсіз."""
    import httpx

    from app.cloud.telegram import connect
    from app.config import Settings

    url = await modal.Function.from_name("orcify", "site").get_web_url.aio()
    async with httpx.AsyncClient(timeout=20) as http:
        status = (await connect(Settings(telegram_polling=False), http, url)).model_dump_json()
    print(status)
    return status


@app.function(image=site_image, secrets=[telegram], cpu=0.125, memory=512, max_containers=1, scaledown_window=60, timeout=300)
@modal.concurrent(max_inputs=20)
@modal.asgi_app()
def site():
    import httpx
    from pydantic import HttpUrl

    from app.cloud.gateway import create_gateway
    from app.config import Settings

    class ModalTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            try:
                status, content = await Gemma().chat.remote.aio(await request.aread())
            except modal.exception.Error:
                raise httpx.ConnectError("gpu unavailable", request=request) from None
            return httpx.Response(status, content=content, request=request)

    class ModalLedger:
        async def load(self, day: str) -> float:
            return await usage.get.aio(day, 0.0)

        async def save(self, day: str, seconds: float) -> None:
            await usage.put.aio(day, seconds)

    settings = Settings(llm_base_url=HttpUrl("http://gemma/v1"), llm_model=ALIAS, llm_deadline_s=140, telegram_polling=False)
    return create_gateway(settings, ModalTransport(), origins=ORIGINS, ledger=ModalLedger(),
                          daily_gpu_s=DAILY_GPU_S, idle_s=IDLE_S)
