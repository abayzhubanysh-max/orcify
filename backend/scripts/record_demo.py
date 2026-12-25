"""Жария демо-сайтқа арналған жазба: нағыз Gemma жауаптары мысал тапсырмалармен бір рет жазылады.

Оқшау қоймалармен жұмыс істейді (пайдаланушының тақтасы, посттары және Telegram-чаты қозғалмайды).
Әр жауап бірден сақталады, сондықтан үзілген жазба сол жерінен жалғасады.

    python scripts/record_demo.py <жұмыс папкасы> ../frontend/demo
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import httpx  # noqa: E402
from PIL import Image  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

FRONTEND = BACKEND.parent / "frontend"
SAMPLES = json.loads((FRONTEND / "src" / "lib" / "samples.json").read_text(encoding="utf-8"))


class Recorder:
    def __init__(self, client: httpx.AsyncClient, work: Path) -> None:
        self.client = client
        self.path = work / "recording.json"
        self.docs = work / "docs"
        self.docs.mkdir(exist_ok=True)
        self.data: dict = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def save(self) -> None:
        self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")

    async def call(self, key: str, method: str, url: str, body: object = None) -> object:
        """Модель жауабы: бар болса, қайта сұралмайды."""
        store = self.data.setdefault("answers", {})
        if key not in store:
            begin = time.perf_counter()
            response = await self.client.request(method, url, json=body)
            print(response.status_code, round(time.perf_counter() - begin, 1), "s", key[:60], flush=True)
            if response.status_code >= 400:
                return None
            store[key] = response.json()
            self.save()
        return store[key]

    async def task(self, name: str, body: dict) -> None:
        tasks = self.data.setdefault("tasks", {})
        if name in tasks:
            return
        created = (await self.client.post("/api/tasks", json=body)).json()
        begin, events = time.perf_counter(), []
        async with self.client.stream("GET", created["events_url"]) as stream:
            async for line in stream.aiter_lines():
                if line.startswith("data:"):
                    events.append({"at": round(time.perf_counter() - begin, 2), "data": json.loads(line[5:])})
        last = events[-1]["data"]
        print(last["status"], events[-1]["at"], "s", name, last.get("error"), flush=True)
        if last["status"] != "completed":
            return
        document = (last["result"].get("legal") or {}).get("document")
        if document:
            content = (await self.client.get(document["download_url"])).content
            (self.docs / f"{document['document_id']}.docx").write_bytes(content)
        request = {k: v for k, v in body.items() if k != "attachment"}
        if "attachment" in body:
            request["file"] = body["attachment"]["filename"]
        tasks[name] = {"request": request, "events": events, "board": await self.get("/api/jira/board")}
        self.save()

    async def get(self, url: str) -> object:
        response = await self.client.get(url)
        return response.json() if response.status_code == 200 else None


def finance(filename: str, balance: float) -> dict:
    content = (FRONTEND / "public" / "samples" / filename).read_text(encoding="utf-8")
    return {"text": SAMPLES["finance_task"], "domain": "Finance", "opening_balance": balance,
            "attachment": {"filename": filename, "media_type": "text/csv", "content": content}}


def post(index: int) -> dict:
    sample = SAMPLES["posts"][index]
    return {"text": (SAMPLES["brief"] + sample["text"]).strip(), "domain": "SMM", "post_template": sample["template"]}


async def record(work: Path) -> None:
    settings = Settings(
        _env_file=None, telegram_polling=False, telegram_bot_token="", jira_board_path=work / "board.json",
        posts_dir=work / "posts", finance_reports_dir=work / "reports", finance_budgets_path=work / "budgets.json",
        telegram_chats_path=work / "chats.json", lab_experiments_path=work / "lab.json",
        llm_timeout_s=400, llm_deadline_s=600,
        executor_name="ЖШС «Tau Coffee»", executor_signatory="директор",
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://demo", timeout=None) as client:
            rec = Recorder(client, work)
            seed = {
                "post-menu": post(2), "home-plan": {"text": SAMPLES["assistant"][1]["text"]},
                "legal-1": {"text": SAMPLES["legal"][1]["text"], "domain": "Legal"},
                "finance-year": finance("coffee_demo_12m.csv", 150_000),
                "post-job": post(3), "home-post": {"text": SAMPLES["assistant"][0]["text"]},
            }
            for name, body in seed.items():
                await rec.task(name, body)
            year = next(e["data"]["result"]["finance"]["report_file"]["report_id"]
                        for e in rec.data["tasks"]["finance-year"]["events"] if e["data"].get("result"))
            if "seed" not in rec.data:
                rec.data["seed"] = {"tasks": list(seed), "board": await rec.get("/api/jira/board"), "year": year}
                rec.data["templates"] = await rec.get("/api/posts/templates")
                rec.data["mcp"] = await rec.get("/api/health/mcp")
                for item in rec.data["templates"]:
                    image = await client.get(item["preview_url"])
                    (work / "previews").mkdir(exist_ok=True)
                    (work / "previews" / f"{item['id']}.png").write_bytes(image.content)
                rec.save()
            for question in SAMPLES["scenario"]:
                await rec.call(f"scenario|{question}", "POST", f"/api/finance/reports/{year}/scenario", {"question": question})
            first = await rec.call("detective|", "GET", f"/api/lab/detective/{year}")
            for month in first["months"]:
                found = await rec.call(f"detective|{month}", "GET", f"/api/lab/detective/{year}?month={month}")
            for month in [first["month"], *reversed(first["months"])]:
                found = rec.data["answers"][f"detective|{month}"]
                if found["meaningful"]:
                    await rec.call(f"story|{month}", "POST", f"/api/lab/detective/{year}/story?month={month}")
            for question in SAMPLES["experiment"]:
                await rec.call(f"draft|{question}", "POST", "/api/lab/experiments/draft", {"question": question})
            for question in SAMPLES["council"]:
                said: list = []
                for role in ("finance", "marketing", "legal"):
                    opinion = await rec.call(f"opinion|{role}|{question}", "POST", "/api/lab/council",
                                             {"question": question, "role": role, "report_id": year, "previous": said})
                    said.append(opinion)
                if all(said):
                    await rec.call(f"verdict|{question}", "POST", "/api/lab/council/verdict",
                                   {"question": question, "opinions": said})
            rest = {
                "post-team": post(0), "post-sale": post(1), "post-values": post(4),
                "legal-0": {"text": SAMPLES["legal"][0]["text"], "domain": "Legal"},
                "home-legal": {"text": SAMPLES["assistant"][2]["text"]},
                "plan-0": {"text": SAMPLES["planner"][0]["text"], "domain": "HR"},
                "plan-1": {"text": SAMPLES["planner"][1]["text"], "domain": "HR"},
                "finance-short": finance("transactions_demo.csv", 500_000),
            }
            for name, body in rest.items():
                await rec.task(name, body)
            for offer in SAMPLES["customers"]:
                for batch in range(5):
                    await rec.call(f"customers|{batch}|{offer}", "POST", "/api/lab/customers",
                                   {"offer": offer, "batch": batch})
            rec.data["reports"] = await rec.get("/api/finance/reports")
            rec.data["posts"] = await rec.get("/api/posts")
            histories = {}
            for item in rec.data["reports"]:
                stored = app.state.reports.get(item["file"]["report_id"])
                histories[item["file"]["report_id"]] = [m.model_dump(mode="json") for m in stored.history]
            rec.data["history"] = histories
            rec.save()
    print("DONE", len(rec.data["tasks"]), "tasks", len(rec.data["answers"]), "answers")


def export(work: Path, out: Path) -> None:
    """Жазбаны сайтқа қояды: суреттер JPEG-ке қысылады, сілтемелер /demo/ ішіне бағытталады."""
    files = out / "demo"
    shutil.rmtree(files, ignore_errors=True)
    for folder in ("posts", "templates", "reports", "documents"):
        (files / folder).mkdir(parents=True)
    for source, folder, width in (("posts", "posts", 1080), ("previews", "templates", 540)):
        for path in (work / source).glob("*.png"):
            image = Image.open(path).convert("RGB")
            image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS).save(
                files / folder / f"{path.stem}.jpg", quality=86, optimize=True, progressive=True)
    for path in (work / "reports").glob("*.pdf"):
        shutil.copy(path, files / "reports" / path.name)
    for path in (work / "docs").glob("*.docx"):
        shutil.copy(path, files / "documents" / path.name)
    text = (work / "recording.json").read_text(encoding="utf-8")
    data = json.loads(text)

    def links(value: object) -> object:
        if isinstance(value, dict):
            return {k: links(v) for k, v in value.items()}
        if isinstance(value, list):
            return [links(v) for v in value]
        if not isinstance(value, str) or not value.startswith("/api/"):
            return value
        if value.startswith("/api/posts/templates/"):
            return "/demo/templates/" + value.split("/")[4] + ".jpg"
        if value.startswith("/api/posts/"):
            return value.replace("/api/posts/", "/demo/posts/").replace(".png", ".jpg")
        if value.startswith("/api/documents/"):
            return value.replace("/api/documents/", "/demo/documents/") + ".docx"
        return value.replace("/api/finance/reports/", "/demo/reports/")

    (files / "data.json").write_text(json.dumps(links(data), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    work_dir, out_dir = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    if "--export" not in sys.argv:
        asyncio.run(record(work_dir))
    export(work_dir, out_dir)
