"""3.13-бөлімнің хаттамасы: benchmarks/dataset.json ішіндегі 16 тапсырма осы компьютерде және Modal-да кезектесіп орындалады.

Екі жақта да бір модель файлы, бір llama.cpp нұсқасы, бір құралдар тізімі және бір промпт.
Modal уақытына желі де кіреді: пайдаланушы күтетін уақыт сол.
backend папкасынан, қажет болса ``pip install modal``:

    python modal_service/measure.py [--runs 5] [--work-runs 3]

Нәтиже docs/results/modal_<уақыт>.json файлына жазылады.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx
import modal
from pydantic import BaseModel, HttpUrl

BACKEND = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BACKEND), str(BACKEND / "scripts")]

from app.config import Settings  # noqa: E402
from app.core.hr_service import HrService  # noqa: E402
from app.core.llm_client import ChatMessage, LLMClient, LLMError, build_http_client  # noqa: E402
from app.core.prompts import PromptLoader  # noqa: E402
from app.core.smm_service import COPY_PROMPT  # noqa: E402
from app.schemas.smm import PostCopySchema  # noqa: E402
from benchmark import tool_choice_model  # noqa: E402

RESULTS = BACKEND.parent / "docs" / "results"
POST = "Жаңа кофехананың ашылуы туралы пост жаса. Алғашқы аптада 20% жеңілдік, мекенжай Абай 10."
PLAN = "Кофехананы екі аптада ашуға дайындау жоспарын құр: жабдық, мәзір, қызметкер, жарнама."


class ModalTransport(httpx.AsyncBaseTransport):
    def __init__(self, gemma: object) -> None:
        self._gemma = gemma

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        status, content = await self._gemma.chat.remote.aio(await request.aread())  # type: ignore[attr-defined]
        return httpx.Response(status, content=content, request=request)


class Call(BaseModel):
    place: str
    kind: str
    run: int
    ok: bool
    correct: bool | None = None
    latency_ms: int
    completion_tokens: int = 0
    server_ms: int | None = None
    error_code: str | None = None


def summary(calls: list[Call]) -> dict[str, float | int]:
    done = sorted(c.latency_ms for c in calls if c.ok)
    judged = [c.correct for c in calls if c.correct is not None]
    return {
        "n": len(calls), "failed": len(calls) - len(done), "correct": sum(judged), "judged": len(judged),
        "median_ms": round(statistics.median(done)) if done else 0, "min_ms": done[0] if done else 0,
        "max_ms": done[-1] if done else 0,
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--work-runs", type=int, default=3)
    args = parser.parse_args()
    settings = Settings(telegram_polling=False)
    prompts = PromptLoader(settings.prompts_dir)
    data = json.loads((BACKEND / "benchmarks" / "dataset.json").read_text(encoding="utf-8"))
    tools = data["tool_catalog"]
    choice = tool_choice_model([t["name"] for t in tools])
    system = prompts.load("tool_selector", tools="\n".join(f"- {t['name']}: {t['description']}" for t in tools))

    gemma = modal.Cls.from_name("orcify", "Gemma")()
    started = time.monotonic()
    about = await gemma.about.remote.aio()
    ready_s = round(time.monotonic() - started, 1)
    print("modal ready in", ready_s, "s", about, flush=True)

    cloud = settings.model_copy(update={"llm_base_url": HttpUrl("http://gemma/v1")})
    calls: list[Call] = []
    async with build_http_client(settings) as near, build_http_client(cloud, ModalTransport(gemma)) as far:
        places = {"local": LLMClient(settings, near), "modal": LLMClient(cloud, far)}

        async def one(place: str, kind: str, run: int, messages: list[ChatMessage], schema: type[BaseModel], gold: str | None) -> None:
            begin = time.monotonic()
            try:
                r = await places[place].structured(messages, schema, stage="measure")
                calls.append(Call(
                    place=place, kind=kind, run=run, ok=True, latency_ms=r.stats.latency_ms,
                    correct=None if gold is None else getattr(r.data, "tool") == gold,
                    completion_tokens=r.stats.completion_tokens,
                    server_ms=(r.stats.server_prompt_ms or 0) + (r.stats.server_predicted_ms or 0),
                ))
            except LLMError as exc:
                calls.append(Call(place=place, kind=kind, run=run, ok=False, correct=None if gold is None else False,
                                  latency_ms=round((time.monotonic() - begin) * 1000), error_code=exc.code))
            print(place, kind, run, calls[-1].latency_ms, "ms", calls[-1].correct, flush=True)

        for run in range(1, args.runs + 1):
            for item in data["tool_selection"]:
                messages = [ChatMessage(role="system", content=system), ChatMessage(role="user", content=item["text"])]
                for place in ("local", "modal"):
                    await one(place, "tool_choice", run, messages, choice, item["tool"])
        copy = [ChatMessage(role="system", content=prompts.load(COPY_PROMPT)), ChatMessage(role="user", content=POST)]
        for run in range(1, args.work_runs + 1):
            for place in ("local", "modal"):
                await one(place, "post", run, copy, PostCopySchema, None)
                begin = time.monotonic()
                plan = await HrService(places[place], prompts).plan(PLAN)
                calls.append(Call(place=place, kind="plan", run=run, ok=bool(plan.issues),
                                  latency_ms=round((time.monotonic() - begin) * 1000)))
                print(place, "plan", run, calls[-1].latency_ms, "ms", flush=True)

    table = {f"{place}/{kind}": summary([c for c in calls if (c.place, c.kind) == (place, kind)])
             for kind in ("tool_choice", "post", "plan") for place in ("local", "modal")}
    out = RESULTS / f"modal_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps({"finished_at": datetime.now().isoformat(timespec="seconds"), "model": settings.llm_model,
                               "modal": about, "modal_ready_s": ready_s, "summary": table,
                               "calls": [c.model_dump() for c in calls]}, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, row in table.items():
        print(name, row)
    print("saved", out.name)


if __name__ == "__main__":
    asyncio.run(main())
