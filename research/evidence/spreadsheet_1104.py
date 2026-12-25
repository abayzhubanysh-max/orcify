"""1 104 нұсқаны электрондық кестеде тәуелсіз тексеру (Excel немесе LibreOffice Calc).

Айлық ағындар pandas-сыз, csv модулімен жиналады; болжамды кестенің формуласы есептейді.
Қолданбаның толық есебінен алынған мәндер finance_graph_1104.csv файлынан оқылады.

    python finance_graph_1104.py   # алдымен
    python spreadsheet_1104.py     # openpyxl қажет
"""

from __future__ import annotations

import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook

folder = Path(__file__).resolve().parent
OPENING = 150_000

monthly: defaultdict[str, Decimal] = defaultdict(Decimal)
with (folder.parents[1] / "frontend/public/samples/coffee_demo_12m.csv").open(encoding="utf-8-sig", newline="") as file:
    for row in list(csv.reader(file, delimiter=";"))[1:]:
        monthly[f"{row[0][6:10]}-{row[0][3:5]}"] += Decimal(row[1].replace(" ", "").replace(",", "."))
months = sorted(monthly)

with (folder / "finance_graph_1104.csv").open(encoding="utf-8-sig", newline="") as file:
    variants = list(csv.DictReader(file))

book = Workbook()
sheet = book.active
sheet.title = "1104"
sheet.append([*months, "opening", "B1_formula", "B2_formula", "B3_formula", "B1_app", "B2_app", "B3_app", "match"])
for number, variant in enumerate(variants, start=2):
    change = dict(zip(variant["months"].split(), map(int, variant["deltas"].split()), strict=True))
    values = [float(monthly[m] + change.get(m, 0)) for m in months]
    formulas = [f"=ROUND(100*(M{number}+SUM(A{number}:L{number})+{k}*AVERAGE(J{number}:L{number})),0)" for k in (1, 2, 3)]
    expected = [int(Decimal(variant[f"B{k}"]) * 100) for k in (1, 2, 3)]
    match = f"=(N{number}=Q{number})+(O{number}=R{number})+(P{number}=S{number})"
    sheet.append([*values, OPENING, *formulas, *expected, match])
total = len(variants) + 1
sheet["V1"] = "matched"
sheet["V2"] = f"=SUM(T2:T{total})"
sheet["W1"] = "of"
sheet["W2"] = 3 * len(variants)
sheet.freeze_panes = "A2"
book.save(folder / "spreadsheet_1104.xlsx")
print("rows", len(variants))
