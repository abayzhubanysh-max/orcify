import { useEffect, useRef, useState } from "react";

import { ApiError, api } from "../../lib/api";
import { formatMoney } from "../../lib/format";
import { modelError } from "../../lib/lab";
import type { DetectiveReport, DetectiveStory, Suspect } from "../../types/api";
import { monthLabel } from "../finance/FinanceExtras";

const STATUS = { confirmed: "Расталды", partial: "Ішінара", rejected: "Расталмады" } as const;

/** Детектив: болжамдарды код тексереді, ЖИ қорытындысын айтады. */
export function Detective({ id, onNext }: { id: string; onNext: () => void }) {
  const [report, setReport] = useState<DetectiveReport | null>(null);
  const [checked, setChecked] = useState(0);
  const [story, setStory] = useState<DetectiveStory | null>(null);
  const [storyError, setStoryError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const turn = useRef(0);
  useEffect(
    () => () => {
      turn.current += 1;
    },
    [],
  );

  const start = async (month: string | null) => {
    const mine = ++turn.current;
    setError(null);
    setStory(null);
    setStoryError(null);
    setChecked(0);
    try {
      const found = await api.investigate(id, month);
      if (mine !== turn.current) return;
      setReport(found);
      if (!found.meaningful) return;
      const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      api
        .detectiveStory(id, found.month)
        .then((s) => mine === turn.current && setStory(s))
        .catch((reason: unknown) => mine === turn.current && setStoryError(modelError(reason)));
      for (let i = 1; i <= found.suspects.length; i++) {
        if (!calm) await new Promise((r) => window.setTimeout(r, 260));
        if (mine !== turn.current) return;
        setChecked(i);
      }
    } catch (reason) {
      if (mine !== turn.current) return;
      setReport(null);
      setError(
        reason instanceof ApiError && reason.status === 409
          ? "Салыстыру үшін кемінде екі толық айдың дерегі керек."
          : modelError(reason),
      );
    }
  };

  const suspects = report?.suspects ?? [];
  const done = report !== null && checked >= suspects.length;
  // Клиенттер түсімді басқа қырынан көрсетеді, сондықтан бөлек тізімде.
  const groups: [string, Suspect[]][] = [
    ["Нәтиже неден құралды", suspects.filter((s) => s.kind !== "customer")],
    ["Түсімді клиент бойынша қарасақ", suspects.filter((s) => s.kind === "customer")],
  ];
  return (
    <>
      <h2>Таза нәтиже неге өзгерді?</h2>
      <p className="lab-lead">Детектив бір айды алдыңғы айлармен салыстырып, әр болжамды деректермен тексереді.</p>
      <div className="lab-row">
        <button type="button" className="btn-primary" onClick={() => void start(report?.month ?? null)}>
          {report ? "Қайта тергеу" : "Тергеуді бастау"}
        </button>
        {report && (
          <label className="lab-inline">
            Ай
            <select value={report.month} onChange={(e) => void start(e.target.value)}>
              {report.months.map((m) => (
                <option key={m} value={m}>
                  {monthLabel(m)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {error && <p className="lab-note">{error}</p>}
      {report && (
        <div className="case" aria-live="polite">
          <h3>
            {report.meaningful
              ? "Таза нәтиже " + formatMoney(Math.abs(report.change)) + (report.change < 0 ? " төмендеді" : " өсті")
              : "Айтарлықтай өзгеріс жоқ"}
          </h3>
          <p>
            {monthLabel(report.month)}: {formatMoney(report.net_after)}. Алдыңғы {report.compared_months.length} айдың
            орташасы: {formatMoney(report.net_before)}.
            {report.usual === true && " Мұндай нәтиже бұрын да болған, әдеттегі ауытқу болуы мүмкін."}
            {report.usual === false && " Бұрынғы айларда мұндай нәтиже болмаған."}
          </p>
          {groups.map(
            ([title, list]) =>
              list.length > 0 && (
                <div key={title}>
                  <h4>{title}</h4>
                  <ul>
                    {list.map((s) => {
                      const open = suspects.indexOf(s) < checked;
                      return (
                        <li key={s.kind + s.title} data-status={open ? s.status : "waiting"}>
                          <span className="case-title">{s.title}</span>
                          <span className="case-values">
                            {value(s, s.before)} → {value(s, s.after)}
                          </span>
                          <span className="case-effect">
                            {open && (s.effect > 0 ? "+" : "") + formatMoney(s.effect)}
                          </span>
                          <strong>{open ? STATUS[s.status] : "Тексерілуде"}</strong>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ),
          )}
          {done && report.meaningful && (
            <div className="case-story">
              {story ? (
                <>
                  <p>{story.story}</p>
                  <h4>Енді нені тексеру керек</h4>
                  <ol>
                    {story.checks.map((c) => (
                      <li key={c}>{c}</li>
                    ))}
                  </ol>
                </>
              ) : (
                <p>{storyError ? storyError + " Тексеру нәтижесі толық: оны код жасады." : "ЖИ қорытынды жазуда…"}</p>
              )}
              <button type="button" className="pill" onClick={onNext}>
                Шешімді егізде тексеру
              </button>
            </div>
          )}
          <p className="lab-foot">
            Детектив өзгерістің неден құралғанын көрсетеді. Түпкі себепті, мысалы клиент неге кеткенін, өзіңіз растайсыз.
          </p>
        </div>
      )}
    </>
  );
}

const value = (s: Suspect, n: number) => (s.kind === "payments" ? String(Math.round(n)) : formatMoney(n));
