"""«Қаржы» терезесі: бюджеттер, PDF-есептер мұрағаты және есепті Telegram-ға жіберу."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse

from app.api.deps import get_budget_store, get_report_store, get_scenario_service, get_telegram_bot
from app.channels.telegram import TelegramBot
from app.core import graph_memory
from app.core.finance_store import BudgetStore, ReportStore
from app.core.llm_client import LLMError
from app.core.scenario import ScenarioError, calculate
from app.core.scenario_service import ScenarioService
from app.schemas.finance import Budgets, ReportRecord, ScenarioBaseline
from app.schemas.memory import MemoryCorrectionRequest, MemoryView, ReportMemory
from app.schemas.scenario import ScenarioAnswer, ScenarioAskRequest, ScenarioCalculateRequest, ScenarioResult
from app.schemas.telegram import SendPostResponse

router = APIRouter(prefix="/api/finance", tags=["finance"])


@router.get("/budgets", response_model=Budgets)
async def get_budgets(store: Annotated[BudgetStore, Depends(get_budget_store)]) -> Budgets:
    return store.get()


@router.put("/budgets", response_model=Budgets)
async def put_budgets(body: Budgets, store: Annotated[BudgetStore, Depends(get_budget_store)]) -> Budgets:
    return store.put(body)


@router.get("/reports", response_model=list[ReportRecord], response_model_exclude={"__all__": {"history", "memory"}})
async def list_reports(store: Annotated[ReportStore, Depends(get_report_store)]) -> list[ReportRecord]:
    return store.list()


@router.get("/reports/{report_id}.pdf")
async def report_pdf(report_id: str, store: Annotated[ReportStore, Depends(get_report_store)]) -> FileResponse:
    path = store.pdf_path(report_id)
    record = store.get(report_id)
    if path is None or record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="report not found")
    return FileResponse(path, media_type="application/pdf", filename=record.file.filename,
                        content_disposition_type="inline")


@router.delete("/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(report_id: str, store: Annotated[ReportStore, Depends(get_report_store)]) -> Response:
    if not store.delete(report_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="report not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/reports/{report_id}/telegram", response_model=SendPostResponse)
async def send_report(
    report_id: str,
    store: Annotated[ReportStore, Depends(get_report_store)],
    bot: Annotated[TelegramBot | None, Depends(get_telegram_bot)],
) -> SendPostResponse:
    """Пайдаланушының айқын әрекеті: PDF-ті боттың жазған барлық чаттарына жіберу."""
    if store.get(report_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="report not found")
    if bot is None or not bot.configured:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="telegram bot not configured")
    sent = await bot.send_report(report_id)
    return SendPostResponse(sent=sent, linked_chats=bot.status().linked_chats)


def _baseline(store: ReportStore, report_id: str) -> ScenarioBaseline:
    record = store.get(report_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="report not found")
    if record.baseline is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="report has no forecast")
    return record.baseline


@router.post("/reports/{report_id}/scenario", response_model=ScenarioAnswer)
async def ask_scenario(
    report_id: str,
    body: ScenarioAskRequest,
    store: Annotated[ReportStore, Depends(get_report_store)],
    service: Annotated[ScenarioService, Depends(get_scenario_service)],
) -> ScenarioAnswer:
    """«Егер … болса?»: модель сұрақты талдайды, болжамды код есептейді."""
    baseline = _baseline(store, report_id)
    try:
        return await service.ask(body.question, baseline)
    except LLMError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=exc.code) from None


@router.post("/reports/{report_id}/scenario/calculate", response_model=ScenarioResult)
async def calculate_scenario(
    report_id: str,
    body: ScenarioCalculateRequest,
    store: Annotated[ReportStore, Depends(get_report_store)],
) -> ScenarioResult:
    """Пайдаланушы түзеткен өзгерістерді модельсіз қайта есептеу."""
    try:
        return calculate(_baseline(store, report_id), body.changes)
    except ScenarioError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.code) from None


def _memory(store: ReportStore, report_id: str, change: Callable[[ReportMemory], ReportMemory]) -> MemoryView:
    try:
        memory = store.update_memory(report_id, change)
    except graph_memory.MemoryError_ as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.code) from None
    if memory is None:
        if store.get(report_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="report not found")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="report has no graph memory")
    return graph_memory.evaluate(memory)


@router.get("/reports/{report_id}/memory", response_model=MemoryView)
async def get_memory(report_id: str, store: Annotated[ReportStore, Depends(get_report_store)]) -> MemoryView:
    """Есептің графтық жадысы: түйіндер, байланыстар және түзетулер тарихы."""
    return _memory(store, report_id, lambda memory: memory)


@router.post("/reports/{report_id}/memory", response_model=MemoryView)
async def correct_memory(
    report_id: str,
    body: MemoryCorrectionRequest,
    store: Annotated[ReportStore, Depends(get_report_store)],
) -> MemoryView:
    """Айлық ағынды түзету: тек әсерленген түйіндер қайта есептеледі, түзету жадыда қалады."""
    return _memory(store, report_id, lambda memory: graph_memory.add_revision(memory, body.corrections))


@router.delete("/reports/{report_id}/memory", response_model=MemoryView)
async def reset_memory(report_id: str, store: Annotated[ReportStore, Depends(get_report_store)]) -> MemoryView:
    """Түзетулерді алып тастап, бастапқы есепке оралу."""
    return _memory(store, report_id, lambda memory: memory.model_copy(update={"revisions": []}))
