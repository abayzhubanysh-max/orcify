import { AutomationsView } from "./components/AutomationsView";
import { BoardView } from "./components/board/BoardView";
import { useEffect, useState } from "react";
import { Navigation, DeliveryLink, pages } from "./components/layout/Sidebar";
import { Sky } from "./components/layout/Sky";
import { LIVE } from "./demo/live";
import { DEMO } from "./demo/mode";
import { Home } from "./components/Home";
import { api } from "./lib/api";
import type { TelegramStatus } from "./types/api";
import { FinanceWindow } from "./components/windows/FinanceWindow";
import { LegalWindow } from "./components/windows/LegalWindow";
import { LabWindow } from "./components/lab/LabWindow";
import { PostsWindow } from "./components/windows/PostsWindow";
import { useHashRoute } from "./hooks/useHashRoute";
import { useTaskRunner } from "./hooks/useTaskRunner";

import { Landing, Dashboard } from "./components/Portal";
export default function App() {
  const [route, navigate] = useHashRoute();
  // Әр терезенің өз раннері бар: терезелер арасында ауысқанда тапсырмалар жалғаса береді.
  const assistant = useTaskRunner();
  const planner = useTaskRunner();
  const posts = useTaskRunner();
  const finance = useTaskRunner();
  const legal = useTaskRunner();
  const [bot, setBot] = useState<TelegramStatus | null>(null);
  useEffect(() => {
    let active = true;
    const check = () =>
      api
        .telegramStatus()
        .then((s) => {
          if (active) setBot(s);
        })
        .catch(() => {
          if (active) setBot(null);
        });
    void check();
    const timer = window.setInterval(check, 15000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);
  const landing = ["", "#", "#/"].includes(window.location.hash);
  useEffect(() => {
    document.title = landing ? "Orcify · Бизнеске арналған ЖИ" : pages[route.view].name + " · Orcify";
    window.scrollTo(0, 0);
  }, [landing, route.view]);
  if (landing) return <Landing />;
  const sky = route.view === "dashboard" || route.view === "posts";
  const PageIcon = pages[route.view].Icon;
  const running = {
    dashboard: false,
    home: assistant.running,
    board: planner.running,
    posts: posts.running,
    finance: finance.running,
    lab: false,
    legal: legal.running,
    automations: false,
  };

  return (
    <div className={"app-shell" + (sky ? " sky" : "")}>
      {route.view === "dashboard" && <Sky />}
      <Navigation view={route.view} running={running} />
      <div className="workspace">
        <header className="app-bar">
          <span className="page-name">
            <PageIcon className="h-[18px] w-[18px]" />
            {pages[route.view].name}
          </span>
          <DeliveryLink auto={bot ? bot.auto_send && bot.configured && bot.linked_chats > 0 : null} />
        </header>
        {DEMO && (
          <p className="demo-bar">
            {LIVE ? (
              <>
                <b>Өз мәтініңізді жазып көріңіз.</b> Пост, жоспар және зертхана сұрағына бұлттағы видеокартада Gemma 4
                жауап береді, сондықтан адамдардың жеке деректерін жазбаңыз. Карта өшіп тұрса, алғашқы жауап 15 секундтай
                күттіреді.
              </>
            ) : (
              <>
                <b>Демо нұсқа.</b> ЖИ жауаптары алдын ала жазылған, мысалдарды қолданыңыз. Бетті жаңартсаңыз, бәрі
                басынан басталады.
              </>
            )}
          </p>
        )}
        <main>
          {route.view === "dashboard" && <Dashboard bot={bot} />}
          {route.view === "home" && <Home runner={assistant} />}
          {route.view === "board" && (
            <BoardView
              key={route.params.toString()}
              initialIssue={route.params.get("issue")}
              showPlanner={route.params.get("planner") === "1"}
              runner={planner}
              onNavigate={navigate}
            />
          )}
          {route.view === "posts" && (
            <PostsWindow
              runner={posts}
              openPostId={route.params.get("post")}
              onOpenPost={(post) => navigate("posts", post ? { post } : undefined)}
            />
          )}
          {route.view === "finance" && (
            <FinanceWindow runner={finance} highlightReport={route.params.get("report")} />
          )}
          {route.view === "lab" && (
            <LabWindow tool={route.params.get("tool")} onTool={(tool) => navigate("lab", { tool })} />
          )}
          {route.view === "legal" && <LegalWindow runner={legal} />}
          {route.view === "automations" && <AutomationsView />}
        </main>
      </div>
    </div>
  );
}
