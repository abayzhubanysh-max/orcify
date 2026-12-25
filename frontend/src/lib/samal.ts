import { useCallback, useState } from "react";
import type { PostCopy } from "../types/api";

export const channels = ["Instagram", "Telegram", "Facebook", "WhatsApp"] as const;
export type Channel = (typeof channels)[number];

/** Telegram Bot API: сурет жазбасының шегі. */
const TELEGRAM_CAPTION = 1024;
const WHATSAPP_SENTENCES = 3;

const clip = (text: string, limit: number) => {
  if (text.length <= limit) return text;
  const cut = text.slice(0, limit - 1);
  const space = cut.lastIndexOf(" ");
  return (space > limit / 2 ? cut.slice(0, space) : cut).trimEnd() + "…";
};
const sentences = (text: string) => text.match(/[^.!?…]+(?:[.!?…]+|$)/g)?.map((s) => s.trim()) ?? [];

/**
 * Бір пост мәтінін арнаның форматына бейімдейді. Модель қайта шақырылмайды:
 * бірдей мәтін әрқашан бірдей нұсқа береді, жаңа факт қосылмайды.
 */
export function adapt(copy: PostCopy, channel: Channel): string {
  const title = (copy.headline + " " + copy.headline_accent).trim();
  const caption = copy.caption.trim();
  const tags = copy.hashtags.map((h) => (h.startsWith("#") ? h : "#" + h));
  const join = (...parts: (string | null)[]) => parts.filter(Boolean).join("\n\n");
  switch (channel) {
    case "Instagram":
      return join(caption, tags.join(" "));
    case "Telegram":
      return clip(join(title, caption, copy.cta), TELEGRAM_CAPTION);
    case "Facebook":
      return join(title, caption, tags.slice(0, 2).join(" "));
    case "WhatsApp":
      return join(title, sentences(caption.replace(/\s+/g, " ")).slice(0, WHATSAPP_SENTENCES).join(" "), copy.cta);
  }
}

/** Әр арнаның нұсқасы немен ерекшеленеді: adapt() ережелерінің қысқа сипаттамасы. */
export const VERSION: Record<Channel, string> = {
  Instagram: "Толық мәтін, барлық хэштег",
  Telegram: "Тақырып алда, хэштегсіз, 1024 таңбаға дейін",
  Facebook: "Тақырып пен толық мәтін, екі хэштег",
  WhatsApp: "Тақырып, үш сөйлем және шақыру",
};

export type Published = Record<string, Channel[]>;
const KEY = "orcify.samal.published";

export function parsePublished(raw: string | null): Published {
  try {
    const value: unknown = JSON.parse(raw ?? "{}");
    if (typeof value !== "object" || value === null || Array.isArray(value)) return {};
    return Object.fromEntries(
      Object.entries(value).map(([id, list]) => [id, channels.filter((c) => Array.isArray(list) && list.includes(c))]),
    );
  } catch {
    return {};
  }
}

export function togglePublished(state: Published, postId: string, channel: Channel): Published {
  const current = state[postId] ?? [];
  const next = current.includes(channel) ? current.filter((c) => c !== channel) : [...current, channel];
  return { ...state, [postId]: next };
}

/** Қай пост қай арнада жарияланғанының белгілері. Осы браузерде сақталады. */
export function usePublished() {
  const [published, setPublished] = useState<Published>(() => {
    try {
      return parsePublished(localStorage.getItem(KEY));
    } catch {
      return {};
    }
  });
  const toggle = useCallback((postId: string, channel: Channel) => {
    setPublished((state) => {
      const next = togglePublished(state, postId, channel);
      try {
        localStorage.setItem(KEY, JSON.stringify(next));
      } catch {
        /* private window */
      }
      return next;
    });
  }, []);
  return { published, toggle };
}
