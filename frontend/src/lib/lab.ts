import { ApiError, DemoLimit } from "./errors";

/** Модель қатесінің түсінікті мәтіні. */
export const modelError = (error: unknown): string =>
  error instanceof DemoLimit
    ? error.message
    : error instanceof ApiError && error.status === 503
    ? "ЖИ қазір жауап бермеді. Gemma іске қосылғанын тексеріп, қайталап көріңіз."
    : "Сұраныс орындалмады. Сервердің іске қосылғанын тексеріп, қайталап көріңіз.";

/** Үлестің 95% сенім аралығы (Уилсон әдісі): аз сауалнамада да дұрыс жұмыс істейді. */
export function wilson(yes: number, total: number): [number, number] {
  const z = 1.959964;
  const share = yes / total;
  const scale = 1 + (z * z) / total;
  const center = (share + (z * z) / (2 * total)) / scale;
  const half = (z / scale) * Math.sqrt((share * (1 - share)) / total + (z * z) / (4 * total * total));
  return [Math.max(0, center - half), Math.min(1, center + half)];
}

/** Жергілікті күн YYYY-MM-DD: toISOString Қазақстанда түнде кешегі күнді береді. */
export function isoDay(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate());
}

/** «1 200,5» -> 1200.5; бос не қате мән -> null. */
export function parseValue(text: string): number | null {
  const clean = text.replace(/\s/g, "").replace(",", ".");
  const value = Number(clean);
  return clean === "" || !Number.isFinite(value) ? null : value;
}
