import { useEffect, useState } from "react";

import { api } from "../../lib/api";
import { formatDate } from "../../lib/format";
import type { ReportRecord } from "../../types/api";
import { WhatIf } from "../finance/WhatIf";
import { WindowHeader } from "../shared";
import { Council } from "./Council";
import { Customers } from "./Customers";
import { Detective } from "./Detective";
import { Experiments } from "./Experiments";
import "./lab.css";

const TOOLS = [
  ["detective", "Детектив", "Неге өзгерді?"],
  ["twin", "Цифрлық егіз", "Енді не болады?"],
  ["experiment", "Экспериментатор", "Шынымен жұмыс істей ме?"],
  ["customers", "Сатып алушылар", "Адамдарға ұнай ма?"],
  ["council", "Кеңес", "Шешім дұрыс па?"],
] as const;
type Tool = (typeof TOOLS)[number][0];

/** «Зертхана»: шағын бизнестің ғылыми бөлімі. */
export function LabWindow({ tool, onTool }: { tool: string | null; onTool: (tool: Tool) => void }) {
  const current: Tool = TOOLS.find(([key]) => key === tool)?.[0] ?? "detective";
  const [visited, setVisited] = useState<Tool[]>([current]);
  const [reports, setReports] = useState<ReportRecord[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [chosen, setChosen] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  useEffect(() => {
    api
      .reports()
      .then(setReports)
      .catch(() => {
        setReports([]);
        setFailed(true);
      });
  }, []);
  useEffect(() => setVisited((v) => (v.includes(current) ? v : [...v, current])), [current]);

  const usable = reports?.filter((r) => r.baseline && r.daily_income) ?? [];
  const report = usable.find((r) => r.file.report_id === chosen) ?? usable[0] ?? null;
  const id = report?.file.report_id ?? null;
  const needsReport = (
    <div className="lab-empty">
      <h2>{failed ? "Есептер жүктелмеді" : "Алдымен бизнесіңіздің дерегі керек"}</h2>
      <p>
        {failed
          ? "Сервердің іске қосылғанын тексеріп, бетті жаңартыңыз."
          : "«Қаржы» бөлімінде банк үзіндісін талдаңыз. Өз файлыңыз болмаса, кофехананың 12 айлық демосы бар."}
      </p>
      <a className="btn-primary" href="#/finance">
        Қаржыны ашу
      </a>
    </div>
  );
  const panel = (key: Tool) => {
    if (!reports) return <p className="lab-lead">Жүктелуде…</p>;
    if (key === "customers") return <Customers />;
    if (key === "council")
      return (
        <Council
          reportId={id}
          onTest={(q) => {
            setQuestion(q);
            onTool("experiment");
          }}
        />
      );
    if (key === "experiment") return <Experiments report={report} question={question} />;
    if (!id) return needsReport;
    return key === "detective" ? (
      <Detective key={id} id={id} onNext={() => onTool("twin")} />
    ) : (
      <WhatIf report={report} outdated={false} />
    );
  };

  return (
    <div className="lab px-4 pb-28 pt-5 sm:px-8">
      <WindowHeader title="Зертхана">
        Бизнесіңіздің ғылыми бөлімі: себебін табады, болашақты есептейді, шешімді тексереді.
      </WindowHeader>
      <div className="lab-tools" role="tablist" aria-label="Зертхана құралдары">
        {TOOLS.map(([key, name, hint]) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={"lab-tab-" + key}
            aria-controls={"lab-" + key}
            aria-selected={key === current}
            tabIndex={key === current ? 0 : -1}
            onClick={() => onTool(key)}
            onKeyDown={(e) => {
              const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
              if (!step) return;
              const next = TOOLS[(TOOLS.findIndex(([k]) => k === key) + step + TOOLS.length) % TOOLS.length]![0];
              onTool(next);
              document.getElementById("lab-tab-" + next)?.focus();
            }}
          >
            <b>{name}</b>
            <span>{hint}</span>
          </button>
        ))}
      </div>
      {usable.length > 1 && (
        <label className="lab-inline lab-source">
          Дерек көзі
          <select value={id ?? ""} onChange={(e) => setChosen(e.target.value)}>
            {usable.map((r) => (
              <option key={r.file.report_id} value={r.file.report_id}>
                {formatDate(r.period_start)} – {formatDate(r.period_end)}
              </option>
            ))}
          </select>
        </label>
      )}
      {/* Ашылған құралдар жасырылады, бірақ өшірілмейді: ұзақ сұраныс жалғаса береді. */}
      {TOOLS.filter(([key]) => key === current || visited.includes(key)).map(([key]) => (
        <section
          key={key}
          id={"lab-" + key}
          role="tabpanel"
          aria-labelledby={"lab-tab-" + key}
          hidden={key !== current}
          className={key === "twin" && id ? "lab-bare" : "lab-panel"}
        >
          {panel(key)}
        </section>
      ))}
    </div>
  );
}
