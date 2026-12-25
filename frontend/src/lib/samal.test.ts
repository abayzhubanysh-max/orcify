import { describe, expect, it } from "vitest";
import type { PostCopy } from "../types/api";
import { adapt, parsePublished, togglePublished } from "./samal";

const copy: PostCopy = {
  template: "neon",
  kicker: null,
  headline: "Қара",
  headline_accent: "Жұма",
  subtitle: "",
  cta: "Тапсырыс беру",
  handle: "@alfa",
  caption: "Бірінші сөйлем. Екінші сөйлем!\n\nҮшінші сөйлем. Төртінші сөйлем.",
  hashtags: ["#бір", "екі", "#үш"],
};

describe("Samal channel versions", () => {
  it("keeps every hashtag on Instagram", () => {
    expect(adapt(copy, "Instagram")).toBe(copy.caption + "\n\n#бір #екі #үш");
  });
  it("keeps only two hashtags on Facebook", () => {
    expect(adapt(copy, "Facebook")).toContain("#бір #екі");
    expect(adapt(copy, "Facebook")).not.toContain("#үш");
  });
  it("shortens WhatsApp to three sentences without hashtags", () => {
    expect(adapt(copy, "WhatsApp")).toBe("Қара Жұма\n\nБірінші сөйлем. Екінші сөйлем! Үшінші сөйлем.\n\nТапсырыс беру");
  });
  it("fits the Telegram photo caption limit", () => {
    const text = adapt({ ...copy, caption: "ұзын сөз ".repeat(300) }, "Telegram");
    expect(text.length).toBeLessThanOrEqual(1024);
    expect(text.endsWith("…")).toBe(true);
    expect(adapt(copy, "Telegram")).not.toContain("#");
  });
});

describe("publication marks", () => {
  it("toggles one channel without touching the others", () => {
    const one = togglePublished({ a: ["Telegram"] }, "a", "Facebook");
    expect(one).toEqual({ a: ["Telegram", "Facebook"] });
    expect(togglePublished(one, "a", "Telegram")).toEqual({ a: ["Facebook"] });
  });
  it("ignores damaged storage", () => {
    expect(parsePublished("{bad")).toEqual({});
    expect(parsePublished("[]")).toEqual({});
    expect(parsePublished('{"a":["Telegram","MySpace"],"b":4}')).toEqual({ a: ["Telegram"], b: [] });
  });
});
