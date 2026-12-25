"""«Егер … болса?»: болжамды детерминистік қайта есептеу (LLM-сіз)."""

from __future__ import annotations

import re
from typing import Final

from app.schemas.finance import ForecastPoint, ScenarioBaseline
from app.schemas.scenario import (
    ScenarioChange,
    ScenarioDirection,
    ScenarioFrequency,
    ScenarioResult,
    ScenarioTarget,
    ScenarioUnit,
)

_NUMBER: Final = re.compile(
    r"(\d{1,3}(?:[\s\u00a0\u202f]\d{3})+(?!\d)|\d+(?:[.,]\d+)?)\s*(мың|тыс|млн|миллион)?", re.IGNORECASE
)
_SCALES: Final = {"": 1, "мың": 1_000, "тыс": 1_000, "млн": 1_000_000, "миллион": 1_000_000}


class ScenarioError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _monthly_amount(change: ScenarioChange, point: ForecastPoint, baseline: ScenarioBaseline) -> float:
    if change.unit is ScenarioUnit.MONEY:
        return change.value
    if change.category is not None:
        if change.target is not ScenarioTarget.EXPENSE:
            raise ScenarioError("unknown_category")
        name = change.category.strip().casefold()
        base = next((c.amount for c in baseline.categories if c.category.casefold() == name), None)
        if base is None:
            raise ScenarioError("unknown_category")
    else:
        base = point.income if change.target is ScenarioTarget.INCOME else point.expense
    return base * change.value / 100


def calculate(baseline: ScenarioBaseline, changes: list[ScenarioChange]) -> ScenarioResult:
    months = [p.month for p in baseline.forecast]
    if any(c.start_month is not None and c.start_month not in months for c in changes):
        raise ScenarioError("month_out_of_range")

    after: list[ForecastPoint] = []
    shift = 0.0  # бастапқы болжамнан жинақталған ауытқу: дөңгелектеу қателері қосылмайды
    for index, point in enumerate(baseline.forecast):
        totals = {ScenarioTarget.INCOME: point.income, ScenarioTarget.EXPENSE: point.expense}
        for change in changes:
            start = months.index(change.start_month) if change.start_month else 0
            active = index == start if change.frequency is ScenarioFrequency.ONCE else index >= start
            # Санат тексерісі ай белсенді болмаса да орындалады.
            amount = _monthly_amount(change, point, baseline)
            if active:
                totals[change.target] += amount if change.direction is ScenarioDirection.INCREASE else -amount
        income = max(0.0, totals[ScenarioTarget.INCOME])
        expense = max(0.0, totals[ScenarioTarget.EXPENSE])
        shift += (income - expense) - (point.income - point.expense)
        after.append(
            ForecastPoint(
                month=point.month,
                income=round(income, 2),
                expense=round(expense, 2),
                net=round(income - expense, 2),
                balance=round(point.balance + shift, 2),
            )
        )

    return ScenarioResult(
        closing_balance=baseline.closing_balance,
        before=baseline.forecast,
        after=after,
        balance_change=round(after[-1].balance - baseline.forecast[-1].balance, 2),
        negative_before=next((p.month for p in baseline.forecast if p.balance < 0), None),
        negative_after=next((p.month for p in after if p.balance < 0), None),
        extra_income_needed=round(max(0.0, *(-p.balance / (i + 1) for i, p in enumerate(after))), 2),
    )


def unverified_values(question: str, changes: list[ScenarioChange]) -> list[int]:
    """Модель берген сан пайдаланушы сұрағында бар ма («250 мың» = 250000)."""
    known = {
        round(float(re.sub(r"\s", "", number).replace(",", ".")) * _SCALES[scale.lower()], 2)
        for number, scale in _NUMBER.findall(question)
    }
    return [i for i, c in enumerate(changes) if round(c.value, 2) not in known]
