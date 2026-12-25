"""Цифрлық егіз: бизнестің келесі айларын Монте-Карло әдісімен 1000 рет ойнату.

Ай сайынғы түсім мен шығыс — қалыпты үлестірімнен. Орташасы мен шашырауы белгісіз
болғандықтан, олар да әр нұсқада таңдалады (дисперсия — кері хи-квадрат, орташа — қалыпты).
Сондықтан тарих қысқа болса, болжам ауқымы өзі кеңейеді.
"""

from __future__ import annotations

import math
import random
from statistics import stdev
from typing import Final

from app.core.scenario import ScenarioError, calculate
from app.schemas.finance import ForecastPoint, MonthDetail, ScenarioBaseline
from app.schemas.lab import FutureBand, FutureSet, FuturesResult
from app.schemas.scenario import ScenarioChange

RUNS: Final = 1000
MIN_MONTHS: Final = 3
BASIS_MONTHS: Final = 3  # болжам орташасы соңғы үш айдан алынады
SPREAD_MONTHS: Final = 12
SAMPLES: Final = 40
SEED: Final = 20261225


def _draw(rng: random.Random, center: list[float], history: list[float]) -> list[float]:
    n = len(history)
    spread = stdev(history)
    sigma = spread * math.sqrt((n - 1) / rng.gammavariate((n - 1) / 2, 2)) if spread else 0.0
    # Орташаның қатесі барлық айға ортақ: сәтсіз болжам келесі айда өздігінен түзелмейді.
    shift = rng.gauss(0, sigma / math.sqrt(min(n, BASIS_MONTHS)))
    return [max(0.0, c + shift + rng.gauss(0, sigma)) for c in center]


def simulate(
    baseline: ScenarioBaseline, history: list[MonthDetail], changes: list[ScenarioChange], runs: int = RUNS
) -> FuturesResult:
    recent = history[-SPREAD_MONTHS:]
    if len(recent) < MIN_MONTHS:
        raise ScenarioError("too_little_history")
    rng = random.Random(SEED)
    before: list[list[float]] = []
    after: list[list[float]] = []
    for _ in range(runs):
        income = _draw(rng, [p.income for p in baseline.forecast], [m.income for m in recent])
        expense = _draw(rng, [p.expense for p in baseline.forecast], [m.expense for m in recent])
        balance, points = baseline.closing_balance, []
        for point, got, spent in zip(baseline.forecast, income, expense, strict=True):
            balance += got - spent
            points.append(ForecastPoint(month=point.month, income=got, expense=spent, net=got - spent, balance=balance))
        before.append([p.balance for p in points])
        # Екі жағдай бірдей кездейсоқ айларды өткереді: айырма тек шешімнен туады.
        world = baseline.model_copy(update={"forecast": points})
        after.append([p.balance for p in calculate(world, changes).after] if changes else before[-1])
    months = [p.month for p in baseline.forecast]
    return FuturesResult(
        runs=runs, history_months=len(recent), before=_summary(months, before), after=_summary(months, after)
    )


def _summary(months: list[str], paths: list[list[float]]) -> FutureSet:
    bands = []
    for i, month in enumerate(months):
        values = sorted(p[i] for p in paths)
        low, middle, high = (round(values[int(q * (len(values) - 1))], 2) for q in (0.1, 0.5, 0.9))
        bands.append(FutureBand(month=month, low=low, middle=middle, high=high))
    return FutureSet(
        bands=bands,
        shortfalls=sum(min(p) < 0 for p in paths),
        samples=[[round(v, 2) for v in p] for p in paths[:SAMPLES]],
    )


