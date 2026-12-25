"""Жария сайт шлюзі: шығын шегі, келушілердің оқшаулығы, бұлтқа жіберілмейтін домендер."""

from __future__ import annotations

import base64
import json
import re

import httpx
import pytest

from app.cloud.budget import GpuBudget, MemoryLedger, MeteredTransport, VisitorLimit
from app.cloud.gateway import create_gateway
from app.config import Settings
from tests.conftest import Handler, chat_response, intent_json, schema_router

SITE = "https://orcify.vercel.app"
POST = {
    "template": "cosmos", "kicker": None, "headline": "Жаңа", "headline_accent": "Дәм", "subtitle": "Бүгін ашылды",
    "cta": None, "handle": "@tau", "caption": "Келіңіз", "hashtags": ["кофе"],
}
PLAN = {
    "epic": "Кофехана ашу",
    "issues": [
        {"summary": "Орын табу", "description": "", "type": "task", "priority": "high", "story_points": 3, "assignee_role": "Жетекші"},
        {"summary": "Мәзір жасау", "description": "", "type": "task", "priority": "medium", "story_points": 2, "assignee_role": "Бариста"},
    ],
}
BASELINE = {"closing_balance": 100000, "forecast": [{"month": "2027-01", "income": 500, "expense": 300, "net": 200, "balance": 100200}]}


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


def client(settings: Settings, handler: Handler, **options: object) -> httpx.AsyncClient:
    app = create_gateway(settings, httpx.MockTransport(handler), origins=[SITE], **options)  # type: ignore[arg-type]
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://site")


def events(text: str) -> list[tuple[str, dict]]:
    return [(kind, json.loads(data)) for kind, data in re.findall(r"event: (\w+)\ndata: (.*)\n\n", text)]


async def test_post_comes_with_its_picture_and_leaves_nothing_behind(settings: Settings) -> None:
    async with client(settings, schema_router({"PostCopySchema": json.dumps(POST)})) as http:
        reply = await http.post("/api/live/task", json={"text": "Ашылу туралы пост", "domain": "SMM"})
    found = events(reply.text)
    kinds = [kind for kind, _ in found]
    assert kinds.count("file") == 1 and kinds.index("file") == len(kinds) - 2
    picture = next(data for kind, data in found if kind == "file")
    last = found[-1][1]
    assert last["status"] == "completed" and last["result"]["smm"]["post"]["image_url"] == picture["url"]
    assert base64.b64decode(picture["data"]).startswith(b"\x89PNG")
    assert not settings.posts_dir.exists() and not settings.jira_board_path.exists()  # type: ignore[union-attr]
    assert "жергілікті" not in reply.text


async def test_each_visitor_starts_with_an_empty_board(settings: Settings) -> None:
    async with client(settings, schema_router({"JiraPlanSchema": json.dumps(PLAN)})) as http:
        for _ in range(2):
            reply = await http.post("/api/live/task", json={"text": "Кофехана ашу жоспары", "domain": "HR"})
            assert events(reply.text)[-1][1]["result"]["issue_key"] == "ORC-1"


@pytest.mark.parametrize("domain", ["Legal", "Finance"])
async def test_contracts_and_statements_are_not_processed_in_the_cloud(settings: Settings, domain: str) -> None:
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.content)["response_format"]["json_schema"]["name"])
        return chat_response(intent_json(domain))

    async with client(settings, handler) as http:
        direct = await http.post("/api/live/task", json={"text": "Шарт жаса", "domain": domain})
        routed = await http.post("/api/live/task", json={"text": "Шарт жаса"})
    assert direct.status_code == 422
    last = events(routed.text)[-1][1]
    assert last["status"] == "failed" and last["error"]["code"] == "local_only"
    assert asked == ["IntentClassificationResult"]


async def test_free_request_is_routed_then_done(settings: Settings) -> None:
    replies = {"IntentClassificationResult": intent_json("SMM"), "PostCopySchema": json.dumps(POST)}
    async with client(settings, schema_router(replies)) as http:
        reply = await http.post("/api/live/task", json={"text": "Жаңа кофехана туралы пост"})
    found = events(reply.text)
    assert found[-1][1]["status"] == "completed"
    assert [d["status"] for _, d in found if "status" in d].count("classifying_intent") == 1


async def test_scenario_is_calculated_from_the_sent_aggregates(settings: Settings) -> None:
    change = {"label": "Бариста", "target": "expense", "direction": "increase", "unit": "money", "value": 50,
              "frequency": "monthly", "start_month": None, "category": None}
    plan = {"changes": [change], "clarification": None}
    async with client(settings, schema_router({"ScenarioPlanSchema": json.dumps(plan)})) as http:
        reply = await http.post("/api/live/scenario", json={"question": "Айына 50 ₸-ге бариста алсам?", "baseline": BASELINE})
    assert reply.status_code == 200 and reply.json()["result"] is not None


async def test_model_failure_is_an_answer_not_a_crash(settings: Settings) -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no gpu", request=request)

    async with client(settings, down) as http:
        lab = await http.post("/api/live/draft", json={"question": "Баға өссе?"})
        task = await http.post("/api/live/task", json={"text": "Пост жаса", "domain": "SMM"})
    assert (lab.status_code, lab.json()["detail"]) == (503, "connection_error")
    last = events(task.text)[-1][1]
    assert last["status"] == "failed" and "Видеокарта" in last["error"]["message"]


async def test_spent_day_does_not_wake_the_gpu(settings: Settings) -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return chat_response(json.dumps(POST))

    # Бір сұраныстың өзі 120 секунд қосулы тұру уақытын жұмсайды: екіншісіне орын қалмайды.
    async with client(settings, handler, daily_gpu_s=100) as http:
        assert (await http.get("/api/live/status")).json() == {"available": True, "awake": False}
        assert (await http.post("/api/live/task", json={"text": "Пост жаса", "domain": "SMM"})).status_code == 200
        blocked = await http.post("/api/live/draft", json={"question": "Баға өссе?"})
        assert (blocked.status_code, blocked.json()["detail"]) == (429, "daily_limit")
        assert (await http.get("/api/live/status")).json() == {"available": False, "awake": True}
    assert calls == 1


async def test_visitor_and_body_limits(settings: Settings) -> None:
    async with client(settings, schema_router({"JiraPlanSchema": json.dumps(PLAN)}), visitor_per_hour=1) as http:
        body = {"text": "Жоспар құр", "domain": "HR"}
        headers = {"Origin": SITE}
        assert (await http.post("/api/live/task", json=body, headers=headers)).status_code == 200
        second = await http.post("/api/live/task", json=body, headers=headers)
        assert (second.status_code, second.json()["detail"]) == (429, "visitor_limit")
        assert second.headers["access-control-allow-origin"] == SITE
        big = await http.post("/api/live/task", content=b"x" * 40_000, headers=headers)
        assert big.status_code == 413 and big.headers["access-control-allow-origin"] == SITE
        other = await http.get("/api/live/status", headers={"Origin": "https://example.com"})
        assert "access-control-allow-origin" not in other.headers


async def test_gpu_time_counts_idle_and_never_twice() -> None:
    clock, ledger = Clock(), MemoryLedger()
    budget = GpuBudget(ledger, daily_s=1000, idle_s=120, clock=clock)
    start = clock.now
    clock.now += 10
    await budget.spend(start)  # 10 с жауап + 120 с күту
    assert await budget.left() == 870 and budget.awake
    clock.now += 50
    await budget.spend(clock.now - 5)  # карта әлі қосулы: тек ұзартылған 50 с қосылады
    assert await budget.left() == 820
    clock.now += 500
    assert not budget.awake
    await budget.spend(clock.now - 1)
    assert await budget.left() == 699
    clock.now += 86_400
    assert await budget.left() == 1000


async def test_failed_call_is_also_paid() -> None:
    clock = Clock()
    budget = GpuBudget(MemoryLedger(), daily_s=1000, idle_s=120, clock=clock)

    def slow_failure(request: httpx.Request) -> httpx.Response:
        clock.now += 30
        raise httpx.ConnectError("x", request=request)

    async with httpx.AsyncClient(transport=MeteredTransport(httpx.MockTransport(slow_failure), budget, clock)) as http:
        with pytest.raises(httpx.ConnectError):
            await http.post("http://gemma/v1/chat/completions")
    assert await budget.left() == 850


def test_visitor_limit_opens_again_after_an_hour() -> None:
    clock = Clock()
    limit = VisitorLimit(2, clock)
    assert [limit.allow("a"), limit.allow("a"), limit.allow("a"), limit.allow("b")] == [True, True, False, True]
    clock.now += 3601
    assert limit.allow("a")
