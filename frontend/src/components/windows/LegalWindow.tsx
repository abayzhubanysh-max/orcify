import { useState } from "react";

import type { TaskRunner } from "../../hooks/useTaskRunner";
import samples from "../../lib/samples.json";
import { STAGE_LABEL } from "../../lib/stages";
import { LegalResultView } from "../LegalResultView";
import { AgentComposer, AgentStage, Skeleton, WindowHeader, type ComposerSample } from "../shared";

const SAMPLES: ComposerSample[] = samples.legal;

/** «Келісімшарттар» терезесі: хат-алмасу -> деректемелер (Structured Output) -> тексеру -> үлгі бойынша .docx. */
export function LegalWindow({ runner }: { runner: TaskRunner }) {
  const [text, setText] = useState("");
  const legal = runner.result?.legal ?? null;

  return (
    <div className="px-4 pb-28 pt-5 sm:px-8" data-swarm-scope="legal">
      <WindowHeader title="Келісімшарттар">
        Хат алмасудан қажетті деректерді алып, Word форматында келісімшарт жобасын дайындаңыз.
      </WindowHeader>
      <div className="legal-workspace">
      <AgentComposer
        id="legal-text"
        label="Хат-алмасу немесе өтініш"
        hint="Мәтінді осында қойыңыз"
        placeholder="WhatsApp/Telegram-дағы хат-алмасуды деректемелермен және мәміле шарттарымен көшіріп қойыңыз…"
        text={text}
        onText={setText}
        samples={SAMPLES}
        rows={6}
        runner={runner}
        submitLabel="Келісімшарт дайындау"
        onSubmit={() => void runner.submit({ text: text.trim(), domain: "Legal" })}
      />
      <aside className="legal-note"><div className="doc-glyph" aria-hidden><svg width="42" height="50" viewBox="0 0 42 50" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 1h22l14 14v31a3 3 0 0 1-3 3H4a3 3 0 0 1-3-3V4a3 3 0 0 1 3-3ZM26 1v14h14M10 24h21M10 31h21M10 38h13"/></svg>DOCX</div>
        <h2>Қажет деректер</h2>
        <ul><li>Тараптардың атауы, ЖСН немесе БСН</li><li>Қызметтің сипаттамасы</li><li>Бағасы мен орындалу мерзімі</li></ul>
        <p>Жібермес бұрын деректерді тексеріңіз. Автоматты жіберу қосулы болса, дайын құжат Telegram-ға да түседі.</p>
      </aside>
      </div>
      <section data-swarm-focus="legal" className="mt-6 min-h-[160px]" aria-live="polite">
        {runner.running ? (
          <div className="space-y-3 rounded-lg bg-white p-5 shadow-card">
            <p className="text-sm text-ink-soft">{STAGE_LABEL[runner.latest?.status ?? "classifying_intent"]}…</p>
            <Skeleton className="h-6 w-1/2" />
            <Skeleton className="h-24" />
          </div>
        ) : legal && runner.latest?.status === "completed" ? (
          <div className="animate-fade-up">
            <LegalResultView key={runner.taskId ?? "legal"} result={legal} />
          </div>
        ) : null}
      </section>
      <AgentStage runner={runner} focusSelector={runner.running ? '[data-swarm-focus="legal"]' : null} scopeSelector='[data-swarm-scope="legal"]' />
    </div>
  );
}
