import asyncio
import json

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.main import create_app
from tests.conftest import entities_json, intent_json, schema_router
from tests.test_jira_posts_telegram import FakeTelegram, TOKEN, message
from tests.test_mcp_and_scenarios import PLAN, REPORT, SAMPLE_CSV, local_factory, post_copy


def setup(settings, fake, **replies):
    defaults = {"ContractEntitiesSchema": entities_json(), "JiraPlanSchema": PLAN,
                "FinanceReportSchema": REPORT, "PostCopySchema": post_copy(),
                "IntentClassificationResult": intent_json("SMM")}
    return create_app(
        settings.model_copy(update={"telegram_bot_token": SecretStr(TOKEN), "telegram_polling": False}),
        llm_transport=httpx.MockTransport(schema_router(defaults | replies)),
        telegram_transport=httpx.MockTransport(fake.handler), mcp_factory=local_factory)


def run(client, domain, **kwargs):
    task = client.post("/api/tasks", json={"domain": domain, "text": "Тест тапсырмасы", **kwargs}).json()
    stream = client.get(task["events_url"])
    assert client.get(task["events_url"]).status_code == 404
    return json.loads(stream.text.strip().split("data: ")[-1])


def flush(client):
    async def join():
        bot = client.app.state.telegram
        await asyncio.wait_for(asyncio.gather(*bot._site_tasks), timeout=12)
    client.portal.call(join)
    return client.get("/api/telegram/status").json()


def paired(client):
    bot = client.app.state.telegram
    bot._chats.add(42)
    bot.enable_site_delivery(42)
    return bot


def test_all_website_routes(settings):
    fake = FakeTelegram()
    with TestClient(setup(settings, fake)) as client:
        paired(client)
        run(client, "SMM")
        run(client, "Finance", attachment={"filename": "data.csv", "content": SAMPLE_CSV})
        run(client, "Legal")
        run(client, "HR")
        assert client.post("/api/legal/contracts", json=json.loads(entities_json())).status_code == 201
        card = client.post("/api/jira/issues", json={"summary": "Жаңа тапсырма"}).json()
        client.patch("/api/jira/issues/" + card["key"], json={"status": "done"})
        status = flush(client)
        assert status["auto_sent"] == 6 and status["auto_failed"] == status["auto_pending"] == 0
        assert fake.methods() == ["sendPhoto","sendDocument","sendDocument","sendMessage","sendDocument","sendMessage"]
        photo, pdf, doc, plan, manual, issue = [body for _,body in fake.calls]
        assert b"\x89PNG" in photo and b"#orcify" in photo
        assert b"%PDF" in pdf and b"bank.csv" not in pdf
        for body in [doc,manual]:
            assert b"PK\x03\x04" in body and b".docx" in body
        for body in [photo, pdf, doc, manual]:
            assert b'name="chat_id"\r\n\r\n42\r\n' in body
        assert json.loads(plan)["text"].count("•") == 3
        assert json.loads(issue)["chat_id"] == 42 and card["summary"] in json.loads(issue)["text"]


def test_private_opt_in_only(settings):
    fake = FakeTelegram()
    with TestClient(setup(settings, fake)) as client:
        bot = client.app.state.telegram
        bot._chats.add(42)
        bot.enable_site_delivery(43)
        client.post("/api/jira/issues", json={"summary":"First"})
        bot._chats.add(43)
        bot.enable_site_delivery(42)
        client.post("/api/jira/issues", json={"summary":"Second"})
        assert not flush(client)["auto_send"]
        assert fake.calls == []


def test_skip_drafts_errors_and_bot_echo(settings):
    fake = FakeTelegram()
    with TestClient(setup(settings, fake, ContractEntitiesSchema=entities_json(deadline_date=None),
                          JiraPlanSchema="oops")) as client:
        bot = paired(client)
        assert run(client,"Legal")["result"]["legal"]["outcome"] == "needs_input"
        run(client,"Finance")
        assert run(client,"HR")["status"] == "failed"
        assert client.post("/api/legal/contracts", json={}).status_code == 422
        assert flush(client)["auto_sent"] == 0 and not fake.calls
        client.portal.call(bot.handle_message, message("Пост жаса"))
        assert flush(client)["auto_sent"] == 0 and fake.methods().count("sendPhoto")==1


def test_failure_does_not_break_site(settings):
    class Offline:
        def handler(self, request):
            assert request.extensions["timeout"]["read"] == 40.0
            raise httpx.ConnectError("offline")
    with TestClient(setup(settings, Offline())) as client:
        paired(client)
        assert client.post("/api/jira/issues", json={"summary":"Offline"}).status_code == 201
        status = flush(client)
        assert status["auto_failed"] == 1 and status["last_error"] == "ConnectError"
        assert client.get("/api/jira/board").json()["issues"][0]["summary"] == "Offline"


def test_long_post_keeps_caption(settings):
    fake = FakeTelegram()
    with TestClient(setup(settings, fake, PostCopySchema=post_copy(caption="A"*1500))) as client:
        paired(client)
        run(client,"SMM")
        assert flush(client)["auto_sent"] == 1
        assert fake.methods() == ["sendPhoto","sendMessage"]
        assert "A"*1500 in json.loads(fake.calls[1][1])["text"]


def test_drain_pending_on_shutdown(settings):
    fake = FakeTelegram()
    with TestClient(setup(settings, fake)) as client:
        bot = paired(client)
        client.post("/api/jira/issues", json={"summary":"First"})
        client.post("/api/jira/issues", json={"summary":"Second"})
        client.portal.call(lambda: bot.close_site_delivery(drain=True))
        assert fake.methods() == ["sendMessage", "sendMessage"]
        assert not bot.status().auto_send and bot.status().auto_pending == 0
