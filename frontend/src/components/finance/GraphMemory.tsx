import { useEffect, useState, type FormEvent } from "react";

import { api } from "../../lib/api";
import { formatDate, formatMoney } from "../../lib/format";
import type { MemoryNode, MemoryView, ReportRecord } from "../../types/api";
import { monthLabel } from "./FinanceExtras";
import "./graph-memory.css";

const STATUS: Record<MemoryNode["status"], string> = {
  changed: "Өзгерді",
  same: "Қайта есептелді, мәні сол",
  kept: "Есептемей сақталды",
  untouched: "Қозғалмады",
};

interface Draft {
  month: string;
  delta: string;
}

const signed = (value: number) => (value > 0 ? "+" : "") + formatMoney(value);
const parse = (text: string) => Number(text.replace(/\s/g, "").replace(",", ".").replace("−", "-"));

/** Есептің графтық жадысы: түзетуден кейін тек әсерленген түйіндер қайта есептеледі. */
export function GraphMemory({ report }: { report: ReportRecord }) {
  const id = report.file.report_id;
  const [view, setView] = useState<MemoryView | null>(null);
  const [missing, setMissing] = useState(false);
  const [drafts, setDrafts] = useState<Draft[]>([{ month: "", delta: "" }]);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    api
      .memory(id)
      .then((value) => live && setView(value))
      .catch(() => live && setMissing(true));
    return () => {
      live = false;
    };
  }, [id]);

  const months = view?.nodes.filter((n) => n.kind === "month") ?? [];
  const basis = view?.edges.filter((e) => e.target === "average").map((e) => e.source.slice("month:".length)) ?? [];
  const corrections = drafts
    .map((d) => ({ month: d.month, delta: parse(d.delta) }))
    .filter((c) => c.month && Number.isFinite(c.delta) && Math.round(c.delta * 100) !== 0);
  const ready = corrections.length === drafts.length && new Set(corrections.map((c) => c.month)).size === drafts.length;

  const run = async (action: () => Promise<MemoryView>) => {
    setBusy(true);
    setNote(null);
    try {
      setView(await action());
    } catch {
      setNote("Түзету сақталмады. Сервердің іске қосылғанын тексеріп, қайталап көріңіз.");
    } finally {
      setBusy(false);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (ready && !busy) void run(() => api.correctMemory(id, corrections));
  };

  // Екі айдағы қарсы түзету: үшінші айдың болжамы өзгермейтінін көрсетеді.
  const example = () => {
    const outside = [...months].reverse().find((m) => m.month && !basis.includes(m.month))?.month;
    const inside = basis[basis.length - 1];
    if (!outside || !inside) return;
    setDrafts([
      { month: outside, delta: "-20000" },
      { month: inside, delta: "10000" },
    ]);
  };

  const patch = (index: number, value: Partial<Draft>) =>
    setDrafts(drafts.map((d, i) => (i === index ? { ...d, ...value } : d)));

  return (
    <section className="memory" aria-labelledby="memory-title">
      <h2 id="memory-title">Графтық жады</h2>
      <p className="memory-lead">
        Есептің айлық жиынтықтары мен олардан шыққан көрсеткіштер байланыс ретінде сақталады. Бір айдың сомасын
        түзетсеңіз, тек соған тәуелді түйіндер қайта есептеледі. Негізі: {formatDate(report.period_start)} –{" "}
        {formatDate(report.period_end)} үзіндісі.
      </p>

      {missing && <p className="memory-note">Бұл есепте графтық жады жоқ. CSV файлын қайта талдаңыз.</p>}

      {view && (
        <>
          <form onSubmit={submit} className="memory-form">
            {drafts.map((draft, index) => (
              <div key={index} className="memory-row">
                <select aria-label="Түзетілетін ай" value={draft.month} onChange={(e) => patch(index, { month: e.target.value })}>
                  <option value="">Айды таңдаңыз</option>
                  {months.map((m) => (
                    <option key={m.id} value={m.month ?? ""}>
                      {monthLabel(m.month ?? "")}
                    </option>
                  ))}
                </select>
                <input
                  aria-label="Түзету сомасы, теңге"
                  inputMode="decimal"
                  placeholder="Мысалы: -20000"
                  value={draft.delta}
                  onChange={(e) => patch(index, { delta: e.target.value })}
                />
                {drafts.length > 1 && (
                  <button type="button" aria-label="Жолды алып тастау" onClick={() => setDrafts(drafts.filter((_, i) => i !== index))}>
                    ×
                  </button>
                )}
              </div>
            ))}
            <div className="memory-actions">
              <button type="submit" className="btn-primary" disabled={!ready || busy}>
                Қайта есептеу
              </button>
              {drafts.length < 5 && (
                <button type="button" className="plain" onClick={() => setDrafts([...drafts, { month: "", delta: "" }])}>
                  Тағы бір ай
                </button>
              )}
              <button type="button" className="plain" onClick={example}>
                Мысал толтыру
              </button>
            </div>
          </form>

          <div aria-live="polite">
            {note && <p className="memory-note">{note}</p>}
            <p className="memory-summary">
              {view.revisions.length
                ? `Қайта есептелген түйін: ${view.recomputed} / ${view.total}. Есептемей сақталған болжам: ${
                    view.nodes.filter((n) => n.status === "kept").length
                  }.`
                : `Жадыда ${view.total} түйін және ${view.edges.length} байланыс бар. Әзірге түзету жоқ.`}
            </p>
          </div>

          <Graph view={view} />

          <table className="memory-table">
            <thead>
              <tr>
                <th scope="col">Көрсеткіш</th>
                <th scope="col">Түзетуге дейін</th>
                <th scope="col">Кейін</th>
                <th scope="col">Күйі</th>
              </tr>
            </thead>
            <tbody>
              {view.nodes
                .filter((n) => n.kind !== "month")
                .map((n) => (
                  <tr key={n.id}>
                    <th scope="row">{title(n)}</th>
                    <td>{formatMoney(n.before)}</td>
                    <td>{formatMoney(n.after)}</td>
                    <td data-status={n.status}>{STATUS[n.status]}</td>
                  </tr>
                ))}
            </tbody>
          </table>

          {view.revisions.length > 0 && (
            <div className="memory-history">
              <h3>Жадыдағы түзетулер</h3>
              <ol>
                {view.revisions.map((r) => (
                  <li key={r.number}>
                    {r.corrections.map((c) => `${monthLabel(c.month)}: ${signed(c.delta)}`).join("; ")}
                  </li>
                ))}
              </ol>
              <button type="button" className="plain" disabled={busy} onClick={() => void run(() => api.resetMemory(id))}>
                Бастапқы есепке оралу
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function title(node: MemoryNode): string {
  if (node.kind === "closing") return "Соңғы қалдық";
  if (node.kind === "average") return "Орташа айлық ағын";
  return (node.kind === "forecast" ? "Болжам: " : "") + monthLabel(node.month ?? "");
}

const ROW = 34;
const NODE = { width: 164, height: 28 };
const COLUMNS = [0, 218, 436];

/** Тәуелділік графы: айлар -> қалдық пен орташа -> болжамдар. */
function Graph({ view }: { view: MemoryView }) {
  const months = view.nodes.filter((n) => n.kind === "month");
  const forecasts = view.nodes.filter((n) => n.kind === "forecast");
  const height = Math.max(months.length, 6) * ROW;
  const place = new Map<string, { x: number; y: number }>();
  months.forEach((n, i) => place.set(n.id, { x: COLUMNS[0]!, y: i * ROW + 3 }));
  place.set("closing", { x: COLUMNS[1]!, y: height * 0.3 });
  place.set("average", { x: COLUMNS[1]!, y: height * 0.62 });
  forecasts.forEach((n, i) => place.set(n.id, { x: COLUMNS[2]!, y: height * (0.2 + i * 0.27) }));
  const status = new Map(view.nodes.map((n) => [n.id, n.status]));

  return (
    <div className="memory-graph">
      <svg viewBox={`0 0 ${COLUMNS[2]! + NODE.width} ${height}`} role="img" aria-label="Тәуелділік графы">
        {view.edges.map((edge) => {
          const from = place.get(edge.source)!;
          const to = place.get(edge.target)!;
          const x1 = from.x + NODE.width;
          const y1 = from.y + NODE.height / 2;
          const y2 = to.y + NODE.height / 2;
          const middle = (x1 + to.x) / 2;
          const active = status.get(edge.source) === "changed" && status.get(edge.target) !== "kept";
          return (
            <path
              key={edge.source + edge.target}
              d={`M${x1} ${y1}C${middle} ${y1} ${middle} ${y2} ${to.x} ${y2}`}
              data-active={active}
            />
          );
        })}
        {view.nodes.map((n) => {
          const point = place.get(n.id)!;
          return (
            <g key={n.id} data-status={n.status}>
              <rect x={point.x} y={point.y} width={NODE.width} height={NODE.height} rx={8} />
              <text x={point.x + 10} y={point.y + 18}>
                {n.kind === "closing" ? "Қалдық" : n.kind === "average" ? "Орташа" : monthLabel(n.month ?? "")}
              </text>
              <text x={point.x + NODE.width - 10} y={point.y + 18} textAnchor="end">
                {formatMoney(n.after)}
              </text>
              <title>{`${title(n)}: ${formatMoney(n.after)} (${STATUS[n.status]})`}</title>
            </g>
          );
        })}
      </svg>
      <ul className="memory-legend">
        {(Object.keys(STATUS) as MemoryNode["status"][]).map((key) => (
          <li key={key} data-status={key}>
            {STATUS[key]}
          </li>
        ))}
      </ul>
    </div>
  );
}
