import { describe, expect, it } from "vitest";

import recording from "../../public-demo/demo/data.json";
import type { ReportRecord, ScenarioAnswer } from "../types/api";
import { analyze, calculate, plan, remember, simulate, type MonthFlow } from "./calc";

const year = (recording.reports as unknown as ReportRecord[]).find((r) => r.file.report_id === recording.seed.year)!;
const history = (recording.history as Record<string, MonthFlow[]>)[recording.seed.year]!;
const answers = Object.entries(recording.answers as Record<string, unknown>);

describe("демо есептері бэкендпен бірдей", () => {
  it("«Егер … болса?» жазылған бэкенд нәтижесін қайталайды", () => {
    const recorded = answers.filter(([key]) => key.startsWith("scenario|")).map(([, v]) => v as ScenarioAnswer);
    expect(recorded.length).toBe(3);
    for (const { changes, result } of recorded) expect(calculate(year.baseline!, changes)).toEqual(result);
  });
  it("1000 болашақ: ауқым тарихтан туады, шешім тәуекелді өзгертеді", () => {
    const calm = simulate(year.baseline!, history, [])!;
    expect(calm).toEqual(simulate(year.baseline!, history, []));
    expect(calm.before).toEqual(calm.after);
    const { low, middle, high } = calm.after.bands[2]!;
    expect(low).toBeLessThan(middle);
    expect(middle).toBeLessThan(high);
    const barista = (recording.answers as unknown as Record<string, ScenarioAnswer>)["scenario|Айына 250 000 ₸-ге бариста алсам?"]!;
    expect(simulate(year.baseline!, history, barista.changes)!.after.shortfalls).toBeGreaterThan(calm.after.shortfalls);
    expect(simulate(year.baseline!, history.slice(0, 2), [])).toBeNull();
  });
  it("эксперимент: жоспар көлемі мен қорытынды", () => {
    expect(plan({ daily_mean: 100, daily_sd: 10, effect_pct: 30 })).toEqual({ days: 14, feasible: true });
    expect(plan({ daily_mean: 100, daily_sd: 60, effect_pct: 5 }).feasible).toBe(false);
    const days = (lift: number) =>
      Array.from({ length: 14 }, (_, i) => ({
        day: "2027-01-01",
        variant: (i < 7 ? "A" : "B") as "A" | "B",
        value: 100 + (i % 7) + (i < 7 ? 0 : lift + (i % 3)),
      }));
    expect(analyze(days(20)).verdict).toBe("better");
    expect(analyze(days(20)).p_value).toBe(0.0156);
    expect(analyze(days(-20)).verdict).toBe("worse");
    expect(analyze(days(0).slice(0, 14).map((d, i) => (i > 3 ? d : { ...d, value: null }))).verdict).toBe("too_little");
  });
});

it("графтық жады қарсы түзетуде үшінші болжамды есептемей сақтайды", () => {
  const history = ["2026-07", "2026-08", "2026-09"].map((month, i) => ({ month, income: 100 + i, expense: 40 }));
  const report = { period_end: "2026-10-29", net: 250, closing_balance: 1250 } as ReportRecord;
  const forecast = ["2026-11", "2026-12", "2027-01"].map((month) => ({ month, income: 0, expense: 0, net: 0, balance: 0 }));
  const revision = {
    number: 1,
    created_at: "",
    corrections: [
      { month: "2026-10", delta: -20000 },
      { month: "2026-09", delta: 10000 },
    ],
  };
  const view = remember(report, { closing_balance: 1250, forecast, categories: [] }, history, [revision])!;
  const status = Object.fromEntries(view.nodes.map((n) => [n.id, n.status]));
  expect(status["forecast:3"]).toBe("kept");
  expect(status["forecast:1"]).toBe("changed");
  expect(view.total).toBe(9);
  expect(view.recomputed).toBe(6);
});
