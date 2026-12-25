"""«Зертхана» демосы: ойдан шығарылған кофехананың 12 айлық үзіндісі.

Соңғы айға белгілі оқиға салынған: корпоративтік клиент кетті және сүт өнімдері қымбаттады.
Іске қосу: ``python scripts/build_lab_demo.py``.
"""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "frontend" / "public" / "samples" / "coffee_demo_12m.csv"
SEASON = [1.02, 0.92, 0.95, 1.0, 1.03, 1.06, 1.0, 0.95, 0.97, 1.04, 1.02, 1.0]  # желтоқсан -> қараша


def main() -> None:
    rng = random.Random(7)
    rows: list[tuple[date, float, str, str, str]] = []
    day = date(2025, 12, 1)
    while day <= date(2026, 11, 30):
        index = (day.year - 2025) * 12 + day.month - 12
        last = index == 11
        weekend = 1.35 if day.weekday() >= 5 else 1.0
        for _ in range(max(2, round(rng.gauss(10 * SEASON[index] * weekend, 1.8)))):
            rows.append((day, round(rng.gauss(8200, 2300), -1), "Түсім", "Кофехана сатылымы", "Касса"))
        if day.weekday() == 1 and not last:
            rows.append((day, 118000 + rng.randrange(-6, 7) * 1000, "Түсім", "ЖШС «Көктем Офис»", "Кеңсеге кофе"))
        if day.weekday() == 0:
            cost = rng.gauss(205000, 12000) * (1.32 if last else 1)
            rows.append((day, -round(cost, -2), "Өнімдер", "ЖШС «Сүт Әлемі»", "Сүт, дән, десерт"))
        monthly = {
            5: (-1250000, "Жалақы", "Қызметкерлер", "Айлық жалақы"),
            3: (-520000, "Жалға алу", "ЖК Сериков", "Үй-жай"),
            12: (-rng.randrange(70, 95) * 1000, "Коммуналдық", "АҚ «Қала Энерго»", "Жарық, су"),
            16: (-rng.randrange(80, 120) * 1000, "Жарнама", "Instagram", "Жарнама"),
            24: (-190000, "Салықтар", "МКД", "Салық"),
        }
        if day.day in monthly:
            rows.append((day, *monthly[day.day]))
        day += timedelta(days=1)
    with OUT.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(["Күні", "Сома", "Санат", "Контрагент", "Төлем мақсаты", "Валюта"])
        for when, amount, category, name, purpose in rows:
            writer.writerow([f"{when:%d.%m.%Y}", f"{max(amount, 1500) if amount > 0 else amount:.0f}", category, name, purpose, "KZT"])


if __name__ == "__main__":
    main()
