import { afterEach, describe, expect, it, vi } from "vitest";

import { resultLink } from "../hooks/useHashRoute";
import type { ProgressEvent } from "../types/api";
import { askLive, hasPersonalId, isContract, shiftKeys, splitEvents, streamLive } from "./live";

const reply = (body: BodyInit, status = 200) => vi.fn(() => Promise.resolve(new Response(body, { status })));
afterEach(() => vi.unstubAllGlobals());

describe("hasPersonalId", () => {
  it("жеке нөмірлерді таниды", () => {
    for (const text of ["ЖСН 900101300017", "900101 300017", "4400 1234 5678 9012", "KZ12 3456 7890 1234 5678"])
      expect(hasPersonalId(text), text).toBe(true);
  });
  it("баға, телефон және күнге кедергі жасамайды", () => {
    for (const text of ["1 500 000 ₸", "+7 777 123 45 67", "25.12.2026, −20%", "Абай 10, @tau.coffee"])
      expect(hasPersonalId(text), text).toBe(false);
  });
});

it("келісімшарт туралы сұранысты таниды", () => {
  for (const text of ["Келісімшарт жаса", "Нова компаниясымен келісім-шарт", "Нужен договор"]) expect(isContract(text), text).toBe(true);
  for (const text of ["Жеңілдік шарттары туралы пост", "Ашылу жоспары"]) expect(isContract(text), text).toBe(false);
});

it("жеке нөмірі бар мәтін желіге шықпайды", async () => {
  const fetch = reply("{}");
  vi.stubGlobal("fetch", fetch);
  await expect(askLive("draft", { question: "ЖСН 900101300017" })).rejects.toThrow("бұлтқа жіберілмейді");
  expect(fetch).not.toHaveBeenCalled();
});

it("шек пен үзіліс түсінікті айтылады", async () => {
  vi.stubGlobal("fetch", reply('{"detail":"daily_limit"}', 429));
  await expect(askLive("draft", { question: "Баға" })).rejects.toThrow("Ертең қайта ашылады");
  vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("offline"))));
  await expect(askLive("draft", { question: "Баға" })).rejects.toThrow("жауап бермеді");
});

it("үзіліп келген оқиғаны күтеді", () => {
  const first = splitEvents('event: progress\ndata: {"a":1}\n\nevent: progress\nda');
  expect(first.events).toEqual([{ name: "progress", data: '{"a":1}' }]);
  expect(splitEvents(first.rest + 'ta: {"b":2}\n\n').events).toEqual([{ name: "progress", data: '{"b":2}' }]);
});

it("карточка нөмірлері тақтаны жалғастырады", () => {
  expect(shiftKeys('{"key":"ORC-1","parent_key":"ORC-12"}', 20)).toBe('{"key":"ORC-21","parent_key":"ORC-32"}');
});

it("сурет оқиғадан алынып, посттың сілтемесіне қойылады", async () => {
  const id = "a".repeat(32);
  const url = "/api/posts/" + id + ".png";
  const file = JSON.stringify({ url, media_type: "image/png", data: btoa("png") });
  const done = JSON.stringify({ status: "completed", progress: 100, message: "ORC-1", domain: "SMM", image: url });
  vi.stubGlobal("fetch", reply(`event: file\ndata: ${file}\n\nevent: progress\ndata: ${done}\n\n`));
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:http://site/1" }));
  const events: ProgressEvent[] = [];
  for await (const event of streamLive({ text: "Пост жаса", domain: "SMM" }, 4)) events.push(event);
  expect(events).toHaveLength(1);
  expect(events[0]!.message).toBe("ORC-5");
  const image = (events[0] as unknown as { image: string }).image;
  expect(image).toBe("blob:http://site/1#" + url);
  expect(resultLink(image)?.params).toEqual({ post: id });
});
