"""Жария Telegram-бот: құпия сөз, шектер, бұлтта өңделмейтін мәтіндер, із қалдырмау."""

from __future__ import annotations

import json
import logging

import httpx
import pytest
from pydantic import SecretStr

from app.cloud.gateway import create_gateway
from app.cloud.telegram import HELP, NO_CONTRACTS, NO_FILES, PERSONAL, SECRET_HEADER, WEBHOOK_PATH, connect, webhook_secret
from app.config import Settings
from tests.conftest import Handler, intent_json, schema_router
from tests.test_cloud_gateway import PLAN, POST

TOKEN = "123456:PUBLIC-TEST-SECRET"
OK = {SECRET_HEADER: webhook_secret(TOKEN)}


class FakeTelegram:
    def __init__(self) -> None:
        self.calls: list[tuple[str, bytes]] = []
        self.webhook = ""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert TOKEN in request.url.path
        method = request.url.path.rsplit("/", 1)[-1]
        self.calls.append((method, request.content))
        if method == "setWebhook":
            self.webhook = json.loads(request.content)["url"]
        message = {"message_id": len(self.calls), "chat": {"id": 42, "type": "private"}}
        results: dict[str, object] = {
            "getMe": {"id": 1, "is_bot": True, "username": "orcify_site_bot"},
            "getWebhookInfo": {"url": self.webhook, "pending_update_count": 0},
        }
        return httpx.Response(200, json={"ok": True, "result": results.get(method, message)})

    @property
    def texts(self) -> list[str]:
        return [json.loads(body)["text"] for method, body in self.calls if method == "sendMessage"]


def with_token(settings: Settings, token: str = TOKEN) -> Settings:
    return settings.model_copy(update={"telegram_bot_token": SecretStr(token)})


def client(settings: Settings, fake: FakeTelegram, handler: Handler, **options: object) -> httpx.AsyncClient:
    app = create_gateway(
        settings, httpx.MockTransport(handler), origins=[], telegram_transport=httpx.MockTransport(fake), **options  # type: ignore[arg-type]
    )
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://site")


def no_model(_: httpx.Request) -> httpx.Response:
    raise AssertionError("модель шақырылмауы керек")


def update(number: int, text: str | None = None, *, chat: int = 42, kind: str = "private", **extra: object) -> dict[str, object]:
    return {"update_id": number, "message": {"message_id": number, "chat": {"id": chat, "type": kind}, "text": text, **extra}}


async def test_post_and_plan_are_answered_without_a_shared_board(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    fake = FakeTelegram()
    post = {"IntentClassificationResult": intent_json("SMM"), "PostCopySchema": json.dumps(POST)}
    async with client(with_token(settings), fake, schema_router(post)) as http:
        assert (await http.post(WEBHOOK_PATH, json=update(1, "Құпия кофехана туралы пост"), headers=OK)).status_code == 200
    photo = next(body for method, body in fake.calls if method == "sendPhoto")
    assert b"\x89PNG" in photo and "Келіңіз".encode() in photo and b"Orcify Jira" not in photo
    plan = {"IntentClassificationResult": intent_json("HR"), "JiraPlanSchema": json.dumps(PLAN)}
    async with client(with_token(settings), fake, schema_router(plan)) as http:
        await http.post(WEBHOOK_PATH, json=update(2, "Кофехана ашу жоспары"), headers=OK)
    assert "Орын табу" in fake.texts[-1] and "Orcify Jira" not in fake.texts[-1]
    assert not any("жергілікті" in body.decode(errors="ignore") for _, body in fake.calls)
    assert not settings.posts_dir.exists() and not settings.telegram_chats_path.exists()  # type: ignore[union-attr]
    assert TOKEN not in caplog.text and "Құпия кофехана" not in caplog.text


async def test_only_telegram_can_deliver_messages(settings: Settings) -> None:
    fake = FakeTelegram()
    async with client(with_token(settings), fake, no_model) as http:
        for headers in ({}, {SECRET_HEADER: "жалған".encode()}, {SECRET_HEADER: webhook_secret("")}):
            assert (await http.post(WEBHOOK_PATH, json=update(1, "/start"), headers=headers)).status_code == 403
    async with client(with_token(settings, ""), fake, no_model) as http:
        reply = await http.post(WEBHOOK_PATH, json=update(1, "/start"), headers={SECRET_HEADER: webhook_secret("")})
        assert reply.status_code == 403
    assert fake.calls == []


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (update(1, "/start"), HELP),
        (update(1, "/board"), HELP),
        (update(1), HELP),
        (update(1, "ЖСН 900101300017 Асанды құттықта"), PERSONAL),
        (update(1, "Карта 4400 1234 5678 9010 туралы пост"), PERSONAL),
        (update(1, "Нова компаниясымен келісім-шарт жаса"), NO_CONTRACTS),
        (update(1, "Нужен договор на поставку"), NO_CONTRACTS),
        (update(1, document={"file_id": "f", "file_name": "bank.csv"}), NO_FILES),
        (update(1, "а" * 2001), "Мәтін тым ұзын. Оны 2000 таңбаға дейін қысқартыңыз."),
    ],
)
async def test_these_messages_never_reach_the_model(settings: Settings, message: dict[str, object], expected: str) -> None:
    fake = FakeTelegram()
    async with client(with_token(settings), fake, no_model) as http:
        assert (await http.post(WEBHOOK_PATH, json=message, headers=OK)).status_code == 200
    assert fake.texts == [expected]


async def test_contract_in_other_words_stops_after_routing(settings: Settings) -> None:
    fake = FakeTelegram()
    async with client(with_token(settings), fake, schema_router({"IntentClassificationResult": intent_json("Legal")})) as http:
        await http.post(WEBHOOK_PATH, json=update(1, "Нова 800 000 теңге төлейді, құжатын дайында"), headers=OK)
    assert "толық нұсқада" in fake.texts[-1]


async def test_repeats_groups_and_broken_updates_are_accepted_silently(settings: Settings) -> None:
    fake = FakeTelegram()
    async with client(with_token(settings), fake, no_model) as http:
        for body in (update(5, "/start"), update(5, "/start"), update(6, "/start", kind="group"), {"update_id": 7}, {"x": 1}):
            assert (await http.post(WEBHOOK_PATH, json=body, headers=OK)).status_code == 200
        long = update(8, "/help", reply_to_message={"text": "ұ" * 9000})
        assert (await http.post(WEBHOOK_PATH, json=long, headers=OK)).status_code == 200
    assert fake.texts == [HELP, HELP]


async def test_limits_are_explained_in_the_chat(settings: Settings) -> None:
    fake = FakeTelegram()
    replies = schema_router({"IntentClassificationResult": intent_json("HR"), "JiraPlanSchema": json.dumps(PLAN)})
    async with client(with_token(settings), fake, replies, chat_per_hour=1) as http:
        for number in (1, 2):
            await http.post(WEBHOOK_PATH, json=update(number, "Кофехана ашу жоспары"), headers=OK)
        assert "Бір сағатқа" in fake.texts[-1]
        await http.post(WEBHOOK_PATH, json=update(3, "Кофехана ашу жоспары", chat=43), headers=OK)
        assert "Орын табу" in fake.texts[-1]
    async with client(with_token(settings), fake, no_model, daily_gpu_s=0) as http:
        await http.post(WEBHOOK_PATH, json=update(4, "Кофехана ашу жоспары"), headers=OK)
    assert "бүгінгі тегін уақыты бітті" in fake.texts[-1]


async def test_model_failure_is_told_and_the_place_is_freed(settings: Settings) -> None:
    fake = FakeTelegram()

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no gpu", request=request)

    async with client(with_token(settings), fake, down) as http:
        for number in range(8):  # бір мезгілдегі шектен (6) көп: босамаса, «сұраныс көп» деп жауап берер еді
            await http.post(WEBHOOK_PATH, json=update(number, "Пост жаса"), headers=OK)
    assert "Видеокарта" in fake.texts[-1] and not any("сұраныс көп" in text for text in fake.texts)


async def test_connect_binds_the_bot_and_hides_the_token(settings: Settings) -> None:
    fake = FakeTelegram()
    async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as http:
        status = await connect(with_token(settings), http, "https://gate.modal.run/")
        assert (await connect(with_token(settings, ""), http, "https://gate.modal.run")).error == "no_token"
    assert (status.username, status.connected, status.error) == ("orcify_site_bot", True, None)
    assert fake.webhook == "https://gate.modal.run" + WEBHOOK_PATH
    sent = json.loads(next(body for method, body in fake.calls if method == "setWebhook"))
    assert sent["secret_token"] == webhook_secret(TOKEN) and sent["allowed_updates"] == ["message"]
    assert TOKEN not in status.model_dump_json()


async def test_connect_reports_a_rejected_token(settings: Settings) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(401, json={"ok": False, "error_code": 401}))
    async with httpx.AsyncClient(transport=transport) as http:
        status = await connect(with_token(settings), http, "https://gate.modal.run")
    assert (status.connected, status.error) == (False, "token_rejected")
