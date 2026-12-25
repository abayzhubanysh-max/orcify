import { useEffect, useState } from "react";
import { dateTime } from "../lib/format";
import { api } from "../lib/api";
import { resultLink } from "../hooks/useHashRoute";
import type { JiraBoard, JiraIssue } from "../types/api";
import { Arrow } from "./layout/Brand";
import type { TaskRunner } from "../hooks/useTaskRunner";
import { Assistant, Response } from "./Assistant";
import { Orbit } from "./layout/Orbit";
import { pages } from "./layout/Sidebar";
import { CreateIssueDialog } from "./board/BoardView";

const tools = [
  ["posts", "Пост жасау", "Мәтін мен сурет"],
  ["finance", "Қаржыны талдау", "CSV файлынан PDF есеп"],
  ["legal", "Келісімшарт", "Word құжаты"],
  ["board", "Жоспар құру", "Мақсатты қадамдарға бөлу"],
] as const;
const names = { todo: "Орындалуға", in_progress: "Жұмыста", review: "Тексеру", done: "Дайын" };
function Recent({ issue }: { issue: JiraIssue }) {
  const file = issue.attachments[0];
  const result = file && resultLink(file.url);
  const page = result?.view === "posts" ? "posts" : result?.view === "finance" ? "finance" : "board";
  const link = page === "board" ? "#/board?issue=" + issue.key : "#/" + page + "?" + new URLSearchParams(result?.params);
  const { Icon } = pages[file?.kind === "document" ? "legal" : page];
  return (
    <a href={link} className="recent-row">
      {page === "posts" && file ? (
        <img src={file.url} alt="" loading="lazy" />
      ) : (
        <div className="file-icon">
          <Icon />
        </div>
      )}
      <span className="recent-summary">
        <b>{issue.summary}</b>
        <small>
          {issue.key} &nbsp; · &nbsp; {dateTime(issue.updated_at)}
        </small>
      </span>
      <span className={"task-state " + issue.status}>{names[issue.status]}</span>
      <Arrow diagonal />
    </a>
  );
}

export function Home({ runner }: { runner: TaskRunner }) {
  const [board, setBoard] = useState<JiraBoard | null>(null);
  const [error, setError] = useState(false);
  const [create, setCreate] = useState(false);
  const [revision, refresh] = useState(0);
  useEffect(() => {
    let active = true;
    const load = () =>
      api
        .board()
        .then((b) => {
          if (active) {
            setBoard(b);
            setError(false);
          }
        })
        .catch(() => {
          if (active) setError(true);
        });
    void load();
    const id = window.setInterval(load, 12000);
    return () => {
      active = false;
      window.clearInterval(id);
    };
  }, [revision, runner.running]);
  const items = [...(board?.issues ?? [])].sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at));
  const total = items.length;
  const done = items.filter((i) => i.status === "done").length;
  const pct = total ? Math.round((done / total) * 100) : 0;
  return (
    <div className="home-wrap">
      <section className="assistant-start">
        <Orbit busy={runner.running} />
        <h1>Бүгін не істейміз?</h1>
        <Assistant runner={runner} />
      </section>
      <section className="actions">
        <h2 className="sr-only">Құралдар</h2>
        <div className="action-grid">
          {tools.map(([view, title, note]) => {
            const { Icon } = pages[view];
            return (
              <a key={view} href={view === "board" ? "#/board?planner=1" : "#/" + view} data-tool={view}>
                <span className="tool-icon">
                  <Icon className="h-5 w-5" />
                </span>
                <b>{title}</b>
                <small className="sr-only">{note}</small>
              </a>
            );
          })}
        </div>
      </section>
      <Response runner={runner} />
      {error ? (
        <p role="alert">
          Тақта деректерін жүктеу мүмкін болмады.{" "}
          <button className="btn-subtle" onClick={() => refresh((v) => v + 1)}>
            Қайталау
          </button>
        </p>
      ) : !board ? (
        <p role="status" className="text-ink-soft">
          Жүктелуде…
        </p>
      ) : (
        <div className="home-detail">
          <section className="latest">
            <div className="block-title">
              <h2>Соңғы жұмыстар</h2>
              <a href="#/board">
                Барлығы <Arrow />
              </a>
            </div>
            {items.slice(0, 5).map((issue) => (
              <Recent key={issue.key} issue={issue} />
            ))}
            {!total && (
              <p className="my-5 text-sm text-ink-soft">Пост, есеп немесе тапсырма жасағанда, ол осында көрінеді.</p>
            )}
          </section>
          <section className="progress-box">
            <div className="block-title">
              <h2>Тапсырмалар</h2>
              <button
                type="button"
                className="add-task"
                onClick={() => setCreate(true)}
                aria-label="Жаңа тапсырма"
                title="Жаңа тапсырма"
              >
                +
              </button>
            </div>
            <div className="progress-body">
              <div className="dial" style={{ background: "conic-gradient(var(--accent) " + pct + "%,var(--track) 0)" }}>
                <b>{total ? pct + "%" : "—"}</b>
              </div>
              <div>
                {[
                  ["Барлығы", total],
                  ["Дайын", done],
                  ["Қалғаны", total - done],
                ].map(([label, count]) => (
                  <div className="metric" key={label}>
                    <span>{label}</span>
                    <b>{count}</b>
                  </div>
                ))}
              </div>
            </div>
          </section>
        </div>
      )}
      {create && (
        <CreateIssueDialog
          onClose={() => setCreate(false)}
          onCreate={async (body) => {
            await api.createIssue(body);
            setCreate(false);
            refresh((n) => n + 1);
          }}
        />
      )}
    </div>
  );
}
