import { useEffect, useRef, useState, type FormEvent } from "react";

import { api } from "../../lib/api";
import { ApiError, DemoLimit } from "../../lib/errors";
import samples from "../../lib/samples.json";

import { formatDate, formatMoney } from "../../lib/format";
import { blankChange, ticks, verdict } from "../../lib/scenario";
import type { ReportRecord, ScenarioBaseline, ScenarioChange, ScenarioResult } from "../../types/api";
import { monthLabel } from "./FinanceExtras";
import { Futures } from "../lab/Futures";
import "./whatif.css";

const EXAMPLES = samples.scenario;
const KINDS = {
  "expense:increase": "Шығыс көбейеді",
  "expense:decrease": "Шығыс азаяды",
  "income:increase": "Түсім көбейеді",
  "income:decrease": "Түсім азаяды",
} as const;

/** «Егер … болса?»: ЖИ сұрақты өзгерістерге аударады, болжамды бэкенд есептейді, пайдаланушы түзете алады. */
export function WhatIf({ report, outdated }: { report: ReportRecord | null; outdated: boolean }) {
  return (
    <section className="whatif" aria-labelledby="whatif-title">
      <h2 id="whatif-title">Егер … болса?</h2>
      {report?.baseline ? (
        <Scenario
          key={report.file.report_id}
          id={report.file.report_id}
          baseline={report.baseline}
          period={formatDate(report.period_start) + " – " + formatDate(report.period_end)}
        />
      ) : (
        <p className="whatif-lead">
          Шешім қабылдамас бұрын оның ақшаға әсерін көріңіз.{" "}
          {outdated
            ? "Мұрағаттағы есептерде болжам сақталмаған. CSV файлын қайта талдасаңыз, осы жерде сұрақ қоя аласыз."
            : "Алдымен CSV файлын талдаңыз, сонда осы жерде сұрақ қоя аласыз."}
        </p>
      )}
    </section>
  );
}

function Scenario({ id, baseline, period }: { id: string; baseline: ScenarioBaseline; period: string }) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [changes, setChanges] = useState<ScenarioChange[]>([]);
  const [unverified, setUnverified] = useState<number[]>([]);
  const [result, setResult] = useState<ScenarioResult | null>(null);
  // Тек соңғы сұраныстың жауабы қолданылады.
  const turn = useRef(0);
  const timer = useRef<number>();
  useEffect(
    () => () => {
      turn.current += 1;
      window.clearTimeout(timer.current);
    },
    [],
  );

  const ask = async (text: string) => {
    const value = text.trim();
    if (value.length < 3 || busy) return;
    window.clearTimeout(timer.current);
    const mine = ++turn.current;
    setBusy(true);
    setNote(null);
    try {
      const answer = await api.askScenario(id, value);
      if (mine !== turn.current) return;
      setChanges(answer.changes);
      setUnverified(answer.unverified);
      setResult(answer.result);
      setNote(answer.clarification);
    } catch (error) {
      if (mine !== turn.current) return;
      setNote(
        error instanceof DemoLimit
          ? error.message
          : error instanceof ApiError && error.status === 503
          ? "ЖИ қазір қолжетімсіз. Өзгерісті төменде қолмен енгізіңіз, есеп онсыз да жұмыс істейді."
          : "Сұрақ өңделмеді. Сервердің іске қосылғанын тексеріп, қайталап көріңіз.",
      );
      if (error instanceof ApiError && error.status === 503 && !changes.length) edit([blankChange()]);
    } finally {
      if (mine === turn.current) setBusy(false);
    }
  };

  const edit = (next: ScenarioChange[]) => {
    window.clearTimeout(timer.current);
    const mine = ++turn.current;
    setBusy(false);
    setChanges(next);
    setUnverified([]);
    if (!next.length) return setResult(null);
    if (next.some((c) => !(c.value > 0))) return;
    timer.current = window.setTimeout(async () => {
      try {
        const updated = await api.calculateScenario(id, next);
        if (mine === turn.current) setResult(updated);
      } catch {
        if (mine === turn.current) setNote("Есеп жаңартылмады. Өзгерістерді тексеріңіз.");
      }
    }, 300);
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void ask(question);
  };
  const outcome = result && verdict(result);

  return (
    <>
      <p className="whatif-lead">Шешім қабылдамас бұрын оның ақшаға әсерін көріңіз. Негізі: {period} үзіндісі.</p>
      <form onSubmit={submit} className="whatif-ask">
        <input
          aria-label="Сценарий сұрағы"
          value={question}
          maxLength={600}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Мысалы: айына 250 000 ₸-ге бариста алсам?"
        />
        <button type="submit" className="btn-primary" disabled={busy || question.trim().length < 3}>
          {busy ? "Талдануда…" : "Есептеу"}
        </button>
      </form>
      <div className="whatif-examples">
        {EXAMPLES.map((text) => (
          <button
            type="button"
            key={text}
            disabled={busy}
            onClick={() => {
              setQuestion(text);
              void ask(text);
            }}
          >
            {text}
          </button>
        ))}
        {!changes.length && (
          <button type="button" className="plain" onClick={() => edit([blankChange()])}>
            Қолмен енгізу
          </button>
        )}
      </div>
      <div aria-live="polite">
        {note && <p className="whatif-note">{note}</p>}
        {outcome && (
          <div className="whatif-verdict" data-tone={outcome.tone}>
            <h3>{outcome.title}</h3>
            <p>{outcome.detail}</p>
          </div>
        )}
      </div>
      {!!changes.length && (
        <div className="whatif-body">
          {result && <Compare result={result} />}
          <div className="whatif-changes">
            <h3>Есепке алынған өзгерістер</h3>
            {changes.map((change, index) => (
              <ChangeRow
                key={index}
                change={change}
                baseline={baseline}
                doubt={unverified.includes(index)}
                onChange={(next) => edit(changes.map((c, i) => (i === index ? next : c)))}
                onRemove={() => edit(changes.filter((_, i) => i !== index))}
              />
            ))}
            {changes.length < 5 && (
              <button type="button" className="whatif-add" onClick={() => edit([...changes, blankChange()])}>
                Өзгеріс қосу
              </button>
            )}
          </div>
        </div>
      )}
      <Futures id={id} changes={result ? changes : []} result={result} />
      {result && (
        <p className="whatif-foot">
          Сандарды ЖИ емес, бағдарлама есептейді. Негізі – соңғы толық айлардың орташасы. Маусымдылық пен жалақыға
          қосылатын салықтар ескерілмеген.
        </p>
      )}
    </>
  );
}

function ChangeRow({
  change,
  baseline,
  doubt,
  onChange,
  onRemove,
}: {
  change: ScenarioChange;
  baseline: ScenarioBaseline;
  doubt: boolean;
  onChange: (next: ScenarioChange) => void;
  onRemove: () => void;
}) {
  const percent = change.unit === "percent";
  const patch = (value: Partial<ScenarioChange>) => {
    const next = { ...change, ...value };
    // Санат тек шығыс пайызына қатысты.
    if (next.unit !== "percent" || next.target !== "expense") next.category = null;
    onChange(next);
  };
  return (
    <fieldset className="whatif-change">
      <legend>{change.label}</legend>
      <button type="button" className="whatif-remove" onClick={onRemove} aria-label={change.label + ": алып тастау"}>
        ×
      </button>
      <select
        aria-label="Өзгеріс түрі"
        value={change.target + ":" + change.direction}
        onChange={(e) => {
          const [target, direction] = e.target.value.split(":") as [
            ScenarioChange["target"],
            ScenarioChange["direction"],
          ];
          patch({ target, direction });
        }}
      >
        {Object.entries(KINDS).map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
      <div className="whatif-value">
        <input
          type="number"
          aria-label="Мөлшері"
          min={0}
          step="any"
          value={change.value || ""}
          onChange={(e) => patch({ value: Number(e.target.value) })}
        />
        <select
          aria-label="Өлшем бірлігі"
          value={change.unit}
          onChange={(e) => {
            const unit = e.target.value as ScenarioChange["unit"];
            patch({ unit, value: unit === "percent" ? 10 : 100000 });
          }}
        >
          <option value="money">₸</option>
          <option value="percent">%</option>
        </select>
      </div>
      <select
        aria-label="Жиілігі"
        value={change.frequency}
        onChange={(e) => patch({ frequency: e.target.value as ScenarioChange["frequency"] })}
      >
        <option value="monthly">Ай сайын</option>
        <option value="once">Бір рет</option>
      </select>
      <select
        aria-label="Басталатын айы"
        value={change.start_month ?? baseline.forecast[0]?.month}
        onChange={(e) => patch({ start_month: e.target.value })}
      >
        {baseline.forecast.map((p) => (
          <option key={p.month} value={p.month}>
            {monthLabel(p.month)}
          </option>
        ))}
      </select>
      {percent && change.target === "expense" && baseline.categories.length > 0 && (
        <select
          aria-label="Шығыс санаты"
          className="wide"
          value={baseline.categories.find((c) => c.category.toLowerCase() === change.category?.toLowerCase())?.category ?? ""}
          onChange={(e) => patch({ category: e.target.value || null })}
        >
          <option value="">Барлық шығыс</option>
          {baseline.categories.map((c) => (
            <option key={c.category}>{c.category}</option>
          ))}
        </select>
      )}
      {doubt && <p role="alert">Бұл сан сұрағыңызда жоқ. Тексеріп алыңыз.</p>}
    </fieldset>
  );
}

const HEIGHT = 250;
const PAD = { top: 18, right: 18, bottom: 30, left: 74 };
/** Қалдық болжамы: өзгеріссіз (сұр) және өзгеріспен (акцент). */
function Compare({ result }: { result: ScenarioResult }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(560);
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    const node = box.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => entry && setWidth(Math.max(260, entry.contentRect.width)));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  const rows = [
    { label: "Қазір", before: result.closing_balance, after: result.closing_balance },
    ...result.before.map((p, i) => ({
      label: monthLabel(p.month),
      before: p.balance,
      after: result.after[i]?.balance ?? p.balance,
    })),
  ];
  const axis = ticks(rows.flatMap((r) => [r.before, r.after]));
  const low = axis[0]!;
  const high = axis[axis.length - 1]!;
  const x = (i: number) => PAD.left + (i * (width - PAD.left - PAD.right)) / (rows.length - 1);
  const y = (v: number) => PAD.top + ((high - v) / (high - low || 1)) * (HEIGHT - PAD.top - PAD.bottom);
  const line = (key: "before" | "after") => rows.map((r, i) => (i ? "L" : "M") + x(i) + " " + y(r[key])).join("");
  const active = hover === null ? null : rows[hover];
  return (
    <figure className="whatif-chart">
      <figcaption>
        <b>Айдың соңындағы қалдық</b>
        <span data-line="before">Өзгеріссіз</span>
        <span data-line="after">Өзгеріспен</span>
      </figcaption>
      <div ref={box} onPointerLeave={() => setHover(null)}>
        <svg width={width} height={HEIGHT} aria-hidden="true">
          {axis.map((v) => (
            <g key={v}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} data-zero={v === 0} />
              <text x={PAD.left - 10} y={y(v) + 4} textAnchor="end">
                {v === 0 ? "0" : axisLabel(v)}
              </text>
            </g>
          ))}
          {hover !== null && <line className="cross" x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={y(low)} />}
          <path d={line("before")} data-line="before" />
          <path d={line("after")} data-line="after" />
          {rows.map((r, i) => (
            <g key={r.label}>
              {i > 0 && <circle cx={x(i)} cy={y(r.before)} r={4} data-line="before" />}
              <circle cx={x(i)} cy={y(r.after)} r={4.5} data-line="after" />
              <text
                x={x(i)}
                y={HEIGHT - 8}
                textAnchor={i === 0 ? "start" : i === rows.length - 1 ? "end" : "middle"}
              >
                {width < 420 ? r.label.split(" ")[0] : r.label}
              </text>
              <rect
                x={x(i) - width / rows.length / 2}
                y={0}
                width={width / rows.length}
                height={HEIGHT}
                onPointerEnter={() => setHover(i)}
                onPointerDown={() => setHover(i)}
              />
            </g>
          ))}
        </svg>
        {active && hover !== null && (
          <div className="whatif-tip" style={{ left: Math.min(Math.max(x(hover), 95), width - 95) }}>
            <b>{active.label}</b>
            <span data-line="before">{formatMoney(active.before)}</span>
            <span data-line="after">{formatMoney(active.after)}</span>
          </div>
        )}
      </div>
      <table>
        <thead>
          <tr>
            <th scope="col">Ай</th>
            <th scope="col">Өзгеріссіз</th>
            <th scope="col">Өзгеріспен</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(1).map((r) => (
            <tr key={r.label}>
              <th scope="row">{r.label}</th>
              <td data-low={r.before < 0}>{formatMoney(r.before)}</td>
              <td data-low={r.after < 0}>{formatMoney(r.after)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}

const axisLabel = (v: number) =>
  Math.abs(v) >= 1_000_000
    ? (v / 1_000_000).toLocaleString("ru-RU", { maximumFractionDigits: 2 }) + " млн"
    : (v / 1000).toLocaleString("ru-RU", { maximumFractionDigits: 1 }) + " мың";
