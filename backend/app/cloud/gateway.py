"""Жария сайттың шлюзі: келушінің мәтініне видеокартадағы Gemma жауап береді.

Келушілер ортақ ештеңе көрмейді: әр сұраныс өз тақтасымен және уақытша папкасымен
орындалады, аяқталған соң бәрі жойылады. Шарт пен банк үзіндісі бұл жерде өңделмейді.
"""

from __future__ import annotations

import asyncio
import base64
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final, TypeVar
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from app.cloud.budget import GpuBudget, Ledger, MemoryLedger, MeteredTransport, VisitorLimit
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

MAX_BODY: Final = 32_768
MAX_IN_FLIGHT: Final = 6
SSE_HEADERS: Final = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
_CLOSED: Final = {
    DomainEnum.LEGAL: "Келісімшарт тек толық нұсқада жасалады. Мұнда «Келісімшарттар» бөліміндегі дайын мысалды қараңыз.",
    DomainEnum.FINANCE: "Банк үзіндісі тек толық нұсқада талданады. Мұнда «Қаржы» бөліміндегі дайын мысалды қараңыз.",
}

R = TypeVar("R")
log = get_logger(__name__)


def _failed(code: str, message: str) -> str:
    return ProgressEvent(status=TaskStatus.FAILED, progress=100, error=ErrorInfo(code=code, message=message)).to_sse()


def _cloud_wording(event: ProgressEvent) -> ProgressEvent:
    """Пайплайн мәтіндері жергілікті нұсқаға жазылған; бұл жерде модель бұлтта жұмыс істейді."""
    changes: dict[str, object] = {}
    if event.message:
        changes["message"] = event.message.replace("(жергілікті)", "(видеокартада)")
    if event.error and event.error.message == "Жергілікті модель қолжетімсіз":
        changes["error"] = ErrorInfo(code=event.error.code, message="Видеокарта қазір жауап бермеді. Сәл кейін қайталаңыз.")
    return event.model_copy(update=changes)


def create_gateway(
    settings: Settings,
    llm_transport: httpx.AsyncBaseTransport,
    *,
    origins: list[str],
    ledger: Ledger | None = None,
    daily_gpu_s: float = 2100,
    idle_s: float = 120,
    visitor_per_hour: int = 60,
) -> FastAPI:
    configure_logging(settings.log_level)
    budget = GpuBudget(ledger or MemoryLedger(), daily_gpu_s, idle_s)
    visitors = VisitorLimit(visitor_per_hour)
    prompts = PromptLoader(settings.prompts_dir)
    renderer = PostRenderer(settings.assets_dir, settings.default_post_handle)
    http = build_http_client(settings, transport=MeteredTransport(llm_transport, budget))
    llm = LLMClient(settings, http)
    lab = LabService(llm, prompts)
    scenarios = ScenarioService(llm, prompts)
    router = IntentRouter(llm, prompts, settings)
    in_flight = 0

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await http.aclose()

    app = FastAPI(title="Orcify Live", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.middleware("http")
    async def small_bodies_only(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method == "POST":
            size = request.headers.get("content-length", "")
            if not size.isdigit():
                return JSONResponse({"detail": "length_required"}, status_code=411)
            if int(size) > MAX_BODY:
                return JSONResponse({"detail": "too_large"}, status_code=413)
        return await call_next(request)

    # CORS соңында қосылады, сондықтан жоғарыдағы бас тартулар да браузерге оқылады.
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    async def admit(request: Request) -> None:
        """Шектер модельге дейін тексеріледі: артық сұраныс картаны оятпайды."""
        if await budget.left() <= 0:
            raise HTTPException(429, "daily_limit")
        if in_flight >= MAX_IN_FLIGHT:
            raise HTTPException(429, "busy")
        if not visitors.allow(payload_hash(request.client.host if request.client else "")):
            raise HTTPException(429, "visitor_limit")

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

    def pipeline(work: Path) -> tuple[TaskPipeline, PostStore]:
        local = settings.model_copy(update={"finance_mcp_enabled": False})
        jira, posts = JiraStore(None, project_key=settings.jira_project_key), PostStore(work / "posts")
        mcp = build_default_manager(local, jira, renderer, posts)
        reports = ReportStore(work / "reports")
        built = TaskPipeline(
            router,
            LegalService(llm, prompts, DocEngine(settings.templates_dir, settings), DocumentStore(ttl_s=60), settings),
            FinanceService(llm, prompts, mcp, FinancePdfRenderer(settings.assets_dir / "fonts"), reports, BudgetStore(None)),
            SmmService(llm, prompts, mcp),
            HrService(llm, prompts),
            JiraTracker(mcp),
            posts,
        )
        return built, posts

    async def run(body: LiveTaskRequest) -> AsyncIterator[str]:
        domain = body.domain
        if domain is None:
            yield ProgressEvent(
                status=TaskStatus.CLASSIFYING_INTENT, progress=3, message="Router бизнес-доменді анықтауда..."
            ).to_sse()
            try:
                found = (await router.classify(body.text)).data.domain
            except LLMError as exc:
                yield _failed(exc.code, "Видеокарта қазір жауап бермеді. Сәл кейін қайталаңыз.")
                return
            if found in _CLOSED:
                yield _failed("local_only", _CLOSED[found])
                return
            domain = found
        with tempfile.TemporaryDirectory(prefix="orcify-") as folder:
            tasks, posts = pipeline(Path(folder))
            request = TaskCreateRequest(text=body.text, domain=domain, post_template=body.post_template)
            async for event in tasks.run(uuid4(), request):
                if body.domain is None and event.status is TaskStatus.CLASSIFYING_INTENT:
                    continue
                if event.result and event.result.smm:
                    post = event.result.smm.post
                    path = posts.png_path(post.post_id)
                    if path is not None:
                        data = base64.b64encode(await asyncio.to_thread(path.read_bytes)).decode()
                        yield f"event: file\ndata: {LiveFile(url=post.image_url, data=data).model_dump_json()}\n\n"
                yield _cloud_wording(event).to_sse()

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
