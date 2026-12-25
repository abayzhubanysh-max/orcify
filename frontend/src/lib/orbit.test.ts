import { describe, expect, it } from "vitest";
import { parse, resultLink } from "../hooks/useHashRoute";
import { dateTime } from "./format";

describe("Orcify home", () => {
  it.each(["", "#/", "#/home", "#/unknown"])("opens home for %s", (hash) => {
    expect(parse(hash).view).toBe("home");
  });
  it.each(["board", "posts", "finance", "legal", "automations"])("preserves the %s link", (view) => {
    expect(parse("#/" + view).view).toBe(view);
  });
  it("opens the planning form from home", () => {
    const route = parse("#/board?planner=1");
    expect(route.view).toBe("board");
    expect(route.params.get("planner")).toBe("1");
  });
  it("links to the selected post and report", () => {
    const id = "1234567890abcdef".repeat(2);
    expect(resultLink("/api/posts/" + id + ".png")?.params).toEqual({ post: id });
    expect(resultLink("/api/finance/reports/" + id + ".pdf")?.params).toEqual({ report: id });
  });
  it("uses Kazakh month names without locale data", () => {
    expect(dateTime("2026-12-24T09:05:00")).toBe("24 желтоқсан, 09:05");
    expect(dateTime("2026-01-01T00:00:00")).toBe("1 қаңтар, 00:00");
    expect(dateTime("invalid")).toBe("—");
  });
});
