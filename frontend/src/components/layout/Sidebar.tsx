import { useState } from "react";
import type { View } from "../../hooks/useHashRoute";
import { BoltIcon, BoardIcon, ChartIcon, DocIcon, FlaskIcon, ImageIcon, SendIcon } from "../icons";
import { HomeIcon, LOGO } from "./Brand";
import { PrivacyBadge } from "../PrivacyBadge";
import { LIVE_BOT } from "../../demo/live";

export const pages = {
  dashboard: { name: "Басқару панелі", Icon: HomeIcon },
  home: { name: "ЖИ көмекшісі", Icon: BoltIcon },
  board: { name: "Тапсырмалар", Icon: BoardIcon },
  posts: { name: "Samal SMM", Icon: ImageIcon },
  finance: { name: "Қаржы", Icon: ChartIcon },
  lab: { name: "Зертхана", Icon: FlaskIcon },
  legal: { name: "Келісімшарттар", Icon: DocIcon },
  automations: { name: "Telegram-бот", Icon: SendIcon },
};
const groups: [string, View[]][] = [
  ["Жұмыс кеңістігі", ["dashboard", "home", "board"]],
  ["ЖИ құралдары", ["posts", "finance", "lab", "legal"]],
  ["Байланыс", ["automations"]],
];

export function Navigation({ view, running }: { view: View; running: Record<View, boolean> }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <aside
      className="rail"
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          setExpanded(false);
          document.getElementById("menu-toggle")?.focus();
        }
      }}
    >
      <div className="rail-top">
        <button
          id="menu-toggle"
          aria-controls="page-nav"
          aria-expanded={expanded}
          aria-label="Мәзір"
          onClick={() => setExpanded((v) => !v)}
          type="button"
        >
          <svg
            width="21"
            height="21"
            viewBox="0 0 24 24"
            aria-hidden
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          >
            <path d={expanded ? "M5 5l14 14M5 19L19 5" : "M3 5h18M3 12h18M3 19h18"} />
          </svg>
        </button>
        <a onClick={() => setExpanded(false)} href="#/" className="wordmark" aria-label="Orcify басты беті">
          <img src={LOGO} alt="" />
          Orcify
        </a>
      </div>
      <nav id="page-nav" data-expanded={expanded} aria-label="Бөлімдер">
        {groups.map(([title, items]) => (
          <div key={title}>
            <p>{title}</p>
            {items.map((key) => {
              const { name, Icon } = pages[key];
              return (
                <a
                  key={key}
                  onClick={() => setExpanded(false)}
                  data-swarm-target
                  href={"#/" + key}
                  aria-current={view === key ? "page" : undefined}
                >
                  <Icon className="h-5 w-5 shrink-0" />
                  {name}
                  {running[key] && <i className="running" aria-label="Орындалуда" />}
                </a>
              );
            })}
          </div>
        ))}
      </nav>
      <div className="model-info">
        <PrivacyBadge />
      </div>
    </aside>
  );
}

export function DeliveryLink({ auto }: { auto: boolean | null }) {
  if (LIVE_BOT)
    return (
      <a href={"https://t.me/" + LIVE_BOT} target="_blank" rel="noreferrer" className="delivery" title="Ботты Telegram-да ашу">
        <SendIcon className="h-4 w-4" />
        <span>
          Telegram<span className="delivery-detail"> · @{LIVE_BOT}</span>
        </span>
      </a>
    );
  return (
    <a href="#/automations" className="delivery" title="Telegram баптауларын ашу">
      <SendIcon className="h-4 w-4" />
      <span>
        Telegram
        <span className="delivery-detail">{auto === null ? " · Күйі белгісіз" : " · Автоматты жіберу"}</span>
      </span>
      {auto !== null && <strong className={auto ? "positive" : ""}>{auto ? "Қосулы" : "Өшірулі"}</strong>}
    </a>
  );
}
