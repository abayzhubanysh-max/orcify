import { it, expect } from "vitest";
import { makeRequest, readCsv } from "./assistant";
it("delegates auto routing to Orcify", () => expect(makeRequest("  сәлем ", "Auto", null)).toEqual({ text: "сәлем" }));
it("does not run empty requests or finance without a file", () => {
  expect(makeRequest(" ", "Auto", null)).toBeNull();
  expect(makeRequest("Талдау", "Finance", null)).toBeNull();
});
it.each(["HR", "SMM", "Legal"] as const)("sets the chosen domain %s", (domain) => {
  expect(makeRequest("мәтін", domain, null)).toEqual({ text: "мәтін", domain });
});
const file = (name: string, size: number, content: string) => ({ name, size, text: async () => content }) as File;
it("checks attachment size, type, and content", async () => {
  await expect(readCsv(file("x.exe", 9, "123"))).rejects.toThrow();
  await expect(readCsv(file("x.csv", 5000001, "123"))).rejects.toThrow();
  await expect(readCsv(file("x.csv", 9, "   "))).rejects.toThrow();
  const csv = await readCsv(file("X.CSV", 5000000, "test"));
  expect(makeRequest("", "Auto", csv)).toMatchObject({
    domain: "Finance",
    attachment: { filename: "X.CSV", content: "test" },
    opening_balance: 0,
  });
});
