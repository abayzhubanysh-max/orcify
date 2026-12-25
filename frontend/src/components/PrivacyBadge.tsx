import { useEffect, useState } from "react";

import { LIVE } from "../demo/live";
import { DEMO } from "../demo/mode";
import { api } from "../lib/api";
import type { HealthResponse } from "../types/api";

const ERROR_TEXT: Record<string, string> = {
  unauthorized: "API-кілт қате",
  connection_error: "Unsloth Studio іске қосылмаған",
  model_not_found: "модель жүктелмеген",
};

/** Жергілікті модель күйі. */
export function PrivacyBadge() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [backendDown, setBackendDown] = useState(false);

  useEffect(() => {
    let alive = true;
    const load = () =>
      api
        .health()
        .then((h) => {
          if (!alive) return;
          setHealth(h);
          setBackendDown(false);
        })
        .catch(() => alive && setBackendDown(true));
    void load();
    const id = window.setInterval(load, 15_000);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, []);

  const ok = health?.status === "ok";
  const model =
    health?.llm.model
      ?.replace(/^unsloth\//, "")
      .replace(/-GGUF$/, "")
      .replace(/^gemma-4-E4B-it$/i, "Gemma 4 E4B") ?? "Gemma 4";
  const problem = backendDown
    ? "бэкенд жауап бермейді"
    : health && !ok
      ? (ERROR_TEXT[health.llm.error_code ?? ""] ?? "модель қолжетімсіз")
      : null;

  if (DEMO)
    return (
      <div
        className="model-block"
        title={LIVE ? "Мәтініңіз Modal бұлтында өңделеді, есептеулер браузеріңізде жүреді" : "Есептеулер браузеріңізде жүреді"}
      >
        <b>Gemma 4 E4B</b>
        <span>
          <i className="bg-local" />
          {LIVE ? "Бұлттағы видеокарта" : "Жазылған жауаптар"}
        </span>
      </div>
    );
  return (
    <div
      className="model-block"
      title={health?.llm.context_length ? "Контекст · " + health.llm.context_length : undefined}
    >
      <b>{model}</b>
      <span className={problem ? "text-warn" : ""}>
        <i className={problem ? "bg-warn" : ok ? "bg-local" : "bg-ink-mute"} />
        {problem || (ok ? "Жергілікті модель" : "Тексерілуде…")}
      </span>
    </div>
  );
}
