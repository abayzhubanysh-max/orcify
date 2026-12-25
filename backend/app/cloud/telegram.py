"""Жария Telegram-бот: келушінің хабарламасына видеокартадағы Gemma жауап береді.

Жеке боттан (``app/channels/telegram.py``) айырмасы: кез келген адамға ашық, ортақ тақтасы
жоқ, файл қабылдамайды және шарт пен банк үзіндісін өңдемейді. Telegram хабарламаны шлюзге
өзі әкеледі (webhook), сондықтан хабарлама жоқ кезде ештеңе жұмыс істеп тұрмайды.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Awaitable, Callable
from typing import Final

import httpx
from pydantic import JsonValue, TypeAdapter

from app.channels.telegram import TelegramBot
from app.config import Settings
from app.core.document_store import DocumentStore
from app.core.finance_store import ReportStore
from app.core.jira_store import JiraStore
from app.core.pipeline import TaskRunner
from app.core.post_store import PostStore
from app.schemas.cloud import PublicBotStatus
from app.schemas.tasks import TaskCreateRequest
from app.schemas.telegram import TgMessage, TgUser, TgWebhookInfo

WEBHOOK_PATH: Final = "/api/telegram/webhook"
SECRET_HEADER: Final = "X-Telegram-Bot-Api-Secret-Token"
MAX_TEXT: Final = 2000

SITE: Final = "https://orcify.vercel.app"
HELP: Final = (
    "Мен — Orcify боты. Пост пен жұмыс жоспарын Gemma 4 моделі дайындайды.\n\n"
    "Тапсырманы жай жазыңыз:\n"
    "• «Жаңа кофехананың ашылуына пост жаса» — сурет пен мәтін\n"
    "• «Гүл дүкенін 8 наурызға дайындау жоспарын құр» — тапсырмалар тізімі\n\n"
    "Хабарламаңыз Telegram және Modal серверлері арқылы өтеді. Адамдардың жеке деректерін, "
    "келісімшарт пен банк үзіндісін жібермеңіз.\n"
    "Видеокарта өшіп тұрса, алғашқы жауап 20 секундтай күттіреді.\n\n"
    f"Сайт: {SITE}"
)
DESCRIPTION: Final = (
    "Бизнеске арналған пост пен жұмыс жоспарын дайындаймын. Тапсырманы жай жазыңыз. "
    "Жеке деректерді, келісімшарт пен банк үзіндісін жібермеңіз: жауапты бұлттағы модель жазады."
)
NO_FILES: Final = (
    "Бұл бот файл қабылдамайды. Банк үзіндісі мен келісімшарт тек Orcify-дың толық нұсқасында, "
    "кәсіпкердің өз компьютерінде өңделеді."
)
NO_CONTRACTS: Final = "Келісімшарт тек Orcify-дың толық нұсқасында жасалады. Мұнда пост немесе жоспар сұраңыз."
PERSONAL: Final = (
    "Мәтінде ЖСН, БСН, карта немесе шот нөмірі бар сияқты. Мен оны модельге жібермедім. "
    "Хабарламаны чаттан өшіріп, нөмірсіз қайта жазыңыз."
)
REFUSALS: Final = {
    "daily_limit": f"Видеокартаның бүгінгі тегін уақыты бітті. Ертең қайта жазыңыз. Дайын мысалдар: {SITE}",
    "visitor_limit": "Бір сағатқа берілген сұраныс саны бітті. Кейінірек қайта жазыңыз.",
    "busy": "Қазір сұраныс көп. Бір минуттан кейін қайта жазыңыз.",
}

_PERSONAL_ID: Final = re.compile(
    r"(?<!\d)\d(?:[ -]?\d){11}(?!\d)|(?<!\d)\d{4}(?:[ -]?\d{4}){3}(?!\d)|KZ\d{2}(?:\s?[A-Z0-9]{4}){4}", re.IGNORECASE
)
_CONTRACT: Final = re.compile(r"келісім-?\s?шарт|договор|контракт", re.IGNORECASE)


def webhook_secret(token: str) -> str:
    """Telegram әр хабарламамен қайтаратын құпия сөз: басқа біреу жалған хабарлама жібере алмайды."""
    return hashlib.sha256(f"orcify-webhook:{token}".encode()).hexdigest()


def screen(message: TgMessage) -> str | None:
    """Модельсіз берілетін жауап. ``None`` болса, хабарлама — тапсырма."""
    text = (message.text or message.caption or "").strip()
    if message.document is not None:
        return NO_FILES
    if len(text) < 3 or text.startswith("/"):
        return HELP
    if len(text) > MAX_TEXT:
        return f"Мәтін тым ұзын. Оны {MAX_TEXT} таңбаға дейін қысқартыңыз."
    if _PERSONAL_ID.search(text):
        return PERSONAL
    if _CONTRACT.search(text):
        return NO_CONTRACTS
    return None


class PublicBot(TelegramBot):
    """Бір хабарламаға арналған бот: тақтасы мен файлдары жауаптан кейін жойылады."""

    started_text = "⏳ Orcify тапсырманы қабылдады. Видеокарта өшіп тұрса, 20 секундтай күтіңіз"
    board_footer = False

    def __init__(
        self,
        settings: Settings,
        http: httpx.AsyncClient,
        tasks: TaskRunner,
        posts: PostStore,
        documents: DocumentStore,
        jira: JiraStore,
        reports: ReportStore,
        *,
        refuse: Callable[[int], Awaitable[str | None]],
    ) -> None:
        # Чат нөмірлері дискіге жазылмайды.
        super().__init__(settings.model_copy(update={"telegram_chats_path": None}), http, tasks, posts, documents, jira, reports)
        self._refuse = refuse

    async def handle_message(self, message: TgMessage) -> None:
        chat_id = message.chat.id
        reply = screen(message)
        if reply is None and (code := await self._refuse(chat_id)) is not None:
            reply = REFUSALS[code]
        if reply is not None:
            await self.send_message(chat_id, reply)
            return
        text = (message.text or message.caption or "").strip()
        await self._run_task(chat_id, TaskCreateRequest(text=text))


async def connect(settings: Settings, http: httpx.AsyncClient, site_url: str) -> PublicBotStatus:
    """Ботты шлюзге байлайды және Telegram көріп тұрған күйін қайтарады. Токен жауапқа кірмейді."""
    token = settings.telegram_bot_token.get_secret_value().strip()
    if not token:
        return PublicBotStatus(error="no_token")
    base, anything = f"{settings.telegram_api_base}/bot{token}", TypeAdapter(JsonValue)

    async def call(method: str, payload: dict[str, JsonValue]) -> JsonValue:
        try:
            body = anything.validate_json((await http.post(f"{base}/{method}", json=payload)).content)
        except (httpx.HTTPError, ValueError):
            return None  # қате мәтінінде токені бар URL болуы мүмкін
        return body.get("result") if isinstance(body, dict) and body.get("ok") else None

    found = await call("getMe", {})
    if found is None:
        return PublicBotStatus(error="token_rejected")
    me, url = TgUser.model_validate(found), site_url.rstrip("/") + WEBHOOK_PATH
    done = await call(
        "setWebhook",
        {"url": url, "secret_token": webhook_secret(token), "allowed_updates": ["message"], "max_connections": 8},
    )
    await call("setMyCommands", {"commands": [{"command": "help", "description": "Бот не істей алады"}]})
    await call("setMyDescription", {"description": DESCRIPTION})
    info = TgWebhookInfo.model_validate(await call("getWebhookInfo", {}) or {})
    return PublicBotStatus(
        username=me.username,
        connected=bool(done) and info.url == url,
        waiting=info.pending_update_count,
        error=info.last_error_message,
    )
