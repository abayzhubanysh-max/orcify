"""Детектив: таза нәтиже неге өзгергенін болжамдарға бөліп, әрқайсысын деректермен тексереді.

Түсім өзгерісі төлем саны мен орташа төлемге дәл бөлінеді (ортаңғы нүкте әдісі), шығыс —
санаттарға. Бұл өзгерістің неден құралғанын көрсетеді; түпкі себепті иесі растайды.
"""

from __future__ import annotations

from statistics import fmean
from typing import Final

from app.core.scenario import ScenarioError
from app.schemas.finance import MonthDetail
from app.schemas.lab import DetectiveReport, Suspect, SuspectKind, SuspectStatus

COMPARE_MONTHS: Final = 3
CONFIRMED: Final = 0.25
PARTIAL: Final = 0.10
MEANINGFUL: Final = 0.03  # әдеттегі түсімнің үлесі
MAX_EXPENSES: Final = 6
MAX_CUSTOMERS: Final = 2


def investigate(history: list[MonthDetail], month: str | None = None) -> DetectiveReport:
    months = [m.month for m in history]
    index = len(history) - 1 if month is None else months.index(month) if month in months else -1
    if index < 1:
        raise ScenarioError("too_little_history" if len(history) < 2 else "month_out_of_range")
    current, past = history[index], history[max(0, index - COMPARE_MONTHS) : index]

    income, expense = fmean(m.income for m in past), fmean(m.expense for m in past)
    net_before, net_after = income - expense, current.income - current.expense
    change = net_after - net_before
    nets = [m.income - m.expense for m in history[:index]]
    report = DetectiveReport(
        month=current.month,
        months=months[1:],
        compared_months=[m.month for m in past],
        net_before=round(net_before, 2),
        net_after=round(net_after, 2),
        change=round(change, 2),
        meaningful=abs(change) >= MEANINGFUL * max(income, expense, 1.0),
        usual=min(nets) <= net_after <= max(nets) if len(nets) >= 4 else None,
        suspects=[],
    )
    if not report.meaningful:
        return report

    def add(kind: SuspectKind, title: str, before: float, after: float, effect: float) -> None:
        share = effect / change
        status = (
            SuspectStatus.CONFIRMED
            if share >= CONFIRMED
            else SuspectStatus.PARTIAL
            if share >= PARTIAL
            else SuspectStatus.REJECTED
        )
        report.suspects.append(
            Suspect(
                kind=kind, title=title, before=round(before, 2), after=round(after, 2),
                effect=round(effect, 2), share=round(share, 4), status=status,
            )
        )

    # Болжам әрқашан өзгеріс бағытымен айтылады: нәтиже түссе — «азайды», өссе — «көбейді».
    better = change > 0
    count0, count1 = fmean(m.payments for m in past), current.payments
    mean0, mean1 = income / count0 if count0 else 0.0, current.income / count1 if count1 else 0.0
    add(SuspectKind.PAYMENTS, "Төлемдер саны " + ("көбейді" if better else "азайды"), count0, count1, (count1 - count0) * (mean0 + mean1) / 2)
    add(SuspectKind.AVERAGE, "Орташа төлем " + ("өсті" if better else "төмендеді"), mean0, mean1, (mean1 - mean0) * (count0 + count1) / 2)

    spent = _compare([{c.category: c.amount for c in m.expense_by} for m in past], {c.category: c.amount for c in current.expense_by})
    for name, old, new in spent[:MAX_EXPENSES]:
        add(SuspectKind.EXPENSE, f"{name}: шығыс " + ("азайды" if better else "өсті"), old, new, old - new)
    paid = _compare([{c.name: c.amount for c in m.income_by} for m in past], {c.name: c.amount for c in current.income_by})
    if len(paid) > 1:
        for name, old, new in paid[:MAX_CUSTOMERS]:
            add(SuspectKind.CUSTOMER, f"{name}: түсім " + ("өсті" if better else "азайды"), old, new, new - old)
    report.suspects.sort(key=lambda s: s.share, reverse=True)
    return report


def _compare(past: list[dict[str, float]], current: dict[str, float]) -> list[tuple[str, float, float]]:
    names = {name for month in [*past, current] for name in month}
    rows = [(name, fmean(m.get(name, 0.0) for m in past), current.get(name, 0.0)) for name in sorted(names)]
    return sorted(rows, key=lambda r: abs(r[2] - r[1]), reverse=True)
