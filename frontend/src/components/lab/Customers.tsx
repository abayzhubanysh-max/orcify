import { useEffect, useRef, useState, type FormEvent } from "react";

import { api } from "../../lib/api";
import samples from "../../lib/samples.json";
import { modelError, parseValue, wilson } from "../../lib/lab";
import type { CustomerReaction } from "../../types/api";

const BATCHES = 5;
const CHOICE = { yes: "Алар еді", maybe: "Ойланады", no: "Алмайды" } as const;
type Choice = keyof typeof CHOICE;
const percent = (v: number) => Math.round(v * 100) + "%";

/** 50 ойдан шығарылған сатып алушының пікірі және оны шынайы сауалнамамен салыстыру. */
export function Customers() {
  const [offer, setOffer] = useState("");
  const [people, setPeople] = useState<CustomerReaction[]>([]);
  const [running, setRunning] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [filter, setFilter] = useState<Choice | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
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
    setRunning(true);
    setNote(null);
    setPeople([]);
    setFilter(null);
    setPicked(null);
    try {
      for (let batch = 0; batch < BATCHES; batch++) {
        const next = await api.customers(offer.trim(), batch);
        if (mine !== turn.current) return;
        setPeople((list) => [...list, ...next]);
      }
    } catch (error) {
      if (mine === turn.current) setNote(modelError(error));
    } finally {
      if (mine === turn.current) setRunning(false);
    }
  };
  const count = (choice: Choice, list = people) => list.filter((p) => p.choice === choice).length;
  const segments = [...new Set(people.map((p) => p.persona.segment))];
  const shown = people.filter((p) => (picked !== null ? p.persona.id === picked : !filter || p.choice === filter));
  return (
    <>
      <h2>50 виртуалды сатып алушы</h2>
      <p className="lab-lead">
        Постты, бағаны немесе жаңа өнімді жарияламас бұрын көрсетіңіз. Бұлар шынайы адамдар емес, ЖИ ойнайтын кейіпкерлер.
      </p>
      <form className="lab-offer" onSubmit={run}>
        <textarea
          aria-label="Ұсынысыңыз"
          rows={3}
          maxLength={1200}
          value={offer}
          onChange={(e) => setOffer(e.target.value)}
          placeholder="Мысалы: Жаңа балқарағайлы раф, 1 500 ₸. Таңғы 10-ға дейін круассан тегін."
        />
        <button type="submit" className="btn-primary" disabled={running || offer.trim().length < 3}>
          {running ? "Сұралуда: " + people.length + " / 50" : "Пікірін сұрау"}
        </button>
      </form>
      <div className="whatif-examples">
        {samples.customers.map((text) => (
          <button type="button" key={text} disabled={running} onClick={() => setOffer(text)}>
            {text}
          </button>
        ))}
      </div>
      {note && <p className="lab-note">{note}</p>}
      {people.length > 0 && (
        <div className="crowd">
          <div>
            <div className="crowd-filter">
              {(Object.keys(CHOICE) as Choice[]).map((c) => (
                <button
                  key={c}
                  type="button"
                  data-choice={c}
                  aria-pressed={filter === c}
                  onClick={() => {
                    setPicked(null);
                    setFilter(filter === c ? null : c);
                  }}
                >
                  <b>{count(c)}</b> {CHOICE[c]}
                </button>
              ))}
            </div>
            <div className="crowd-people">
              {people.map((p) => (
                <button
                  key={p.persona.id}
                  type="button"
                  data-choice={p.choice}
                  data-faded={filter !== null && filter !== p.choice}
                  aria-pressed={picked === p.persona.id}
                  aria-label={p.persona.segment + ", " + p.persona.age + " жас: " + CHOICE[p.choice]}
                  onClick={() => setPicked(picked === p.persona.id ? null : p.persona.id)}
                >
                  {p.choice === "yes" ? "✓" : p.choice === "no" ? "×" : "?"}
                </button>
              ))}
            </div>
            <table>
              <thead>
                <tr>
                  <th scope="col">Топ</th>
                  {(Object.keys(CHOICE) as Choice[]).map((c) => (
                    <th key={c} scope="col">
                      {CHOICE[c]}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {segments.map((s) => {
                  const group = people.filter((p) => p.persona.segment === s);
                  return (
                    <tr key={s}>
                      <th scope="row">{s}</th>
                      {(Object.keys(CHOICE) as Choice[]).map((c) => (
                        <td key={c}>{count(c, group)}</td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <ul className="crowd-voices">
            {shown.map((p) => (
              <li key={p.persona.id} data-choice={p.choice}>
                <p>{p.reason}</p>
                <span>
                  {p.persona.segment}, {p.persona.age} жас, {p.persona.budget}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {people.length === 50 && <Survey virtual={count("yes") / 50} />}
    </>
  );
}

function Survey({ virtual }: { virtual: number }) {
  const [yes, setYes] = useState("");
  const [total, setTotal] = useState("");
  const y = parseValue(yes);
  const t = parseValue(total);
  const valid = y !== null && t !== null && Number.isInteger(y) && Number.isInteger(t) && y >= 0 && t > 0 && y <= t;
  const range = valid ? wilson(y, t) : null;
  return (
    <section className="survey">
      <h3>Шынайы адамдармен салыстырыңыз</h3>
      <p>Осы ұсынысты таныстарыңызға не клиенттерге көрсетіп, неше адам «алар едім» дегенін жазыңыз.</p>
      <div className="lab-row">
        <label className="lab-inline">
          Сұралғаны
          <input inputMode="numeric" value={total} onChange={(e) => setTotal(e.target.value)} />
        </label>
        <label className="lab-inline">
          Алар еді
          <input inputMode="numeric" value={yes} onChange={(e) => setYes(e.target.value)} />
        </label>
      </div>
      <p aria-live="polite">
        {range
          ? "Виртуалды: " +
            percent(virtual) +
            ". Шынайы адамдарда үлес " +
            percent(range[0]) +
            " мен " +
            percent(range[1]) +
            " аралығында. " +
            (virtual >= range[0] && virtual <= range[1]
              ? range[1] - range[0] > 0.4
                ? "Қайшылық жоқ, бірақ дәл айтуға көбірек адам керек."
                : "Нәтижелер сәйкес келеді."
              : "Нәтижелер алшақ: шынайы адамдарға сеніңіз.")
          : yes && total
            ? "Сандарды тексеріңіз: «алар еді» сұралғаннан көп болмауы керек."
            : "Виртуалды нәтиже – болжам. Маңызды шешімге шынайы сауалнама керек."}
      </p>
    </section>
  );
}
