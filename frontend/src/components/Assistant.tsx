import { useRef, useState } from "react";
import type { TaskRunner } from "../hooks/useTaskRunner";
import type { TaskAttachment } from "../types/api";
import { STAGE_LABEL } from "../lib/stages";
import samples from "../lib/samples.json";
import { makeRequest, readCsv, type Mode } from "../lib/assistant";
import { PostResultView } from "./PostResultView";
import { LegalResultView } from "./LegalResultView";
import { FinanceResultView } from "./FinanceResultView";

const modes = { Auto: "Автоматты", SMM: "Пост жасау", Finance: "Қаржы", Legal: "Келісімшарт", HR: "Жоспар құру" };
const hints = {
  Auto: "Тапсырмаңызды жазыңыз. Мысалы, жаңа кофехананың ашылуына пост дайында…",
  SMM: "Посттың тақырыбын, аудиториясын және бренд атауын жазыңыз…",
  Finance: "CSV файлын тіркеңіз. Қандай көрсеткіштерді талдау керек?",
  Legal: "Тараптарды, қызметті, соманы және мерзімін көрсетіңіз…",
  HR: "Мақсатыңызды жазыңыз. Оны қадамдарға бөліп, тақтаға қосамын…",
};
export function Assistant({ runner }: { runner: TaskRunner }) {
  const [mode, setMode] = useState<Mode>("Auto");
  const [text, setText] = useState("");
  const [csv, setCsv] = useState<TaskAttachment | null>(null);
  const [fileError, setFileError] = useState("");
  const [reading, setReading] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const locked = runner.submitting || runner.running || reading;
  const request = makeRequest(text, mode, csv);
  const upload = async (input: HTMLInputElement) => {
    const selected = input.files?.[0];
    input.value = "";
    if (!selected) return;
    setFileError("");
    setReading(true);
    setCsv(null);
    try {
      setCsv(await readCsv(selected));
      setMode("Finance");
    } catch (err) {
      setFileError(err instanceof Error ? err.message : "Файлды оқу мүмкін болмады.");
    } finally {
      setReading(false);
    }
  };
  const submit = async () => {
    if (locked || !request || fileError) return;
    if (await runner.submit(request)) {
      setText("");
      setMode("Auto");
      setCsv(null);
    }
  };
  return (
    <>
      <form
        className="ask"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <textarea
          aria-label="ЖИ көмекшісіне сұраныс"
          rows={2}
          maxLength={50000}
          value={text}
          disabled={runner.submitting}
          onChange={(e) => setText(e.target.value)}
          placeholder={hints[mode]}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.nativeEvent.isComposing && (e.ctrlKey || e.metaKey)) {
              e.preventDefault();
              void submit();
            }
          }}
        />
        {csv && (
          <div className="csv-tag">
            <span>{csv.filename}</span>
            <button
              type="button"
              disabled={locked}
              aria-label="Файлды алып тастау"
              onClick={() => {
                setCsv(null);
                setMode("Auto");
              }}
            >
              ×
            </button>
          </div>
        )}
        {fileError && (
          <p className="text-sm text-fail" role="alert">
            {fileError}{" "}
            <button type="button" className="underline" onClick={() => setFileError("")}>
              Жабу
            </button>
          </p>
        )}
        <div className="ask-tools">
          <input
            type="file"
            className="hidden"
            ref={file}
            accept=".csv,text/csv"
            onChange={(e) => void upload(e.currentTarget)}
          />
          <button
            className="attach"
            type="button"
            title="CSV файлын тіркеу · 5 МБ дейін"
            aria-label="CSV файлын тіркеу"
            disabled={locked}
            onClick={() => file.current?.click()}
          >
            <svg
              width="19"
              height="19"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              aria-hidden
            >
              <path d="M20 11 11 20a5.7 5.7 0 0 1-8-8l9-9a4 4 0 0 1 6 6l-9 9a2.1 2.1 0 0 1-3-3l8-8" />
            </svg>
            <span>CSV</span>
          </button>
          <div className="mode">
            <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
              <path d="M10 3Q11 12 20 13Q11 14 10 23Q9 14 0 13Q9 12 10 3M19 0Q19 5 24 5Q19 6 19 11Q18 6 14 5Q18 5 19 0" />
            </svg>
            <select
              aria-label="Құралды таңдау"
              value={mode}
              onChange={(e) => {
                setMode(e.target.value as Mode);
                setFileError("");
              }}
              disabled={!!csv || locked}
            >
              {Object.entries(modes).map(([key, title]) => (
                <option key={key} value={key}>
                  {title}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            className="ask-submit"
            disabled={!request || locked || !!fileError}
            title="Орындау · Ctrl+Enter"
            aria-label="Сұранысты орындау"
          >
            <span>Орындау</span>
            <svg
              width="19"
              height="19"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden
            >
              <path d="M12 20V4m-7 7 7-7 7 7" />
            </svg>
          </button>
        </div>
      </form>
      {mode === "Auto" && !csv && (
        <div className="ask-samples" aria-label="Мысал тапсырмалар">
          {samples.assistant.map((s) => (
            <button type="button" key={s.label} disabled={locked} onClick={() => setText(s.text)}>
              {s.label}
            </button>
          ))}
        </div>
      )}
      {mode === "Finance" && (
        <p className="mt-2 text-sm text-ink-soft">
          {csv
            ? "Бастапқы қалдық 0 ₸. Басқа қалдықты көрсету үшін «Қаржы» бөлімін ашыңыз."
            : "Талдау үшін CSV файлын тіркеңіз."}
        </p>
      )}
      {runner.submitError && (
        <p className="mt-3 text-fail" role="alert">
          {runner.submitError}
        </p>
      )}
    </>
  );
}

export function Response({ runner }: { runner: TaskRunner }) {
  const { result, latest, running, error, taskId, submitting } = runner;
  const [hidden, hide] = useState<string | null>(null);
  if (submitting || running)
    return (
      <div role="status" className="assistant-response">
        <span className="text-brand">{latest ? STAGE_LABEL[latest.status] : "Сұраныс қабылдануда"}…</span>
      </div>
    );
  if (!taskId || hidden === taskId || runner.submitError || (!latest && !error)) return null;
  const failure = error || (latest?.status === "failed" ? latest.error?.message || "Тапсырма орындалмады." : null);
  if (!failure && !result) return null;
  return (
    <section className="assistant-response">
      <div className="block-title">
        <h2>{failure ? "Қате" : "Нәтиже"}</h2>
        <button className="text-sm text-ink-soft" onClick={() => hide(taskId)}>
          Жабу ×
        </button>
      </div>
      {failure ? (
        <p role="alert" className="text-fail">
          {failure}
        </p>
      ) : (
        <>
          {result?.smm && <PostResultView post={result.smm.post} content={result.smm.content} />}
          {result?.legal && <LegalResultView key={taskId} result={result.legal} />}
          {result?.finance && (
            <>
              {result.finance.report_file && (
                <a
                  className="btn-primary mb-4"
                  href={result.finance.report_file.download_url}
                  download={result.finance.report_file.filename}
                >
                  PDF жүктеу
                </a>
              )}
              <FinanceResultView result={result.finance} />
            </>
          )}
          {result?.hr && (
            <div>
              <b>{result.hr.plan.epic}</b>
              <ol className="list-decimal pl-6 my-3 space-y-1">
                {result.hr.plan.issues.map((i, n) => (
                  <li key={n}>{i.summary}</li>
                ))}
              </ol>
              <a className="btn-primary" href="#/board">
                Тақтада ашу
              </a>
            </div>
          )}
        </>
      )}
    </section>
  );
}
