import type { ScenarioChange, ScenarioResult } from "../types/api";
import { formatMoney } from "./format";

const IN_MONTH = [
  "қаңтарда",
  "ақпанда",
  "наурызда",
  "сәуірде",
  "мамырда",
  "маусымда",
  "шілдеде",
  "тамызда",
  "қыркүйекте",
  "қазанда",
  "қарашада",
  "желтоқсанда",
];
/** «2027-01» -> «2027 жылғы қаңтарда». */
export function inMonth(month: string): string {
  const [year, m] = month.split("-");
  return year + " жылғы " + (IN_MONTH[Number(m) - 1] ?? m);
}

export interface Verdict {
  tone: "bad" | "good" | "calm";
  title: string;
  detail: string;
}

/** Есеп нәтижесінің сөзбен айтылуы. Барлық сан бэкенд есебінен алынады. */
export function verdict(r: ScenarioResult): Verdict {
  const last = r.after[r.after.length - 1]!;
  const diff = r.balance_change;
  const end = "Болжам соңында, " + inMonth(last.month) + ", қалдық " + formatMoney(last.balance) + " болады";
  const compare =
    Math.abs(diff) < 1
      ? ", яғни өзгермейді."
      : ". Бұл қазіргі болжамнан " + formatMoney(Math.abs(diff)) + (diff > 0 ? " көп." : " аз.");
  const need =
    r.extra_income_needed > 0
      ? " Минусқа кетпеу үшін айына кемінде " + formatMoney(Math.ceil(r.extra_income_needed)) + " қосымша түсім керек."
      : "";
  if (r.negative_after) {
    const already = r.negative_before
      ? " Өзгеріссіз де қалдық " + inMonth(r.negative_before) + " минусқа кетер еді."
      : "";
    return {
      tone: "bad",
      title: "Ақша " + inMonth(r.negative_after) + " жетпей қалады",
      detail: end + compare + already + need,
    };
  }
  return {
    tone: r.negative_before || diff > 0 ? "good" : "calm",
    title: r.negative_before ? "Бұл өзгеріс қалдықты минустан шығарады" : "Ақша жетеді, қалдық минусқа кетпейді",
    detail: end + compare,
  };
}

export const blankChange = (): ScenarioChange => ({
  label: "Жаңа өзгеріс",
  target: "expense",
  direction: "increase",
  unit: "money",
  value: 100000,
  frequency: "monthly",
  start_month: null,
  category: null,
});

/** Ось белгілері: нөлді міндетті түрде қамтитын дөңгелек сандар. */
export function ticks(values: number[], count = 4): number[] {
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const raw = (high - low || 1) / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = ([1, 2, 2.5, 5, 10].find((n) => n * power >= raw) ?? 10) * power;
  const list: number[] = [];
  for (let i = Math.floor(low / step); i <= Math.ceil(high / step); i++) list.push(i * step);
  return list;
}
