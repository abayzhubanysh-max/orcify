"""Экспериментатор: A/B күндерінің жоспары және нәтиженің статистикалық тексерісі (LLM-сіз).

Әр екі аптада апта күні бір рет A, бір рет B болады (кездейсоқ ретпен), сондықтан
дүйсенбі дүйсенбімен салыстырылады. Нәтиже жұптардың таңбасын ауыстыру тестімен тексеріледі.
"""

from __future__ import annotations

import itertools
import math
import random
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import fmean, stdev
from typing import Final
from uuid import uuid4

from pydantic import ValidationError

from app.core.logger import get_logger
from app.schemas.lab import (
    Experiment,
    ExperimentBook,
    ExperimentCreate,
    ExperimentDay,
    ExperimentOutcome,
    ExperimentPlan,
    ExperimentVerdict,
    PlanRequest,
    Variant,
)

MAX_DAYS: Final = 84
MIN_PAIRS: Final = 7
ALPHA: Final = 0.05
Z_ALPHA: Final = 1.959964
Z_POWER: Final = 0.841621  # 80% қуат
EXACT_PAIRS: Final = 14
SHUFFLES: Final = 20_000

log = get_logger(__name__)


class ExperimentError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def plan(request: PlanRequest) -> ExperimentPlan:
    """Күтілген әсерді 80% ықтималдықпен байқауға жететін күн саны."""
    target = request.daily_mean * request.effect_pct / 100
    pairs = 2 * ((Z_ALPHA + Z_POWER) * request.daily_sd / target) ** 2 + Z_ALPHA**2 / 2
    days = max(14, math.ceil(pairs / 7) * 14)
    return ExperimentPlan(days=days, feasible=days <= MAX_DAYS)


def create(request: ExperimentCreate) -> Experiment:
    size = plan(request)
    if not size.feasible:
        raise ExperimentError("effect_too_small")
    experiment_id = uuid4().hex
    rng = random.Random(experiment_id)
    schedule: list[ExperimentDay] = []
    for block in range(0, size.days, 14):
        first = [rng.choice(list(Variant)) for _ in range(7)]
        second = [Variant.B if v is Variant.A else Variant.A for v in first]
        for offset, variant in enumerate(first + second):
            schedule.append(ExperimentDay(day=request.start + timedelta(days=block + offset), variant=variant))
    return Experiment(**request.model_dump(), id=experiment_id, created_at=datetime.now(UTC), schedule=schedule)


def record(experiment: Experiment, values: list[float | None], finish: bool) -> Experiment:
    if len(values) != len(experiment.schedule):
        raise ExperimentError("wrong_length")
    if any(v is not None and not math.isfinite(v) for v in values):
        raise ExperimentError("wrong_value")
    schedule = [d.model_copy(update={"value": v}) for d, v in zip(experiment.schedule, values, strict=True)]
    # Нәтиже тек соңында ашылады: ерте қарап тоқтату жалған жеңіс береді.
    return experiment.model_copy(
        update={"schedule": schedule, "finished": finish, "outcome": analyze(schedule) if finish else None}
    )


def analyze(schedule: list[ExperimentDay]) -> ExperimentOutcome:
    pairs: list[tuple[float, float]] = []
    for block in range(0, len(schedule), 14):
        for i in range(block, block + 7):
            got = {d.variant: d.value for d in (schedule[i], schedule[i + 7])}
            a, b = got[Variant.A], got[Variant.B]
            if a is not None and b is not None:
                pairs.append((a, b))
    if len(pairs) < MIN_PAIRS:
        return ExperimentOutcome(verdict=ExperimentVerdict.TOO_LITTLE, pairs=len(pairs))
    diffs = [b - a for a, b in pairs]
    mean, n = fmean(diffs), len(diffs)
    margin = _t975(n - 1) * stdev(diffs) / math.sqrt(n)
    p = _sign_flip(diffs)
    verdict = ExperimentVerdict.UNCLEAR
    if p < ALPHA:
        verdict = ExperimentVerdict.BETTER if mean > 0 else ExperimentVerdict.WORSE
    return ExperimentOutcome(
        verdict=verdict,
        pairs=n,
        mean_a=round(fmean(a for a, _ in pairs), 2),
        mean_b=round(fmean(b for _, b in pairs), 2),
        difference=round(mean, 2),
        low=round(mean - margin, 2),
        high=round(mean + margin, 2),
        p_value=round(p, 4),
    )


def _sign_flip(diffs: list[float]) -> float:
    """A мен B бірдей болса, осындай не үлкенірек айырма қаншалықты жиі кездеседі."""
    limit = abs(sum(diffs)) * (1 - 1e-12)
    if len(diffs) <= EXACT_PAIRS:
        signs = itertools.product((1, -1), repeat=len(diffs))
        return sum(abs(sum(s * d for s, d in zip(row, diffs, strict=True))) >= limit for row in signs) / 2 ** len(diffs)
    rng = random.Random(0)
    hits = sum(abs(sum(d if rng.random() < 0.5 else -d for d in diffs)) >= limit for _ in range(SHUFFLES))
    return (hits + 1) / (SHUFFLES + 1)


def _t975(df: int) -> float:
    """Стьюдент квантилі, Корниш–Фишер жіктеуі (df ≥ 6 үшін қате 0,1%-дан аз)."""
    z = Z_ALPHA
    return (
        z
        + (z**3 + z) / (4 * df)
        + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * df**2)
        + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * df**3)
    )


class ExperimentStore:
    def __init__(self, path: Path | None) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._book = self._read()

    def _read(self) -> ExperimentBook:
        if self._path is None or not self._path.is_file():
            return ExperimentBook()
        try:
            return ExperimentBook.model_validate_json(self._path.read_text(encoding="utf-8"))
        except (OSError, ValidationError):
            # Оқылмаған файл үстінен жазылмайды: көшірмесі сақталады.
            log.warning("experiments_unreadable", error_code="experiments_invalid")
            self._path.replace(self._path.with_suffix(".broken.json"))
            return ExperimentBook()

    def _write(self, items: list[Experiment]) -> None:
        book = ExperimentBook(items=items)
        if self._path is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(".tmp")
            temporary.write_text(book.model_dump_json(indent=1), encoding="utf-8")
            temporary.replace(self._path)
        self._book = book

    def list(self) -> list[Experiment]:
        return sorted(self._book.items, key=lambda e: e.created_at, reverse=True)

    def get(self, experiment_id: str) -> Experiment | None:
        return next((e for e in self._book.items if e.id == experiment_id), None)

    def save(self, experiment: Experiment) -> Experiment:
        with self._lock:
            self._write([e for e in self._book.items if e.id != experiment.id] + [experiment])
        return experiment

    def delete(self, experiment_id: str) -> bool:
        with self._lock:
            rest = [e for e in self._book.items if e.id != experiment_id]
            if len(rest) == len(self._book.items):
                return False
            self._write(rest)
        return True
