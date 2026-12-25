import { useEffect, useRef, useState } from "react";

import { ApiError, api } from "../../lib/api";
import { formatMoney } from "../../lib/format";
import { ticks } from "../../lib/scenario";
import type { FuturesResult, ScenarioChange, ScenarioResult } from "../../types/api";
import { monthLabel } from "../finance/FinanceExtras";
import "./lab.css";

/** Цифрлық егіз: 1000 нұсқаның нүктелері және қалдықтың ықтимал ауқымы. */
export function Futures({ id, changes, result }: { id: string; changes: ScenarioChange[]; result: ScenarioResult | null }) {
  const [data, setData] = useState<FuturesResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  // result — бэкенд қабылдаған өзгерістер; теріліп жатқан мән есептелмейді.
  const latest = useRef(changes);
  latest.current = changes;
  useEffect(() => {
    let active = true;
    api
      .futures(id, latest.current)
      .then((next) => {
        if (!active) return;
        setData(next);
        setError(null);
      })
      .catch((reason: unknown) => {
        if (!active) return;
        setData(null);
        setError(
          reason instanceof ApiError && reason.status === 409
            ? "1000 нұсқаны есептеу үшін кемінде үш толық айдың дерегі керек. Ұзағырақ CSV файлын талдаңыз."
            : "1000 нұсқа есептелмеді. Сервердің іске қосылғанын тексеріңіз.",
        );
      });
    return () => {
      active = false;
    };
  }, [id, result]);

  if (error) return <p className="futures-empty">{error}</p>;
  if (!data) return null;
  const { before, after, runs } = data;
  const changed = result !== null;
  const last = after.bands[after.bands.length - 1]!;
  return (
    <section className="futures">
      <div className="futures-count">
        <h3>1000 ықтимал болашақ</h3>
        <p className="futures-number">
          <b data-risk={after.shortfalls > 0}>{after.shortfalls}</b> нұсқада ақша жетпей қалады
        </p>
        <Dots total={runs} bad={after.shortfalls} />
        <p>
          {changed
            ? "Бұл шешімсіз ондай нұсқа саны: " + before.shortfalls + ". Екі жағдай да бірдей кездейсоқ айлармен салыстырылды."
            : "Бұл – ештеңе өзгермеген жағдай. Шешіміңізді жоғарыда жазып, айырмасын көріңіз."}
        </p>
      </div>
      <Fan data={data} />
      <p className="futures-note">
        Әр 10 нұсқаның 8-інде {monthLabel(last.month)} соңындағы қалдық {formatMoney(last.low)} мен {formatMoney(last.high)}{" "}
        аралығында. Монте-Карло әдісі, {data.history_months} айдың нақты ауытқуы негізінде. Маусымдылық пен күтпеген
        оқиғалар ескерілмеген.
      </p>
    </section>
  );
}

function Dots({ total, bad }: { total: number; bad: number }) {
  const columns = 50;
  const draw = (from: number, to: number) => {
    let path = "";
    for (let i = from; i < to; i++) {
      path += "M" + ((i % columns) * 8 + 1) + " " + (Math.floor(i / columns) * 8 + 4) + "a3 3 0 1 0 6 0a3 3 0 1 0 -6 0";
    }
    return path;
  };
  return (
    <svg
      className="futures-dots"
      viewBox={"0 0 400 " + (total / columns) * 8}
      role="img"
      aria-label={total + " нұсқа, оның ішінде ақша жетпейтіні " + bad}
    >
      <path data-bad="true" d={draw(0, bad)} />
      <path d={draw(bad, total)} />
    </svg>
  );
}

const HEIGHT = 270;
const PAD = { top: 14, right: 14, bottom: 28, left: 70 };

function Fan({ data }: { data: FuturesResult }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(560);
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    if (!box.current) return;
    const observer = new ResizeObserver(([entry]) => entry && setWidth(Math.max(260, entry.contentRect.width)));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);
  const { bands, samples } = data.after;
  // Шеткі нұсқалар осьті созбауы үшін масштаб 80% ауқымға сүйенеді.
  const lows = bands.map((b) => b.low);
  const highs = bands.map((b) => b.high);
  const reach = (Math.max(...highs) - Math.min(...lows)) * 0.25;
  const axis = ticks([Math.min(...lows) - reach, Math.max(...highs) + reach]);
  const low = axis[0]!;
  const high = axis[axis.length - 1]!;
  const x = (i: number) => PAD.left + (i * (width - PAD.left - PAD.right)) / Math.max(1, bands.length - 1);
  const y = (v: number) => PAD.top + ((high - v) / (high - low || 1)) * (HEIGHT - PAD.top - PAD.bottom);
  const line = (values: number[]) => values.map((v, i) => (i ? "L" : "M") + x(i) + " " + y(v)).join("");
  const area = line(highs) + lows.map((_, i) => "L" + x(lows.length - 1 - i) + " " + y(lows[lows.length - 1 - i]!)).join("") + "Z";
  const active = hover === null ? null : bands[hover];
  const clip = "fan-" + data.after.shortfalls + "-" + Math.round(width);
  return (
    <figure className="futures-fan">
      <figcaption>
        <b>Ай соңындағы қалдық</b>
        <span data-key="middle">Орта нұсқа</span>
        <span data-key="band">10 нұсқаның 8-і</span>
        <span data-key="path">Жеке нұсқалар</span>
      </figcaption>
      <div ref={box} onPointerLeave={() => setHover(null)}>
        <svg width={width} height={HEIGHT} aria-hidden="true">
          <clipPath id={clip}>
            <rect x={PAD.left} y={PAD.top} width={width - PAD.left - PAD.right} height={HEIGHT - PAD.top - PAD.bottom} />
          </clipPath>
          {axis.map((v) => (
            <g key={v}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} data-zero={v === 0} />
              <text x={PAD.left - 10} y={y(v) + 4} textAnchor="end">
                {v === 0 ? "0" : formatAxis(v)}
              </text>
            </g>
          ))}
          <g clipPath={"url(#" + clip + ")"}>
            <path d={area} className="band" />
            {samples.map((s, i) => (
              <path key={i} d={line(s)} className="path" />
            ))}
          </g>
          <path d={line(bands.map((b) => b.middle))} className="middle" />
          {bands.map((b, i) => (
            <g key={b.month}>
              <circle cx={x(i)} cy={y(b.middle)} r={4.5} />
              <text
                x={x(i)}
                y={HEIGHT - 7}
                textAnchor={i === 0 ? "start" : i === bands.length - 1 ? "end" : "middle"}
              >
                {width < 420 ? monthLabel(b.month).split(" ")[0] : monthLabel(b.month)}
              </text>
              <rect
                className="hit"
                x={x(i) - width / bands.length / 2}
                width={width / bands.length}
                height={HEIGHT}
                onPointerEnter={() => setHover(i)}
                onPointerDown={() => setHover(i)}
              />
            </g>
          ))}
        </svg>
        {active && hover !== null && (
          <div className="whatif-tip" style={{ left: Math.min(Math.max(x(hover), 105), width - 105) }}>
            <b>{monthLabel(active.month)}</b>
            <span>Жоғарғы шек: {formatMoney(active.high)}</span>
            <span>Орта нұсқа: {formatMoney(active.middle)}</span>
            <span>Төменгі шек: {formatMoney(active.low)}</span>
          </div>
        )}
      </div>
    </figure>
  );
}

const formatAxis = (v: number) =>
  Math.abs(v) >= 1_000_000
    ? (v / 1_000_000).toLocaleString("ru-RU", { maximumFractionDigits: 2 }) + " млн"
    : Math.round(v / 1000).toLocaleString("ru-RU") + " мың";
