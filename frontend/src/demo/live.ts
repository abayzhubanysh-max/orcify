/** Жария сайттың видеокартадағы Gemma-мен байланысы (backend/app/cloud/gateway.py). */
import { DemoLimit } from "../lib/errors";
import { isProgressEvent, type ProgressEvent, type TaskCreateRequest } from "../types/api";

/** `LIVE_URL=https://… npm run build:demo`. Бос болса, сайт тек жазылған мысалдармен жұмыс істейді. */
export const LIVE_URL = import.meta.env.VITE_LIVE_URL ?? "";
export const LIVE = LIVE_URL !== "";
/** Жария боттың аты (@-сіз). Құрастырғанда беріледі: сайт күйін сұраса, шлюз босқа оянып тұрар еді. */
export const LIVE_BOT = import.meta.env.VITE_LIVE_BOT ?? "";

const READY = " Дайын мысалдар жұмыс істеп тұр.";
const REASONS: Record<string, string> = {
  daily_limit: "Видеокартаның бүгінгі тегін уақыты бітті. Ертең қайта ашылады." + READY,
  visitor_limit: "Бір сағатқа берілген сұраныс саны бітті. Кейінірек қайталаңыз." + READY,
  busy: "Қазір сұраныс көп. Бір минуттан кейін қайталаңыз." + READY,
  too_large: "Мәтін тым ұзын. Қысқартып, қайта жіберіңіз.",
};
const DOWN = "Видеокарта қазір жауап бермеді. Сәл кейін қайталаңыз." + READY;
const PERSONAL =
  "Мәтінде ЖСН, БСН, карта немесе шот нөмірі бар сияқты. Мұндай дерек бұлтқа жіберілмейді: оны өшіріп, қайта жіберіңіз.";

/** ЖСН/БСН (12 цифр), карта (16 цифр), KZ шоты: мұндай мәтін браузерден шықпайды. */
export const hasPersonalId = (text: string): boolean =>
  /(?<!\d)\d(?:[ -]?\d){11}(?!\d)|(?<!\d)\d{4}(?:[ -]?\d{4}){3}(?!\d)|KZ\d{2}(?:\s?[A-Z0-9]{4}){4}/i.test(text);

/** Еркін сұраныс келісімшарт туралы болса, тақырыбын анықтау үшін де бұлтқа жіберілмейді. */
export const isContract = (text: string): boolean => /келісім-?\s?шарт|договор|контракт/i.test(text);

async function send(path: string, body: object): Promise<Response> {
  const text = JSON.stringify(body);
  // Есептің сандары емес, тек адам жазған мәтін тексеріледі.
  if (Object.values(body).some((value) => typeof value === "string" && hasPersonalId(value))) throw new DemoLimit(PERSONAL);
  let response: Response;
  try {
    response = await fetch(LIVE_URL + "/api/live/" + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: text,
    });
  } catch {
    throw new DemoLimit(DOWN);
  }
  if (response.ok) return response;
  const { detail } = (await response.json().catch(() => ({}))) as { detail?: unknown };
  if (response.status === 422) throw new DemoLimit("Мәтінді тексеріңіз: ол тым қысқа немесе 2000 таңбадан ұзын.");
  throw new DemoLimit((typeof detail === "string" && REASONS[detail]) || DOWN);
}

export async function askLive<T>(path: string, body: object): Promise<T> {
  return (await (await send(path, body)).json()) as T;
}

interface LiveFile {
  url: string;
  media_type: string;
  data: string;
}

/** Ағыннан толық келген оқиғаларды бөліп алады; жартысы келесі бөлікті күтеді. */
export function splitEvents(buffer: string): { events: { name: string; data: string }[]; rest: string } {
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  return {
    rest,
    events: parts.map((part) => ({
      name: /^event: (.*)$/m.exec(part)?.[1] ?? "",
      data: /^data: (.*)$/m.exec(part)?.[1] ?? "",
    })),
  };
}

/** Шлюзде әр тақта ORC-1-ден басталады; сайт тақтасында нөмірлер жалғасады. */
export const shiftKeys = (json: string, base: number): string =>
  json.replace(/\bORC-(\d+)\b/g, (_, n: string) => "ORC-" + (base + Number(n)));

function pictureUrl(file: LiveFile): string {
  const bytes = Uint8Array.from(atob(file.data), (c) => c.charCodeAt(0));
  // «#» кейінгі бөлік суретті ашуға әсер етпейді, бірақ тақтадағы сілтеме посттың нөмірін содан таниды.
  return URL.createObjectURL(new Blob([bytes], { type: file.media_type })) + "#" + file.url;
}

export async function* streamLive(
  { text, domain, post_template }: TaskCreateRequest,
  base: number,
): AsyncGenerator<ProgressEvent> {
  const response = await send("task", { text, domain, post_template });
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  const pictures: [string, string][] = [];
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    const { events, rest } = splitEvents(buffer + value);
    buffer = rest;
    for (const { name, data } of events) {
      if (name === "file") {
        const file = JSON.parse(data) as LiveFile;
        pictures.push([file.url, pictureUrl(file)]);
        continue;
      }
      const ready = pictures.reduce((json, [from, to]) => json.replaceAll(from, to), shiftKeys(data, base));
      const event: unknown = JSON.parse(ready);
      if (isProgressEvent(event)) yield event;
    }
  }
}
