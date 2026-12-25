import { useEffect, useState } from "react";

import { LIVE_BOT } from "../demo/live";
import { DEMO } from "../demo/mode";
import { api } from "../lib/api";
import type { TelegramStatus } from "../types/api";
import { McpStatusPanel } from "./McpStatusPanel";

interface FlowNode {
  title: string;
  detail: string;
  glyph: string;
}

const FLOW: FlowNode[] = [
  { title: "Telegram", detail: LIVE_BOT ? "Ботқа хабарлама" : "Ботқа хабарлама немесе CSV", glyph: "✈" },
  { title: "Бағыттау", detail: "Құралды таңдау", glyph: "◆" },
  { title: "Орындау", detail: "Тапсырманы өңдеу", glyph: "✦" },
  ...(LIVE_BOT ? [] : [{ title: "Тақта", detail: "Карточканы жаңарту", glyph: "▦" }]),
  { title: "Чатқа жауап", detail: "Дайын нәтиже", glyph: "↩" },
];

const PUBLIC_COMMANDS: [string, string][] = [
  ["Пост", "«Жаңа кофехананың ашылуына пост жаса» — сурет, жазба және хэштегтер"],
  ["Жоспар", "«Гүл дүкенін 8 наурызға дайындау жоспарын құр» — тапсырмалар тізімі"],
  ["/start, /help", "анықтама"],
];

const COMMANDS: [string, string][] = LIVE_BOT ? PUBLIC_COMMANDS : [
  ["Кез келген мәтін", "агенттерге тапсырма: «Instagram үшін пост жаса…», «Онбординг жоспарын құр…», келісімшарт үшін хат-алмасу"],
  ["CSV-құжат", "үзіндінің жергілікті қаржылық талдауы (файлға жазба — тапсырманы нақтылау)"],
  ["/board", "Orcify Jira тақтасының бағандар бойынша қорытындысы"],
  ["/start, /help", "анықтама"],
];

/** Автоматтандыру: n8n стиліндегі воркфлоу ретінде Telegram-бот, бірақ сыртқы оркестраторсыз. */
export function AutomationsView() {
  const [status, setStatus] = useState<TelegramStatus | null>(null);
  const [down, setDown] = useState(false);

  useEffect(() => {
    let alive = true;
    const load = () =>
      api
        .telegramStatus()
        .then((s) => {
          if (!alive) return;
          setStatus(s);
          setDown(false);
        })
        .catch(() => alive && setDown(true));
    void load();
    const id = window.setInterval(load, 5000);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, []);

  const live = LIVE_BOT !== "" || (status?.polling ?? false);
  const username = LIVE_BOT || status?.bot_username;

  return (
    <div className="px-4 pb-16 pt-5 sm:px-8">
      <h1 className="mt-1 text-2xl font-semibold text-ink">Автоматтандыру</h1>
      <p className="mt-1 max-w-2xl text-sm text-ink-soft">
        {LIVE_BOT
          ? "Telegram-ботқа тапсырма жазсаңыз, дайын нәтиже сол чатқа келеді."
          : "Telegram-ботқа тапсырма жіберсеңіз, ол тақтаға қосылады. Дайын нәтиже чатқа келеді."}
      </p>

      <section className="mt-6 rounded-lg bg-white p-5 shadow-card">
        <div className="flex flex-wrap items-center gap-3">
          <span className={`h-2.5 w-2.5 rounded-full ${live ? "animate-pulse bg-[#22a06b]" : status?.configured ? "bg-warn" : "bg-ink-mute/40"}`} />
          <p className="font-semibold text-ink">
            {LIVE_BOT
              ? `@${LIVE_BOT} — бәріне ашық бот`
              : down
              ? "Бэкенд қолжетімсіз"
              : !status
                ? "Жүктелуде…"
                : !status.configured
                  ? DEMO
                    ? "Демо нұсқада бот қосылмаған"
                    : "Бот бапталмаған"
                  : live && username
                    ? `@${username} хабарламаларды тыңдайды`
                    : "Бот бапталған, бірақ іске қосылмаған"}
          </p>
          {username && <a href={`https://t.me/${username}`} target="_blank" rel="noreferrer" className="btn-primary ml-auto">
            @{username} ашу
          </a>}
        </div>
        {LIVE_BOT && (
          <p className="mt-3 text-sm text-ink-soft">
            Жауапты бұлттағы видеокартада Gemma 4 жазады. Карта өшіп тұрса, алғашқы жауап 20 секундтай күттіреді. Бір
            чатқа сағатына 20 сұраныс беріледі. Бот CSV файл мен келісімшартты қабылдамайды: олар толық нұсқада өңделеді.
          </p>
        )}
        {DEMO && !LIVE_BOT && (
          <p className="mt-3 text-sm text-ink-soft">
            Бот толық нұсқада жұмыс істейді: оған кәсіпкер өз токенін қосады. Төменде оның жұмыс реті көрсетілген.
          </p>
        )}
        {!DEMO && status && !status.configured && (
          <p className="mt-3 text-sm text-ink-soft">
            @BotFather-ден токенді <code className="rounded bg-paper-col px-1 font-mono text-xs">backend/.env</code> ішіне{" "}
            <code className="rounded bg-paper-col px-1 font-mono text-xs">TELEGRAM_BOT_API_KEY=…</code> ретінде қосыңыз да, бэкендті қайта іске қосыңыз.
          </p>
        )}
        {status?.auto_send && (
          <div className="mt-4 rounded-md bg-local-soft p-4 text-sm text-ink" role="status">
            <p className="font-semibold text-local">Жеке чатқа автоматты жіберу қосулы</p>
            <p className="mt-1">Сайтта жасалған жаңа посттар, PDF есептер, Word келісімшарттары мен Jira тапсырмалары Telegram-дағы жеке чатыңызға жіберіледі.</p>
            <p className="mt-2 text-xs tabular-nums">Сервер іске қосылғалы жіберілгені — {status.auto_sent} · Кезекте — {status.auto_pending}</p>
            {status.auto_failed > 0 && <p className="mt-1 text-warn">Жеткізілмеген нәтиже саны — {status.auto_failed}. Пост пен есепті қолмен қайта жіберуге болады.</p>}
          </div>
        )}
        {status?.last_error && <p className="mt-3 text-xs text-warn">Bot API-дың соңғы қатесі: {status.last_error}</p>}
        {status && !LIVE_BOT && (
          <dl className="mt-5 grid grid-cols-3 gap-4 border-t border-paper-line pt-4">
            {[
              ["Чаттар", status.linked_chats],
              ["Хабарламалар", status.handled_messages],
              ["Орындалған тапсырмалар", status.completed_runs],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-xs text-ink-mute">{label}</dt>
                <dd className="text-2xl font-semibold tabular-nums text-ink">{value}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>

      <section className="automation-steps" aria-label="Боттың жұмыс реті">
        {FLOW.map(node=><div key={node.title}><span aria-hidden>{node.glyph}</span><div><b>{node.title}</b><p>{node.detail}</p></div></div>)}
      </section>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-lg bg-white p-5 shadow-card">
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-ink-soft">Бот нені түсінеді</h2>
          <dl className="space-y-3 text-sm">
            {COMMANDS.map(([cmd, text]) => (
              <div key={cmd} className="grid grid-cols-[120px_minmax(0,1fr)] gap-3">
                <dt className="font-mono text-xs font-semibold text-ink">{cmd}</dt>
                <dd className="text-ink-soft">{text}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-4 rounded-md bg-paper p-3 text-xs text-ink-soft">
            {LIVE_BOT
              ? "Хабарламаңыз Telegram мен Modal серверлері арқылы өтеді. Адамдардың жеке деректерін жазбаңыз."
              : "Telegram — бұлттық сервис. Жіберілген нәтижелер Telegram-да сақталады. Модель мен трекер осы компьютерде жұмыс істейді."}
          </p>
        </section>
        <McpStatusPanel activeDomain={null} />
      </div>
    </div>
  );
}
