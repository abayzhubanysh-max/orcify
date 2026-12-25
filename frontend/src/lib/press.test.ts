import { expect, it } from "vitest";

import { pressScale } from "./press";

it("кіші батырма көбірек, кең карточка азырақ кішірейеді", () => {
  expect(pressScale(40, 40)).toBe(0.93);
  expect(pressScale(600, 80)).toBeCloseTo(0.98);
  expect(pressScale(0, 0)).toBe(0.93);
});
