/** Бэкендтегі детерминистік есептердің браузер нұсқасы: core/scenario.py, futures.py, experiments.py. */
import type {
  Experiment,
  ExperimentCreate,
  ExperimentOutcome,
  ExperimentPlan,
  ForecastPoint,
  FutureSet,
  FuturesResult,
  MemoryNode,
  MemoryRevision,
  MemoryView,
  PlanRequest,
  ReportRecord,
  ScenarioBaseline,
  ScenarioChange,
  ScenarioResult,
} from "../types/api";

const cents = (v: number) => Math.round(v * 100) / 100;
const mean = (list: number[]) => list.reduce((s, v) => s + v, 0) / list.length;
const stdev = (list: number[]) => {
  const m = mean(list);
  return Math.sqrt(list.reduce((s, v) => s + (v - m) ** 2, 0) / (list.length - 1));
};
export function seeded(seed: number): () => number {
  let s = seed | 0;
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t ^= t + Math.imul(t ^ (t >>> 7), 61 | t);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function amount(change: ScenarioChange, point: ForecastPoint, baseline: ScenarioBaseline): number {
  if (change.unit === "money") return change.value;
  if (!change.category) return ((change.target === "income" ? point.income : point.expense) * change.value) / 100;
  const name = change.category.trim().toLowerCase();
  const found = baseline.categories.find((c) => c.category.toLowerCase() === name);
  if (!found || change.target !== "expense") throw new RangeError("unknown_category");
  return (found.amount * change.value) / 100;
}

export function calculate(baseline: ScenarioBaseline, changes: ScenarioChange[]): ScenarioResult {
  const months = baseline.forecast.map((p) => p.month);
  let shift = 0;
  const after = baseline.forecast.map((point, index) => {
    const totals = { income: point.income, expense: point.expense };
    for (const change of changes) {
      const start = change.start_month ? months.indexOf(change.start_month) : 0;
      if (start < 0) throw new RangeError("month_out_of_range");
      const value = amount(change, point, baseline);
      if (change.frequency === "once" ? index === start : index >= start)
        totals[change.target] += change.direction === "increase" ? value : -value;
    }
    const income = Math.max(0, totals.income);
    const expense = Math.max(0, totals.expense);
    shift += income - expense - (point.income - point.expense);
    return {
      month: point.month,
      income: cents(income),
      expense: cents(expense),
      net: cents(income - expense),
      balance: cents(point.balance + shift),
    };
  });
  const negative = (list: ForecastPoint[]) => list.find((p) => p.balance < 0)?.month ?? null;
  return {
    closing_balance: baseline.closing_balance,
    before: baseline.forecast,
    after,
    balance_change: cents(after[after.length - 1]!.balance - baseline.forecast[baseline.forecast.length - 1]!.balance),
    negative_before: negative(baseline.forecast),
    negative_after: negative(after),
    extra_income_needed: cents(Math.max(0, ...after.map((p, i) => -p.balance / (i + 1)))),
  };
}

export interface MonthFlow {
  month: string;
  income: number;
  expense: number;
}

export function simulate(
  baseline: ScenarioBaseline,
  history: MonthFlow[],
  changes: ScenarioChange[],
  runs = 1000,
): FuturesResult | null {
  const recent = history.slice(-12);
  if (recent.length < 3) return null;
  const random = seeded(20261225);
  const gauss = () => Math.sqrt(-2 * Math.log(1 - random())) * Math.cos(2 * Math.PI * random());
  const draw = (center: number[], past: number[]) => {
    const n = past.length;
    let chi = 0;
    for (let i = 1; i < n; i++) chi += gauss() ** 2;
    const sigma = stdev(past) * Math.sqrt((n - 1) / chi);
    const shift = (gauss() * sigma) / Math.sqrt(Math.min(n, 3));
    return center.map((c) => Math.max(0, c + shift + gauss() * sigma));
  };
  const before: number[][] = [];
  const after: number[][] = [];
  for (let run = 0; run < runs; run++) {
    const income = draw(baseline.forecast.map((p) => p.income), recent.map((m) => m.income));
    const expense = draw(baseline.forecast.map((p) => p.expense), recent.map((m) => m.expense));
    let balance = baseline.closing_balance;
    const forecast = baseline.forecast.map((p, i) => {
      const net = income[i]! - expense[i]!;
      balance += net;
      return { month: p.month, income: income[i]!, expense: expense[i]!, net, balance };
    });
    const path = forecast.map((p) => p.balance);
    before.push(path);
    after.push(changes.length ? calculate({ ...baseline, forecast }, changes).after.map((p) => p.balance) : path);
  }
  const summary = (paths: number[][]): FutureSet => ({
    bands: baseline.forecast.map(({ month }, i) => {
      const values = paths.map((p) => p[i]!).sort((a, b) => a - b);
      const at = (q: number) => cents(values[Math.floor(q * (values.length - 1))]!);
      return { month, low: at(0.1), middle: at(0.5), high: at(0.9) };
    }),
    shortfalls: paths.filter((p) => Math.min(...p) < 0).length,
    samples: paths.slice(0, 40).map((p) => p.map(cents)),
  });
  return { runs, history_months: recent.length, before: summary(before), after: summary(after) };
}

const Z = 1.959964;
export function plan({ daily_mean, daily_sd, effect_pct }: PlanRequest): ExperimentPlan {
  const target = (daily_mean * effect_pct) / 100;
  const pairs = 2 * (((Z + 0.841621) * daily_sd) / target) ** 2 + Z ** 2 / 2;
  const days = Math.max(14, Math.ceil(pairs / 7) * 14);
  return { days, feasible: days <= 84 };
}

export function createExperiment(body: ExperimentCreate): Experiment {
  const schedule: Experiment["schedule"] = [];
  const start = Date.parse(body.start + "T00:00:00Z");
  const { days } = plan(body);
  for (let block = 0; block < days; block += 14) {
    const first = Array.from({ length: 7 }, () => (Math.random() < 0.5 ? "A" : "B") as "A" | "B");
    const order = [...first, ...first.map((v) => (v === "A" ? "B" : "A") as "A" | "B")];
    order.forEach((variant, i) =>
      schedule.push({ day: new Date(start + (block + i) * 86_400_000).toISOString().slice(0, 10), variant, value: null }),
    );
  }
  return {
    ...body,
    id: crypto.randomUUID().replace(/-/g, ""),
    created_at: new Date().toISOString(),
    schedule,
    finished: false,
    outcome: null,
  };
}

function signFlip(diffs: number[]): number {
  const limit = Math.abs(diffs.reduce((s, d) => s + d, 0)) * (1 - 1e-12);
  let hits = 0;
  if (diffs.length <= 14) {
    const total = 2 ** diffs.length;
    for (let mask = 0; mask < total; mask++)
      if (Math.abs(diffs.reduce((s, d, i) => s + (mask & (1 << i) ? -d : d), 0)) >= limit) hits++;
    return hits / total;
  }
  const random = seeded(1);
  for (let i = 0; i < 20_000; i++)
    if (Math.abs(diffs.reduce((s, d) => s + (random() < 0.5 ? d : -d), 0)) >= limit) hits++;
  return (hits + 1) / 20_001;
}

export function analyze(schedule: Experiment["schedule"]): ExperimentOutcome {
  const pairs: [number, number][] = [];
  for (let block = 0; block < schedule.length; block += 14)
    for (let i = block; i < block + 7; i++) {
      const days = [schedule[i]!, schedule[i + 7]!];
      const a = days.find((d) => d.variant === "A")!.value;
      const b = days.find((d) => d.variant === "B")!.value;
      if (a !== null && b !== null) pairs.push([a, b]);
    }
  const n = pairs.length;
  const empty = { mean_a: null, mean_b: null, difference: null, low: null, high: null, p_value: null };
  if (n < 7) return { verdict: "too_little", pairs: n, ...empty };
  const diffs = pairs.map(([a, b]) => b - a);
  const middle = mean(diffs);
  const df = n - 1;
  const t =
    Z +
    (Z ** 3 + Z) / (4 * df) +
    (5 * Z ** 5 + 16 * Z ** 3 + 3 * Z) / (96 * df ** 2) +
    (3 * Z ** 7 + 19 * Z ** 5 + 17 * Z ** 3 - 15 * Z) / (384 * df ** 3);
  const margin = (t * stdev(diffs)) / Math.sqrt(n);
  const p = signFlip(diffs);
  return {
    verdict: p >= 0.05 ? "unclear" : middle > 0 ? "better" : "worse",
    pairs: n,
    mean_a: cents(mean(pairs.map((x) => x[0]))),
    mean_b: cents(mean(pairs.map((x) => x[1]))),
    difference: cents(middle),
    low: cents(middle - margin),
    high: cents(middle + margin),
    p_value: Math.round(p * 10_000) / 10_000,
  };
}

/** Банктік дөңгелектеу (backend ROUND_HALF_EVEN). */
const divide = (total: number, parts: number) => {
  const value = total / parts;
  const low = Math.floor(value);
  const rest = value - low;
  if (rest !== 0.5) return Math.round(value);
  return low % 2 === 0 ? low : low + 1;
};

/** Графтық жады: backend/app/core/graph_memory.py есебінің браузердегі нұсқасы (бүтін тиынмен). */
export function remember(
  report: ReportRecord,
  baseline: ScenarioBaseline,
  history: MonthFlow[],
  revisions: MemoryRevision[],
): MemoryView | null {
  const tiyn = (value: number) => Math.round(value * 100);
  if (!history.length || !baseline.forecast.length) return null;
  const months = history.map((m) => ({ month: m.month, net: tiyn(m.income) - tiyn(m.expense) }));
  const basis = months.slice(-3).map((m) => m.month);
  // Тарихта тек толық айлар бар: аяқталмаған соңғы ай есептің жиынтығынан шығады.
  const last = report.period_end.slice(0, 7);
  if (!months.some((m) => m.month === last))
    months.push({ month: last, net: tiyn(report.net) - months.reduce((sum, m) => sum + m.net, 0) });

  const collect = (items: MemoryRevision[]) => {
    const map = new Map<string, number>();
    for (const c of items.flatMap((r) => r.corrections)) map.set(c.month, (map.get(c.month) ?? 0) + tiyn(c.delta));
    return map;
  };
  const prior = collect(revisions.slice(0, -1));
  const delta = collect(revisions.slice(-1));
  const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);
  const net = new Map(months.map((m) => [m.month, m.net + (prior.get(m.month) ?? 0)]));
  const n = basis.length;
  const closing = tiyn(report.closing_balance) + sum([...prior.values()]);
  const basisSum = sum(basis.map((m) => net.get(m) ?? 0));
  const totalChange = sum([...delta.values()]);
  const basisChange = sum(basis.map((m) => delta.get(m) ?? 0));
  const changed = [...delta.values()].some((v) => v !== 0);
  const basisTouched = basis.some((m) => delta.get(m));

  const node = (
    id: string,
    kind: MemoryNode["kind"],
    before: number,
    after: number,
    status: MemoryNode["status"],
    month: string | null = null,
  ): MemoryNode => ({ id, kind, month, before: before / 100, after: after / 100, status });
  const recomputed = (before: number, after: number, touched: boolean): MemoryNode["status"] =>
    !touched ? "untouched" : before !== after ? "changed" : "same";

  const nodes = months.map((m) => {
    const before = net.get(m.month) ?? 0;
    const change = delta.get(m.month) ?? 0;
    return node("month:" + m.month, "month", before, before + change, change ? "changed" : "untouched", m.month);
  });
  nodes.push(node("closing", "closing", closing, closing + totalChange, recomputed(closing, closing + totalChange, changed)));
  const average = divide(basisSum, n);
  const newAverage = divide(basisSum + basisChange, n);
  nodes.push(node("average", "average", average, newAverage, recomputed(average, newAverage, basisTouched)));
  baseline.forecast.forEach((point, index) => {
    const k = index + 1;
    const before = divide(n * closing + k * basisSum, n);
    const keep = changed && n * totalChange + k * basisChange === 0;
    const after = keep ? before : divide(n * (closing + totalChange) + k * (basisSum + basisChange), n);
    nodes.push(node("forecast:" + k, "forecast", before, after, keep ? "kept" : recomputed(before, after, changed), point.month));
  });

  const edges = [
    ...months.map((m) => ({ source: "month:" + m.month, target: "closing" })),
    ...basis.map((m) => ({ source: "month:" + m, target: "average" })),
    ...baseline.forecast.flatMap((_, i) => [
      { source: "closing", target: "forecast:" + (i + 1) },
      { source: "average", target: "forecast:" + (i + 1) },
    ]),
  ];
  return {
    nodes,
    edges,
    revisions,
    recomputed: nodes.filter((x) => x.status === "changed" || x.status === "same").length,
    total: nodes.length,
  };
}
