import { LIVE_BOT } from "../demo/live";
import { templatePreview } from "../demo/mode";
import { useEffect, useState } from "react";
import { dateTime, formatDate, formatMoney } from "../lib/format";
import { channels, usePublished, VERSION } from "../lib/samal";
import { api } from "../lib/api";
import type { JiraBoard, PostRecord, ReportRecord, TelegramStatus } from "../types/api";
import { Arrow } from "./layout/Brand";
import { Orbit } from "./layout/Orbit";
import { ChannelMark } from "./Channels";
import "./portal.css";
export { Landing } from "./Landing";

function useOverview<T>(fetchData: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [failed, setFailed] = useState(false);
  const [version, reload] = useState(0);
  useEffect(() => {
    let active = true;
    let timer: number;
    const load = async () => {
      try {
        const value = await fetchData();
        if (active) {
          setData(value);
          setFailed(false);
        }
      } catch {
        if (active) setFailed(true);
      } finally {
        if (active) timer = window.setTimeout(load, 30000);
      }
    };
    void load();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [version, fetchData]);
  return {
    data,
    failed,
    retry: () => {
      setFailed(false);
      reload((n) => n + 1);
    },
  };
}
type Overview<T> = ReturnType<typeof useOverview<T>>;

function Failed({ what, retry }: { what: string; retry: () => void }) {
  return (
    <p role="alert" className="desk-alert">
      {what} жүктелмеді. <button onClick={retry}>Қайталау</button>
    </p>
  );
}

/** Тақырыптағы сұраққа нақты деректермен жауап. Жүктелмеген дерек туралы үндемейді. */
export function summary(posts: PostRecord[] | null, reports: ReportRecord[] | null, board: JiraBoard | null): string {
  const parts: string[] = [];
  if (posts) parts.push(posts.length ? posts.length + " пост дайын" : "пост әлі жасалмаған");
  if (reports) parts.push(reports.length ? reports.length + " қаржы есебі бар" : "қаржы есебі әлі жүктелмеген");
  if (board) {
    const review = board.issues.filter((i) => i.status === "review").length;
    parts.push(review ? review + " тапсырма тексеруіңізді күтіп тұр" : "тексеруді күткен тапсырма жоқ");
  }
  if (!parts.length) return "";
  const text = parts.join(", ") + ".";
  return text[0]!.toUpperCase() + text.slice(1);
}

function Samal({ data: posts, failed, retry }: Overview<PostRecord[]>) {
  const { published } = usePublished();
  const latest = posts?.[0];
  return (
    <section className="desk-samal">
      <h2>Samal SMM</h2>
      <p>Бір тапсырмадан төрт арнаға бейімделген пост.</p>
      {failed && !posts && <Failed what="Посттар" retry={retry} />}
      {!posts && !failed && <p role="status">Жүктелуде…</p>}
      {posts && (
        <div className="desk-fan">
          <figure>
            <img
              src={latest?.post.image_url ?? templatePreview("cosmos")}
              alt={latest ? latest.content.headline + " " + latest.content.headline_accent : "Cosmos үлгісі"}
            />
            <figcaption>{latest ? dateTime(latest.post.created_at) : "Үлгі"}</figcaption>
          </figure>
          <svg viewBox="0 0 60 240" preserveAspectRatio="none" aria-hidden="true">
            {[30, 90, 150, 210].map((y) => (
              <path key={y} d={"M0 120C34 120 24 " + y + " 60 " + y} />
            ))}
          </svg>
          <ul>
            {channels.map((name) => {
              const live = latest && (published[latest.post.post_id] ?? []).includes(name);
              return (
                <li key={name}>
                  <ChannelMark name={name} />
                  <span>
                    <b>{name}</b>
                    <small>{VERSION[name]}</small>
                  </span>
                  {latest && <em data-state={live ? "done" : ""}>{live ? "Шықты" : "Дайын"}</em>}
                </li>
              );
            })}
          </ul>
        </div>
      )}
      <div className="desk-links">
        <a className="pill" href="#/posts">
          Пост дайындау <Arrow />
        </a>
        {latest && <a href={"#/posts?post=" + latest.post.post_id}>Соңғы постты ашу</a>}
      </div>
    </section>
  );
}

/** Боттың нақты /board жауабы: сол тақта, сол бағандар. */
/** Жария сайттағы бот: кез келген адамға ашық, сондықтан тақтасы мен жеке чаты жоқ. */
function PublicBot() {
  return (
    <section className="desk-bot">
      <h2>Telegram-бот</h2>
      <p>Пост пен жоспарды Telegram-нан да сұрай аласыз.</p>
      <div className="desk-chat">
        <span>Жаңа кофехананың ашылуына пост жаса</span>
        <div>Дайын сурет, жазба және хэштегтер осы чатқа келеді.</div>
      </div>
      <div className="desk-links">
        <a href={"https://t.me/" + LIVE_BOT} target="_blank" rel="noreferrer">
          @{LIVE_BOT} ашу
        </a>
      </div>
    </section>
  );
}

function Bot({ bot, board }: { bot: TelegramStatus | null; board: JiraBoard | null }) {
  const linked = !!bot?.configured && bot.linked_chats > 0;
  const ready = linked && bot.auto_send;
  return (
    <section className="desk-bot">
      <h2>Telegram-бот</h2>
      <p>Кеңседен тыс жүргенде де істің жайын сұраңыз.</p>
      <div className="desk-chat">
        <span>/board</span>
        <div>
          {board ? (
            <dl>
              {board.columns.map((c) => (
                <div key={c.status}>
                  <dt>{c.title}</dt>
                  <dd>{board.issues.filter((i) => i.status === c.status).length}</dd>
                </div>
              ))}
            </dl>
          ) : (
            "Тақта жүктелуде…"
          )}
        </div>
      </div>
      <p className="desk-status">
        <em data-state={ready ? "done" : ""}>
          {!bot ? "Күйі белгісіз" : ready ? "Автожіберу қосулы" : linked ? "Автожіберу өшірулі" : "Қосылмаған"}
        </em>
        {bot && ready && <small>{bot.auto_sent} нәтиже жіберілді</small>}
        {!!bot?.auto_failed && <small>{bot.auto_failed} жеткізілмеді</small>}
      </p>
      <div className="desk-links">
        <a href="#/automations">Ботты баптау</a>
      </div>
    </section>
  );
}

const sample = [
  [750, 520],
  [980, 590],
  [850, 540],
  [1150, 690],
  [1040, 640],
  [1280, 740],
] as const;
function Finance({ data, failed, retry }: Overview<ReportRecord[]>) {
  const reports = data?.slice().sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
  const latest = reports?.[0];
  return (
    <section className="desk-finance">
      <h2>Қаржы талдауы</h2>
      <p>Банк үзіндісінен кіріс, шығыс және үш айлық болжам.</p>
      {failed && !data ? (
        <Failed what="Есептер" retry={retry} />
      ) : latest ? (
        <div className="desk-report">
          <strong>{formatMoney(latest.net)}</strong>
          <span>
            Таза ақша ағыны, {formatDate(latest.period_start)} – {formatDate(latest.period_end)}
          </span>
          {latest.headline && <q>{latest.headline}</q>}
          <span>Кезең соңындағы қалдық {formatMoney(latest.closing_balance)}</span>
        </div>
      ) : (
        <div className="desk-bars">
          <div aria-hidden="true">
            {sample.map(([income, expense]) => (
              <span key={income}>
                <i style={{ height: income / 13 + "%" }} />
                <i style={{ height: expense / 13 + "%" }} />
              </span>
            ))}
          </div>
          <small>Мысал деректер. Өз есебіңіз CSV жүктелген соң шығады.</small>
        </div>
      )}
      <div className="desk-links">
        <a className="pill" href={latest ? "#/finance?report=" + latest.file.report_id : "#/finance"}>
          {latest ? "Есепті ашу" : "CSV жүктеу"} <Arrow />
        </a>
      </div>
    </section>
  );
}

function Contracts({ board }: { board: JiraBoard | null }) {
  const waiting = board?.issues.filter((i) => i.domain === "Legal" && i.status === "review") ?? [];
  return (
    <section className="desk-legal">
      <h2>Келісімшарттар</h2>
      <p>WhatsApp не Telegram хатын көшіріңіз. ЖИ шарттың деректерін өзі табады.</p>
      <figure className="desk-extract">
        <div>
          <span>
            Айына <mark>10 кг кофе</mark> керек
          </span>
          <span>
            <mark>85 000 ₸</mark>, <mark>15 қаңтарға</mark> дейін жеткіземіз
          </span>
        </div>
        <dl>
          <div>
            <dt>Нысаны</dt>
            <dd>10 кг кофе</dd>
          </div>
          <div>
            <dt>Сомасы</dt>
            <dd>85 000 ₸</dd>
          </div>
          <div>
            <dt>Мерзімі</dt>
            <dd>15 қаңтар</dd>
          </div>
        </dl>
        <figcaption>Мысал хат алмасу</figcaption>
      </figure>
      <div className="desk-links">
        <a className="pill" href="#/legal">
          Шарт дайындау <Arrow />
        </a>
        {waiting[0] && (
          <a href={"#/board?issue=" + encodeURIComponent(waiting[0].key)}>{waiting.length} шартқа дерек жетіспейді</a>
        )}
      </div>
    </section>
  );
}

function Tasks({ data: board, failed, retry }: Overview<JiraBoard>) {
  const issues = board?.issues.slice().sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at)) ?? [];
  const [onlyOpen, setOpen] = useState(false);
  const visible = issues.filter((i) => !onlyOpen || i.status !== "done");
  return (
    <section className="desk-tasks">
      <div className="desk-line">
        <h2>Тапсырмалар</h2>
        <button type="button" aria-pressed={onlyOpen} onClick={() => setOpen(!onlyOpen)}>
          Аяқталмағаны
        </button>
        <a href="#/board">Тақтаны ашу</a>
      </div>
      {failed && <Failed what="Тақта" retry={retry} />}
      {!board && !failed && <p role="status">Жүктелуде…</p>}
      {board && !visible.length && (
        <a className="desk-item" href="#/board?planner=1">
          <span>{issues.length ? "Барлық тапсырма аяқталды. Жаңа жоспар құру" : "Алғашқы жоспарды құру"}</span>
        </a>
      )}
      {visible.slice(0, 4).map((i) => (
        <a className="desk-item" key={i.key} href={"#/board?issue=" + encodeURIComponent(i.key)}>
          <small>{i.key}</small>
          <span>{i.summary}</span>
          <em data-state={i.status}>{board?.columns.find((c) => c.status === i.status)?.title || i.status}</em>
        </a>
      ))}
    </section>
  );
}

export function Dashboard({ bot }: { bot: TelegramStatus | null }) {
  const reports = useOverview(api.reports);
  const posts = useOverview(api.posts);
  const board = useOverview(api.board);
  const now = new Date();
  const day = ["Жексенбі", "Дүйсенбі", "Сейсенбі", "Сәрсенбі", "Бейсенбі", "Жұма", "Сенбі"][now.getDay()];
  return (
    <div className="desk">
      <header className="desk-hero">
        <time>{day + ", " + dateTime(now.toISOString()).split(",")[0]}</time>
        <h1>
          <span>Бизнесіңіз</span> <Orbit /> <em>бүгін қалай?</em>
        </h1>
        <p aria-live="polite">{summary(posts.data, reports.data, board.data)}</p>
        <div className="desk-cta">
          <a className="pill" href="#/home">
            ЖИ көмекшісіне жазу <Arrow />
          </a>
          <a className="pill clear" href="#/posts">
            Пост дайындау
          </a>
        </div>
      </header>
      <div className="glass">
        <div className="desk-window">
          <Samal {...posts} />
          {LIVE_BOT ? <PublicBot /> : <Bot bot={bot} board={board.data} />}
          <Finance {...reports} />
          <Contracts board={board.data} />
          <Tasks {...board} />
        </div>
      </div>
    </div>
  );
}
