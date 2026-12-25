import { expect, it } from "vitest";
import { isoDay, parseValue, wilson } from "./lab";

it("Wilson interval matches reference values", () => {
  const [low, high] = wilson(20, 20);
  expect(low).toBeCloseTo(0.839, 3);
  expect(high).toBeCloseTo(1, 6);
  expect(wilson(0, 34)[1]).toBeCloseTo(0.1015, 3);
  expect(wilson(5, 10)[0]).toBeCloseTo(0.2366, 3);
});

it("local day does not shift at night", () => expect(isoDay(new Date(2026, 11, 25, 0, 30))).toBe("2026-12-25"));

it("reads typed numbers and rejects text", () => {
  expect(parseValue("1 200,5")).toBe(1200.5);
  expect(parseValue("0")).toBe(0);
  expect(parseValue(" ")).toBeNull();
  expect(parseValue("көп")).toBeNull();
});
