import { describe, expect, it } from "vitest";
import type { ForecastPoint, ScenarioResult } from "../types/api";
import { inMonth, ticks, verdict } from "./scenario";

const point = (month: string, balance: number): ForecastPoint => ({ month, income: 0, expense: 0, net: 0, balance });
const result = (patch: Partial<ScenarioResult>): ScenarioResult => ({
  closing_balance: 0,
  before: [point("2027-01", 600000)],
  after: [point("2027-01", 600000)],
  balance_change: 0,
  negative_before: null,
  negative_after: null,
  extra_income_needed: 0,
  ...patch,
});

describe("What-if verdict", () => {
  it("names the month when money runs out and the income needed", () => {
    const v = verdict(
      result({
        after: [point("2027-01", -150000)],
        balance_change: -750000,
        negative_after: "2027-01",
        extra_income_needed: 50000,
      }),
    );
    expect(v.tone).toBe("bad");
    expect(v.title).toBe("Ақша 2027 жылғы қаңтарда жетпей қалады");
    expect(v.detail.replace(/\s/g, " ")).toMatch(/50.000 ₸ қосымша түсім керек/);
    expect(v.detail).not.toContain("Өзгеріссіз де");
  });
  it("says when the gap existed before the change", () => {
    expect(verdict(result({ negative_before: "2027-01", negative_after: "2026-12" })).detail).toContain("Өзгеріссіз де");
  });
  it("recognises a change that removes the gap", () => {
    expect(verdict(result({ negative_before: "2027-01", balance_change: 9 })).tone).toBe("good");
  });
  it("stays calm when a cost is affordable", () => {
    expect(verdict(result({ balance_change: -10 })).tone).toBe("calm");
  });
  it("uses Kazakh locative month names", () => expect(inMonth("2026-09")).toBe("2026 жылғы қыркүйекте"));
});

it("axis ticks are round, include zero and cover the data", () => {
  for (const data of [[0], [-150000, 600000], [4200000], [-9, -1]]) {
    const t = ticks(data);
    expect(t).toContain(0);
    expect(t[0]!).toBeLessThanOrEqual(Math.min(...data));
    expect(t[t.length - 1]!).toBeGreaterThanOrEqual(Math.max(...data));
    expect(t.length).toBeLessThanOrEqual(7);
  }
});
