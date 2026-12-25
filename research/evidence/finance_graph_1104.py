"""Қаржы графы: 1 104 түзету нұсқасы, бес қайта есептеу тәсілі және толық есеппен салыстыру.

Әр нұсқада түзету CSV төлеміне енгізіліп, қолданбаның analyze_csv функциясы толық
орындалады; нәтиже графтық жадының (backend/app/core/graph_memory.py) таңдамалы
есебімен тиынға дейін салыстырылады. Модель шақырылмайды.

    python finance_graph_1104.py            # репозиторий түбірі автоматты табылады
"""

from __future__ import annotations

import csv
import sys
from itertools import combinations, product
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]).resolve()
sys.path[:0] = [str(root / "backend"), str(root)]

from app.core import graph_memory  # noqa: E402
from app.schemas.finance import FinanceMetrics  # noqa: E402
from app.schemas.memory import MemoryCorrection, NodeStatus  # noqa: E402
from mcp_servers.local_finance_server.analysis import analyze_csv  # noqa: E402

OPENING = 150_000
AMOUNTS = (-20_000, -10_000, 10_000, 20_000)
lines = (root / "frontend/public/samples/coffee_demo_12m.csv").read_text(encoding="utf-8-sig").splitlines()


def analyze(rows: list[str]) -> FinanceMetrics:
    return FinanceMetrics.model_validate(analyze_csv("\n".join(rows), OPENING).model_dump())


def first_rows() -> dict[str, int]:
    """Әр айдағы 20 000 теңгеден үлкен бірінші төлемнің жол нөмірі (тақырыптан кейін 1-ден)."""
    found: dict[str, int] = {}
    for number, line in enumerate(lines[1:], start=1):
        day, amount, *_ = line.split(";")
        if abs(float(amount.replace(",", "."))) > 20_000:
            found.setdefault(f"{day[6:10]}-{day[3:5]}", number)
    return found


ROW = first_rows()
memory = graph_memory.build(analyze(lines))
assert memory is not None
months = [m.month for m in memory.months]
totals = {"full": 0, "general": 0, "exact": 0, "intermediate": 0, "horizon": 0}
balance_only_kept = balance_only_wrong = kept = 0
table: list[list[object]] = []

for size in (1, 2):
    for chosen in combinations(months, size):
        for deltas in product(AMOUNTS, repeat=size):
            corrections = [MemoryCorrection(month=m, delta=d) for m, d in zip(chosen, deltas, strict=True)]
            changed = list(lines)
            for c in corrections:
                day, amount, *rest = changed[ROW[c.month]].split(";")
                value = float(amount.replace(",", ".")) + c.delta
                changed[ROW[c.month]] = ";".join([day, f"{value:.2f}".replace(".", ","), *rest])
            full = analyze(changed)
            view = graph_memory.evaluate(graph_memory.add_revision(memory, corrections))
            nodes = {n.id: n for n in view.nodes}
            balances = [p.balance for p in full.forecast]
            errors = [abs(nodes["closing"].after - full.closing_balance)]
            errors += [abs(nodes[f"forecast:{k}"].after - value) for k, value in enumerate(balances, start=1)]

            c_sum = sum(deltas)
            s_sum = sum(d for m, d in zip(chosen, deltas, strict=True) if m in memory.basis)
            in_basis = any(m in memory.basis for m in chosen)
            common = size + 1  # өзгерген айлар және соңғы қалдық
            counts = {
                "full": view.total,
                "general": common + 1 + 3,
                "exact": common + int(in_basis) + 3,
                "intermediate": common + int(in_basis) + (0 if c_sum == 0 and s_sum == 0 else 3),
                "horizon": view.recomputed,
            }
            for key, value in counts.items():
                totals[key] += value
            kept += sum(n.status is NodeStatus.KEPT for n in view.nodes)
            if c_sum == 0:  # «қалдық өзгермесе, болжамдар сақталады» деген қате ереже
                balance_only_kept += 3
                balance_only_wrong += sum(nodes[f"forecast:{k}"].after != nodes[f"forecast:{k}"].before for k in (1, 2, 3))
            table.append(
                [" ".join(chosen), " ".join(map(str, deltas)), " ".join(str(ROW[m]) for m in chosen), c_sum, s_sum,
                 *counts.values(), full.closing_balance, *balances, f"{max(errors):.2f}"]
            )

output = Path(__file__).with_name("finance_graph_1104.csv")
with output.open("w", encoding="utf-8-sig", newline="") as file:
    writer = csv.writer(file)
    writer.writerow(["months", "deltas", "csv_rows", "C", "S", *totals, "closing", "B1", "B2", "B3", "max_error_KZT"])
    writer.writerows(table)

max_error = max(float(row[-1]) for row in table)
print("cases", len(table), "node totals", totals)
print("kept forecasts", kept, "| balance-only rule kept", balance_only_kept, "wrong", balance_only_wrong)
print("max error KZT", max_error)
assert len(table) == 1104 and max_error == 0
assert totals == {"full": 18768, "general": 7680, "exact": 7068, "intermediate": 6600, "horizon": 6546}
assert (kept, balance_only_kept, balance_only_wrong) == (522, 792, 324)
print("OK")
