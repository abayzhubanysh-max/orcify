import type { Domain, TaskAttachment, TaskCreateRequest } from "../types/api";

export type Mode = "Auto" | Domain;
export function makeRequest(text: string, mode: Mode, csv: TaskAttachment | null): TaskCreateRequest | null {
  const prompt = text.trim();
  if (csv)
    return {
      text: prompt || "Кіріс пен шығысты талдап, PDF есеп дайында.",
      domain: "Finance",
      attachment: csv,
      opening_balance: 0,
    };
  if (!prompt || mode === "Finance") return null;
  return mode === "Auto" ? { text: prompt } : { text: prompt, domain: mode };
}
export async function readCsv(file: File): Promise<TaskAttachment> {
  if (!file.name.toLowerCase().endsWith(".csv")) throw new Error("CSV файлын таңдаңыз.");
  if (file.size > 5_000_000) throw new Error("Файл көлемі 5 МБ-тан аспауы керек.");
  if (file.name.length > 200) throw new Error("Файлдың атауын қысқартыңыз.");
  const content = await file.text();
  if (!content.trim()) throw new Error("Файл бос. Басқа файлды таңдаңыз.");
  return { filename: file.name, media_type: "text/csv", content };
}
