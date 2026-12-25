import { useEffect, useRef, useState, type FormEvent } from "react";

import { api } from "../../lib/api";
import samples from "../../lib/samples.json";
import { modelError } from "../../lib/lab";
import type { CouncilRole, CouncilVerdict, Opinion } from "../../types/api";

const ROLES: [CouncilRole, string][] = [
  ["finance", "Қаржы директоры"],
  ["marketing", "Маркетинг директоры"],
  ["legal", "Заң кеңесшісі"],
];
const STANCE = { for: "Қолдайды", against: "Қарсы", depends: "Шартпен" } as const;
const DECISION = { do: "Істеуге болады", test: "Алдымен аз көлемде тексеріңіз", wait: "Әзірге күте тұрыңыз" } as const;

/** Директорлар кеңесі: үш рөл кезекпен сөйлейді, төраға қорытады. */
export function Council({ reportId, onTest }: { reportId: string | null; onTest: (question: string) => void }) {
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState("");
  const [opinions, setOpinions] = useState<Opinion[]>([]);
  const [verdict, setVerdict] = useState<CouncilVerdict | null>(null);
  const [running, setRunning] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const turn = useRef(0);
  useEffect(
    () => () => {
      turn.current += 1;
    },
    [],
  );
  const run = async (event: FormEvent) => {
    event.preventDefault();
    const mine = ++turn.current;
    const text = question.trim();
    setAsked(text);
    setRunning(true);
    setNote(null);
    setVerdict(null);
    setOpinions([]);
    try {
      const said: Opinion[] = [];
      for (const [role] of ROLES) {
        said.push(await api.opinion(text, role, reportId, said));
        if (mine !== turn.current) return;
        setOpinions([...said]);
      }
      const final = await api.councilVerdict(text, said);
      if (mine === turn.current) setVerdict(final);
    } catch (error) {
      if (mine === turn.current) setNote(modelError(error));
    } finally {
      if (mine === turn.current) setRunning(false);
    }
  };
  return (
    <>
      <h2>Директорлар кеңесі</h2>
      <p className="lab-lead">
        Үш ЖИ-кеңесші шешіміңізді әр қырынан талқылайды.{" "}
        {reportId ? "Қаржы болжамыңызды біледі." : "Қаржы есебі жоқ, сондықтан сандарсыз талқылайды."}
      </p>
      <form className="whatif-ask" onSubmit={run}>
        <input
          aria-label="Қандай шешімді талқылаймыз?"
          value={question}
          maxLength={600}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Мысалы: екінші кофехана ашайық па?"
        />
        <button type="submit" className="btn-primary" disabled={running || question.trim().length < 3}>
          {running ? "Талқылануда…" : "Талқылау"}
        </button>
      </form>
      <div className="whatif-examples">
        {samples.council.map((text) => (
          <button type="button" key={text} disabled={running} onClick={() => setQuestion(text)}>
            {text}
          </button>
        ))}
      </div>
      {note && <p className="lab-note">{note}</p>}
      {(running || opinions.length > 0) && (
        <ol className="council" aria-live="polite">
          {ROLES.map(([role, name], i) => {
            const o = opinions[i];
            return (
              <li key={role} data-stance={o?.stance}>
                <h3>{name}</h3>
                {o ? (
                  <>
                    <strong>{STANCE[o.stance]}</strong>
                    {o.reply && <q>{o.reply}</q>}
                    <p>{o.argument}</p>
                  </>
                ) : (
                  <p>{running && i === opinions.length ? "Ойлануда…" : "Кезегін күтуде"}</p>
                )}
              </li>
            );
          })}
        </ol>
      )}
      {verdict && (
        <div className="council-verdict">
          <h3>{DECISION[verdict.decision]}</h3>
          <p>{verdict.reason}</p>
          <dl>
            <dt>Басты тәуекел</dt>
            <dd>{verdict.main_risk}</dd>
            <dt>Алғашқы қадам</dt>
            <dd>{verdict.first_step}</dd>
          </dl>
          <button type="button" className="pill" onClick={() => onTest(asked)}>
            Экспериментпен тексеру
          </button>
          <p className="lab-foot">Бұл – ЖИ пікірі. Заң мен қаржыға қатысты соңғы шешімді маманмен растаңыз.</p>
        </div>
      )}
    </>
  );
}
