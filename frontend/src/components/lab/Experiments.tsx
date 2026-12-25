import { useEffect, useState, type FormEvent } from "react";

import { api } from "../../lib/api";
import { formatDate, formatMoney } from "../../lib/format";
import { isoDay, modelError, parseValue } from "../../lib/lab";
import samples from "../../lib/samples.json";
import type { Experiment, ExperimentDraft, ExperimentPlan, ReportRecord } from "../../types/api";

const WEEK = ["жс", "дс", "сс", "ср", "бс", "жм", "сб"];
const EMPTY: ExperimentDraft = { title: "", variant_a: "", variant_b: "", metric: "Күндік түсім, ₸", caution: "" };

/** Экспериментатор: A/B күндерінің жоспары, өлшемдер және статистикалық қорытынды. */
export function Experiments({ report, question }: { report: ReportRecord | null; question: string }) {
  const [items, setItems] = useState<Experiment[] | null>(null);
  const [text, setText] = useState(question);
  const [draft, setDraft] = useState<ExperimentDraft | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => {
    api
      .experiments()
      .then(setItems)
      .catch(() => {
        setItems([]);
        setNote("Сақталған эксперименттер жүктелмеді. Сервердің іске қосылғанын тексеріңіз.");
      });
  }, []);
  useEffect(() => {
    if (question) setText(question);
  }, [question]);

  const ask = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setNote(null);
    try {
      setDraft(await api.draftExperiment(text.trim()));
    } catch (error) {
      setNote(modelError(error) + " Жоспарды төменде қолмен толтыруға болады.");
      setDraft((d) => d ?? { ...EMPTY, title: text.trim().slice(0, 80) });
    } finally {
      setBusy(false);
    }
  };
  const replace = (next: Experiment) => setItems((list) => list?.map((e) => (e.id === next.id ? next : e)) ?? [next]);

  return (
    <>
      <h2>Болжама, тексеріп көріңіз</h2>
      <p className="lab-lead">
        Бір өзгерісті кейбір күндері қосып, кейбір күндері қоспай көресіз. Соңында айырма шынайы ма, әлде кездейсоқ па,
        код есептейді.
      </p>
      <form className="whatif-ask" onSubmit={ask}>
        <input
          aria-label="Нені тексергіңіз келеді?"
          value={text}
          maxLength={600}
          onChange={(e) => setText(e.target.value)}
          placeholder="Мысалы: латте бағасын 10% көтерсем, пайда өсе ме?"
        />
        <button type="submit" className="btn-primary" disabled={busy || text.trim().length < 3}>
          {busy ? "Құрылуда…" : "Жоспар құру"}
        </button>
      </form>
      <div className="whatif-examples">
        {samples.experiment.map((text) => (
          <button type="button" key={text} disabled={busy} onClick={() => setText(text)}>
            {text}
          </button>
        ))}
      </div>
      {!draft && (
        <button type="button" className="whatif-add" onClick={() => setDraft(EMPTY)}>
          Қолмен толтыру
        </button>
      )}
      {note && <p className="lab-note">{note}</p>}
      {draft && (
        <PlanForm
          key={draft.title + draft.variant_b}
          draft={draft}
          report={report}
          onCancel={() => setDraft(null)}
          onCreated={(e) => {
            setItems((list) => [e, ...(list ?? [])]);
            setDraft(null);
            setText("");
          }}
        />
      )}
      {items?.map((e) => (
        <ExperimentCard
          key={e.id}
          item={e}
          onChange={replace}
          onDeleted={() => setItems((list) => list?.filter((x) => x.id !== e.id) ?? [])}
        />
      ))}
    </>
  );
}

function PlanForm({
  draft,
  report,
  onCancel,
  onCreated,
}: {
  draft: ExperimentDraft;
  report: ReportRecord | null;
  onCancel: () => void;
  onCreated: (e: Experiment) => void;
}) {
  const [form, setForm] = useState(draft);
  const [mean, setMean] = useState(report?.daily_income ? String(Math.round(report.daily_income.mean)) : "");
  const [spread, setSpread] = useState(report?.daily_income ? String(Math.round(report.daily_income.sd)) : "");
  const [effect, setEffect] = useState(30);
  const [start, setStart] = useState(() => isoDay(new Date(Date.now() + 86_400_000)));
  const [plan, setPlan] = useState<ExperimentPlan | null>(null);
  const [error, setError] = useState<string | null>(null);
  const daily_mean = parseValue(mean);
  const daily_sd = parseValue(spread);
  useEffect(() => {
    setPlan(null);
    if (!daily_mean || !daily_sd || daily_mean < 0 || daily_sd < 0) return;
    let active = true;
    const timer = window.setTimeout(
      () =>
        void api
          .planExperiment({ daily_mean, daily_sd, effect_pct: effect })
          .then((p) => active && setPlan(p))
          .catch(() => active && setError("Ұзақтығы есептелмеді. Сандарды тексеріңіз.")),
      250,
    );
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [daily_mean, daily_sd, effect]);
  const ready = plan?.feasible && start && form.title.trim() && form.variant_a.trim() && form.variant_b.trim() && form.metric.trim();
  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (!ready || !daily_mean || !daily_sd) return;
    try {
      onCreated(await api.createExperiment({ ...form, daily_mean, daily_sd, effect_pct: effect, start }));
    } catch {
      setError("Эксперимент сақталмады. Қайталап көріңіз.");
    }
  };
  const field = (key: keyof ExperimentDraft, label: string, max: number) => (
    <label>
      {label}
      <input value={form[key]} maxLength={max} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </label>
  );
  return (
    <form className="lab-form" onSubmit={save}>
      {field("title", "Атауы", 80)}
      {field("metric", "Күн сайын нені өлшейміз", 80)}
      {field("variant_a", "A күндері: бұрынғыша", 120)}
      {field("variant_b", "B күндері: өзгеріспен", 120)}
      <label>
        Көрсеткіштің күндік орташасы
        <input value={mean} inputMode="decimal" onChange={(e) => setMean(e.target.value)} />
      </label>
      <label>
        Күндік ауытқуы
        <input value={spread} inputMode="decimal" onChange={(e) => setSpread(e.target.value)} />
      </label>
      <label>
        Қандай айырма маңызды
        <select value={effect} onChange={(e) => setEffect(Number(e.target.value))}>
          {[5, 10, 15, 20, 30, 50].map((v) => (
            <option key={v} value={v}>
              {v}% және одан көп
            </option>
          ))}
        </select>
      </label>
      <label>
        Басталатын күні
        <input type="date" value={start} required onChange={(e) => setStart(e.target.value)} />
      </label>
      {report?.daily_income && (
        <p className="lab-foot">Орташасы мен ауытқуы үзіндідегі күндік түсімнен алынды. Басқа көрсеткіш өлшесеңіз, өзгертіңіз.</p>
      )}
      {form.caution && <p className="lab-note">Ескеріңіз: {form.caution}</p>}
      <p className="lab-size" aria-live="polite">
        {error ??
          (!plan
            ? "Ұзақтығын есептеу үшін орташа мен ауытқуды жазыңыз."
            : plan.feasible
              ? "Эксперимент " + plan.days + " күн жүреді."
              : "Мұндай аз айырманы байқауға " + plan.days + " күн керек. Үлкенірек айырманы таңдаңыз.")}
      </p>
      <div className="lab-row">
        <button type="submit" className="btn-primary" disabled={!ready}>
          Экспериментті бастау
        </button>
        <button type="button" className="btn-subtle" onClick={onCancel}>
          Бас тарту
        </button>
      </div>
    </form>
  );
}

function ExperimentCard({
  item,
  onChange,
  onDeleted,
}: {
  item: Experiment;
  onChange: (e: Experiment) => void;
  onDeleted: () => void;
}) {
  const [values, setValues] = useState(() => item.schedule.map((d) => (d.value === null ? "" : String(d.value))));
  const [state, setState] = useState<string | null>(null);
  const [removing, setRemoving] = useState(false);
  const wrong = values.some((v) => v.trim() !== "" && parseValue(v) === null);
  const filled = values.filter((v) => parseValue(v) !== null).length;
  const save = async (finish: boolean) => {
    setState("Сақталуда…");
    try {
      onChange(await api.saveExperiment(item.id, values.map(parseValue), finish));
      setState(finish ? null : "Сақталды");
    } catch {
      setState("Сақталмады. Қайталап көріңіз.");
    }
  };
  const first = new Date(item.schedule[0]!.day + "T00:00:00").getDay();
  return (
    <article className="experiment">
      <header>
        <div>
          <h3>{item.title}</h3>
          <p>
            {formatDate(item.schedule[0]!.day)} бастап {item.schedule.length} күн. Өлшейтініміз: {item.metric}.
          </p>
        </div>
        {removing ? (
          <div className="lab-row">
            <button
              type="button"
              className="btn-subtle"
              onClick={() =>
                void api
                  .deleteExperiment(item.id)
                  .then(onDeleted)
                  .catch(() => setState("Жойылмады. Қайталап көріңіз."))
              }
            >
              Иә, жою
            </button>
            <button type="button" className="btn-subtle" onClick={() => setRemoving(false)}>
              Қалдыру
            </button>
          </div>
        ) : (
          <button type="button" className="btn-subtle" onClick={() => setRemoving(true)}>
            Жою
          </button>
        )}
      </header>
      <dl>
        <div data-variant="A">
          <dt>A</dt>
          <dd>{item.variant_a}</dd>
        </div>
        <div data-variant="B">
          <dt>B</dt>
          <dd>{item.variant_b}</dd>
        </div>
      </dl>
      {item.outcome && <Outcome item={item} />}
      <details open={!item.finished}>
        <summary>
          Күнтізбе, толтырылғаны: {filled} / {values.length}
        </summary>
        <div className="calendar">
          {WEEK.map((_, i) => (
            <b key={i}>{WEEK[(first + i) % 7]}</b>
          ))}
          {item.schedule.map((d, i) => (
            <label key={d.day} data-variant={d.variant}>
              <span>
                {Number(d.day.slice(8))} <strong>{d.variant}</strong>
              </span>
              <input
                aria-label={formatDate(d.day) + ", " + d.variant}
                inputMode="decimal"
                value={values[i]}
                aria-invalid={values[i]!.trim() !== "" && parseValue(values[i]!) === null}
                onChange={(e) => {
                  setState(null);
                  setValues(values.map((v, j) => (j === i ? e.target.value : v)));
                }}
              />
            </label>
          ))}
        </div>
        <div className="lab-row">
          <button type="button" className="btn-subtle" disabled={wrong} onClick={() => void save(false)}>
            Сақтау
          </button>
          <button type="button" className="btn-primary" disabled={wrong || filled === 0} onClick={() => void save(true)}>
            Аяқтап, нәтижені көру
          </button>
          <span aria-live="polite">{wrong ? "Тек сан жазыңыз." : state}</span>
        </div>
        <p className="lab-foot">
          Нәтижені жоспар толған соң ғана ашыңыз. Ерте қарап, жақсы күні тоқтатсаңыз, кездейсоқтық жеңіс болып көрінеді.
        </p>
      </details>
    </article>
  );
}

const pValue = (p: number | null) =>
  p === null ? "" : p < 0.001 ? "p < 0,001" : "p = " + p.toLocaleString("ru-RU", { maximumFractionDigits: 3 });
const number = (v: number) => Math.round(v * 100) / 100;

function Outcome({ item }: { item: Experiment }) {
  const o = item.outcome!;
  const money = item.metric.includes("₸");
  const show = (v: number | null) =>
    v === null ? "" : money ? formatMoney(v) : number(v).toLocaleString("ru-RU");
  const title = {
    better: "B нұсқасы көрсеткішті өсірді",
    worse: "B нұсқасы көрсеткішті төмендетті",
    unclear: "Айырма дәлелденбеді",
    too_little: "Қорытындыға дерек аз",
  }[o.verdict];
  const complete = item.schedule.every((d) => d.value !== null);
  return (
    <div className="outcome" data-verdict={o.verdict}>
      <h4>{title}</h4>
      {o.verdict === "too_little" ? (
        <p>Кемінде 7 жұп күн керек, қазір {o.pairs}. Күнтізбені толтырып, қайта аяқтаңыз.</p>
      ) : (
        <>
          <p>
            A күндері орташа {show(o.mean_a)}, B күндері {show(o.mean_b)}. Айырма: {show(o.difference)}. Шынайы айырма,
            шамамен, {show(o.low)} мен {show(o.high)} аралығында (95% сенім аралығы, {pValue(o.p_value)}).
          </p>
          {o.verdict === "unclear" && <p>Бұл «әсері жоқ» дегенді білдірмейді: осы деректермен оны кездейсоқтықтан ажырату мүмкін емес.</p>}
          {!complete && <p>Жоспар толық орындалмаған, сондықтан нәтижеге сақтықпен қараңыз.</p>}
        </>
      )}
    </div>
  );
}
