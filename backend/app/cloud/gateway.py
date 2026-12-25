"""Жария сайттың шлюзі: келушінің мәтініне видеокартадағы Gemma жауап береді.

Келушілер ортақ ештеңе көрмейді: әр сұраныс өз тақтасымен және уақытша папкасымен
орындалады, аяқталған соң бәрі жойылады. Шарт пен банк үзіндісі бұл жерде өңделмейді.
Жария Telegram-бот та осында: сол модель, сол шектер (``app/cloud/telegram.py``).
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import tempfile
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, TypeVar
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError

from app.cloud.budget import GpuBudget, Ledger, MemoryLedger, MeteredTransport, VisitorLimit
from app.cloud.telegram import SECRET_HEADER, WEBHOOK_PATH, PublicBot, webhook_secret
from app.config import Settings
from app.core.doc_engine import DocEngine
from app.core.document_store import DocumentStore
from app.core.finance_pdf import FinancePdfRenderer
from app.core.finance_service import FinanceService
from app.core.finance_store import BudgetStore, ReportStore
from app.core.hr_service import HrService
from app.core.jira_store import JiraStore
from app.core.jira_tracker import JiraTracker
from app.core.lab_service import LabService
from app.core.legal_service import LegalService
from app.core.llm_client import LLMClient, LLMError, build_http_client
from app.core.logger import configure_logging, get_logger, payload_hash
from app.core.pipeline import TaskPipeline
from app.core.post_renderer import PostRenderer
from app.core.post_store import PostStore
from app.core.prompts import PromptLoader
from app.core.router import IntentRouter
from app.core.scenario_service import ScenarioService
from app.core.smm_service import SmmService
from app.mcp.manager import build_default_manager
from app.schemas.cloud import LiveCouncilRequest, LiveFile, LiveScenarioRequest, LiveStatus, LiveTaskRequest
from app.schemas.intent import DomainEnum
from app.schemas.lab import (
    CouncilVerdictSchema,
    CustomerReaction,
    ExperimentDraftSchema,
    OfferRequest,
    Opinion,
    QuestionRequest,
    VerdictRequest,
)
from app.schemas.scenario import ScenarioAnswer
from app.schemas.sse import ErrorInfo, ProgressEvent, TaskStatus
from app.schemas.tasks import TaskCreateRequest
from app.schemas.telegram import TgMessage, TgUpdate

MAX_BODY: Final = 32_768
MAX_IN_FLIGHT: Final = 6
# Telegram жауапты бір минуттай күтеді, кейін хабарламаны қайта жібереді. Сұраныс ашық тұрғанда
# Modal контейнерді өшірмейді, сондықтан жауап дайын болғанша күтеміз.
WEBHOOK_WAIT_S: Final = 50
SSE_HEADERS: Final = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
_CLOSED: Final = {
    DomainEnum.LEGAL: "Келісімшарт тек толық нұсқада жасалады. Мұнда «Келісімшарттар» бөліміндегі дайын мысалды қараңыз.",
    DomainEnum.FINANCE: "Банк үзіндісі тек толық нұсқада талданады. Мұнда «Қаржы» бөліміндегі дайын мысалды қараңыз.",
}

R = TypeVar("R")
log = get_logger(__name__)


def _failed(code: str, message: str) -> ProgressEvent:
    return ProgressEvent(status=TaskStatus.FAILED, progress=100, error=ErrorInfo(code=code, message=message))


def _cloud_wording(event: ProgressEvent) -> ProgressEvent:
    """Пайплайн мәтіндері жергілікті нұсқаға жазылған; бұл жерде модель бұлтта жұмыс істейді."""
    changes: dict[str, object] = {}
    if event.message:
        changes["message"] = event.message.replace("(жергілікті)", "(видеокартада)")
    if event.error and event.error.message == "Жергілікті модель қолжетімсіз":
        changes["error"] = ErrorInfo(code=event.error.code, message="Видеокарта қазір жауап бермеді. Сәл кейін қайталаңыз.")
    return event.model_copy(update=changes)


class CloudRunner:
    """Пайплайнның бұлттағы нұсқасы: тақырып алдымен анықталады, шарт пен үзінді орындалмайды."""

    def __init__(self, router: IntentRouter, tasks: TaskPipeline) -> None:
        self._router = router
        self._tasks = tasks

    async def run(self, task_id: UUID, request: TaskCreateRequest) -> AsyncIterator[ProgressEvent]:
        domain = request.domain
        if domain is None:
            yield ProgressEvent(
                status=TaskStatus.CLASSIFYING_INTENT, progress=3, message="Router бизнес-доменді анықтауда..."
            )
            try:
                domain = (await self._router.classify(request.text)).data.domain
            except LLMError as exc:
                yield _failed(exc.code, "Видеокарта қазір жауап бермеді. Сәл кейін қайталаңыз.")
                return
            if domain in _CLOSED:
                yield _failed("local_only", _CLOSED[domain])
                return
        async for event in self._tasks.run(task_id, request.model_copy(update={"domain": domain})):
            if request.domain is None and event.status is TaskStatus.CLASSIFYING_INTENT:
                continue
            yield _cloud_wording(event)


@dataclass(frozen=True)
class Desk:
    """Бір сұраныстың жеке жұмыс орны."""

    tasks: CloudRunner
    posts: PostStore
    documents: DocumentStore
    jira: JiraStore
    reports: ReportStore


def create_gateway(
    settings: Settings,
    llm_transport: httpx.AsyncBaseTransport,
    *,
    origins: list[str],
    ledger: Ledger | None = None,
    daily_gpu_s: float = 2100,
    idle_s: float = 120,
    visitor_per_hour: int = 60,
    chat_per_hour: int = 20,
    telegram_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    configure_logging(settings.log_level)
    budget = GpuBudget(ledger or MemoryLedger(), daily_gpu_s, idle_s)
    visitors, chats = VisitorLimit(visitor_per_hour), VisitorLimit(chat_per_hour)
    prompts = PromptLoader(settings.prompts_dir)
    renderer = PostRenderer(settings.assets_dir, settings.default_post_handle)
    http = build_http_client(settings, transport=MeteredTransport(llm_transport, budget))
    llm = LLMClient(settings, http)
    lab = LabService(llm, prompts)
    scenarios = ScenarioService(llm, prompts)
    router = IntentRouter(llm, prompts, settings)
    in_flight = 0
    bot_token = settings.telegram_bot_token.get_secret_value().strip()
    bot_secret = webhook_secret(bot_token).encode()
    bot_http = httpx.AsyncClient(transport=telegram_transport, timeout=httpx.Timeout(40.0, connect=10.0))
    bot_seen: deque[int] = deque(maxlen=1000)
    bot_jobs: set[asyncio.Task[None]] = set()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await http.aclose()
        await bot_http.aclose()

    app = FastAPI(title="Orcify Live", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.middleware("http")
    async def small_bodies_only(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Telegram хабарламасы үлкенірек болуы мүмкін; оның құпия сөзі мәтін оқылмай тұрып тексеріледі.
        if request.method == "POST" and request.url.path != WEBHOOK_PATH:
            size = request.headers.get("content-length", "")
            if not size.isdigit():
                return JSONResponse({"detail": "length_required"}, status_code=411)
            if int(size) > MAX_BODY:
                return JSONResponse({"detail": "too_large"}, status_code=413)
        return await call_next(request)

    # CORS соңында қосылады, сондықтан жоғарыдағы бас тартулар да браузерге оқылады.
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    async def refusal(limit: VisitorLimit, visitor: str) -> str | None:
        """Шектер модельге дейін тексеріледі: артық сұраныс картаны оятпайды."""
        if await budget.left() <= 0:
            return "daily_limit"
        if in_flight >= MAX_IN_FLIGHT:
            return "busy"
        return None if limit.allow(payload_hash(visitor)) else "visitor_limit"

    async def admit(request: Request) -> None:
        if (code := await refusal(visitors, request.client.host if request.client else "")) is not None:
            raise HTTPException(429, code)

    async def ask(request: Request, call: Callable[[], Awaitable[R]]) -> R:
        nonlocal in_flight
        await admit(request)
        in_flight += 1
        try:
            return await call()
        except LLMError as exc:
            raise HTTPException(503, exc.code) from None
        finally:
            in_flight -= 1

    def open_desk(work: Path) -> Desk:
        local = settings.model_copy(update={"finance_mcp_enabled": False})
        jira, posts = JiraStore(None, project_key=settings.jira_project_key), PostStore(work / "posts")
        mcp = build_default_manager(local, jira, renderer, posts)
        reports, documents = ReportStore(work / "reports"), DocumentStore(ttl_s=60)
        built = TaskPipeline(
            router,
            LegalService(llm, prompts, DocEngine(settings.templates_dir, settings), documents, settings),
            FinanceService(llm, prompts, mcp, FinancePdfRenderer(settings.assets_dir / "fonts"), reports, BudgetStore(None)),
            SmmService(llm, prompts, mcp),
            HrService(llm, prompts),
            JiraTracker(mcp),
            posts,
        )
        return Desk(CloudRunner(router, built), posts, documents, jira, reports)

    async def run(body: LiveTaskRequest) -> AsyncIterator[str]:
        with tempfile.TemporaryDirectory(prefix="orcify-") as folder:
            desk = open_desk(Path(folder))
            request = TaskCreateRequest(text=body.text, domain=body.domain, post_template=body.post_template)
            async for event in desk.tasks.run(uuid4(), request):
                if event.result and event.result.smm:
                    post = event.result.smm.post
                    path = desk.posts.png_path(post.post_id)
                    if path is not None:
                        data = base64.b64encode(await asyncio.to_thread(path.read_bytes)).decode()
                        yield f"event: file\ndata: {LiveFile(url=post.image_url, data=data).model_dump_json()}\n\n"
                yield event.to_sse()

    async def answer(message: TgMessage) -> None:
        nonlocal in_flight
        # Орын шек тексерілген сәтте алынады: қатар келген хабарламалар шектен аса алмайды.
        taken = False

        async def refuse(chat_id: int) -> str | None:
            nonlocal in_flight, taken
            code = await refusal(chats, str(chat_id))
            if code is None:
                in_flight += 1
                taken = True
            return code

        try:
            with tempfile.TemporaryDirectory(prefix="orcify-") as folder:
                desk = open_desk(Path(folder))
                bot = PublicBot(
                    settings, bot_http, desk.tasks, desk.posts, desk.documents, desk.jira, desk.reports, refuse=refuse
                )
                await bot.handle_message(message)
        except Exception as exc:  # қате мәтінінде хабарламаның өзі болуы мүмкін: тек түрі жазылады
            log.warning("telegram_task", stage="task", status="failed", error_type=type(exc).__name__)
        finally:
            if taken:
                in_flight -= 1

    @app.post(WEBHOOK_PATH)
    async def telegram(request: Request) -> Response:
        if not bot_token or not hmac.compare_digest(request.headers.get(SECRET_HEADER, "").encode(), bot_secret):
            raise HTTPException(403)
        try:
            update = TgUpdate.model_validate_json(await request.body())
        except ValidationError:
            return Response()  # басқа жауап алса, Telegram дәл осы хабарламаны қайталай береді
        message = update.message
        if message is None or message.chat.type != "private" or update.update_id in bot_seen:
            return Response()
        bot_seen.append(update.update_id)
        job = asyncio.create_task(answer(message))
        bot_jobs.add(job)
        job.add_done_callback(bot_jobs.discard)
        await asyncio.wait({job}, timeout=WEBHOOK_WAIT_S)
        return Response()

    @app.get("/api/live/status", response_model=LiveStatus)
    async def status() -> LiveStatus:
        return LiveStatus(available=await budget.left() > 0, awake=budget.awake)

    @app.post("/api/live/task")
    async def task(body: LiveTaskRequest, request: Request) -> StreamingResponse:
        nonlocal in_flight
        await admit(request)
        in_flight += 1

        async def events() -> AsyncIterator[str]:
            nonlocal in_flight
            try:
                async for chunk in run(body):
                    yield chunk
            finally:
                in_flight -= 1

        return StreamingResponse(events(), media_type="text/event-stream", headers=SSE_HEADERS)

    @app.post("/api/live/scenario", response_model=ScenarioAnswer)
    async def scenario(body: LiveScenarioRequest, request: Request) -> ScenarioAnswer:
        return await ask(request, lambda: scenarios.ask(body.question, body.baseline))

    @app.post("/api/live/draft", response_model=ExperimentDraftSchema)
    async def draft(body: QuestionRequest, request: Request) -> ExperimentDraftSchema:
        return await ask(request, lambda: lab.draft(body.question))

    @app.post("/api/live/customers", response_model=list[CustomerReaction])
    async def customers(body: OfferRequest, request: Request) -> list[CustomerReaction]:
        return await ask(request, lambda: lab.react(body.offer, body.batch))

    @app.post("/api/live/council", response_model=Opinion)
    async def council(body: LiveCouncilRequest, request: Request) -> Opinion:
        return await ask(request, lambda: lab.opinion(body, body.baseline))

    @app.post("/api/live/council/verdict", response_model=CouncilVerdictSchema)
    async def verdict(body: VerdictRequest, request: Request) -> CouncilVerdictSchema:
        return await ask(request, lambda: lab.verdict(body))

    return app
