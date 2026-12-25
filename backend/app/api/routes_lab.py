"""«Зертхана»: цифрлық егіз, детектив, экспериментатор, виртуалды сатып алушылар, кеңес."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from typing import Annotated, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.deps import get_experiment_store, get_lab_service, get_report_store
from app.core import experiments
from app.core.detective import investigate
from app.core.experiments import ExperimentError, ExperimentStore
from app.core.finance_store import ReportStore
from app.core.futures import simulate
from app.core.lab_service import LabService
from app.core.llm_client import LLMError
from app.core.scenario import ScenarioError
from app.schemas.finance import ReportRecord
from app.schemas.lab import (
    CouncilRequest,
    CouncilVerdictSchema,
    CustomerReaction,
    DetectiveReport,
    DetectiveStorySchema,
    Experiment,
    ExperimentCreate,
    ExperimentDraftSchema,
    ExperimentPlan,
    ExperimentValues,
    FuturesRequest,
    FuturesResult,
    OfferRequest,
    Opinion,
    PlanRequest,
    QuestionRequest,
    VerdictRequest,
)

router = APIRouter(prefix="/api/lab", tags=["lab"])
Reports = Annotated[ReportStore, Depends(get_report_store)]
Lab = Annotated[LabService, Depends(get_lab_service)]
Experiments = Annotated[ExperimentStore, Depends(get_experiment_store)]
R = TypeVar("R")


def _report(store: ReportStore, report_id: str) -> ReportRecord:
    record = store.get(report_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="report not found")
    return record


def _conflict(exc: ScenarioError | ExperimentError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.code)


async def _model(call: Awaitable[R]) -> R:
    try:
        return await call
    except LLMError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=exc.code) from None


@router.post("/futures/{report_id}", response_model=FuturesResult)
async def futures(report_id: str, body: FuturesRequest, store: Reports) -> FuturesResult:
    record = _report(store, report_id)
    if record.baseline is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="too_little_history")
    try:
        return await asyncio.to_thread(simulate, record.baseline, record.history, body.changes)
    except ScenarioError as exc:
        raise _conflict(exc) from None


def _investigate(store: ReportStore, report_id: str, month: str | None) -> DetectiveReport:
    try:
        return investigate(_report(store, report_id).history, month)
    except ScenarioError as exc:
        raise _conflict(exc) from None


@router.get("/detective/{report_id}", response_model=DetectiveReport)
async def detective(report_id: str, store: Reports, month: str | None = None) -> DetectiveReport:
    return _investigate(store, report_id, month)


@router.post("/detective/{report_id}/story", response_model=DetectiveStorySchema)
async def detective_story(report_id: str, store: Reports, lab: Lab, month: str | None = None) -> DetectiveStorySchema:
    return await _model(lab.explain(_investigate(store, report_id, month)))


@router.post("/experiments/draft", response_model=ExperimentDraftSchema)
async def draft_experiment(body: QuestionRequest, lab: Lab) -> ExperimentDraftSchema:
    return await _model(lab.draft(body.question))


@router.post("/experiments/plan", response_model=ExperimentPlan)
async def plan_experiment(body: PlanRequest) -> ExperimentPlan:
    return experiments.plan(body)


@router.get("/experiments", response_model=list[Experiment])
async def list_experiments(store: Experiments) -> list[Experiment]:
    return store.list()


@router.post("/experiments", response_model=Experiment, status_code=status.HTTP_201_CREATED)
async def create_experiment(body: ExperimentCreate, store: Experiments) -> Experiment:
    try:
        return store.save(experiments.create(body))
    except ExperimentError as exc:
        raise _conflict(exc) from None


@router.put("/experiments/{experiment_id}/values", response_model=Experiment)
async def record_values(experiment_id: str, body: ExperimentValues, store: Experiments) -> Experiment:
    experiment = store.get(experiment_id)
    if experiment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="experiment not found")
    try:
        return store.save(experiments.record(experiment, body.values, body.finish))
    except ExperimentError as exc:
        raise _conflict(exc) from None


@router.delete("/experiments/{experiment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_experiment(experiment_id: str, store: Experiments) -> Response:
    if not store.delete(experiment_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="experiment not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/customers", response_model=list[CustomerReaction])
async def customers(body: OfferRequest, lab: Lab) -> list[CustomerReaction]:
    return await _model(lab.react(body.offer, body.batch))


@router.post("/council", response_model=Opinion)
async def council(body: CouncilRequest, lab: Lab, store: Reports) -> Opinion:
    baseline = _report(store, body.report_id).baseline if body.report_id else None
    return await _model(lab.opinion(body, baseline))


@router.post("/council/verdict", response_model=CouncilVerdictSchema)
async def council_verdict(body: VerdictRequest, lab: Lab) -> CouncilVerdictSchema:
    return await _model(lab.verdict(body))
