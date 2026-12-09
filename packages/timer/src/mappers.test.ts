import { describe, expect, it } from "vitest";
import { parseTimerData } from "./mappers";

describe("parseTimerData", () => {
  it("accepts a camelCase payload", () => {
    expect(
      parseTimerData({ mode: "focus", isRunning: true, endsAt: 1_700_000_000_000, remainingTime: null }),
    ).toEqual({ mode: "focus", isRunning: true, endsAt: 1_700_000_000_000, remainingTime: null });
  });

  it("accepts a legacy snake_case payload", () => {
    expect(
      parseTimerData({ mode: "break", is_running: false, ends_at: null, remaining_time: 120_000 }),
    ).toEqual({ mode: "break", isRunning: false, endsAt: null, remainingTime: 120_000 });
  });

  it("prefers camelCase keys when both are present", () => {
    expect(
      parseTimerData({ mode: "focus", isRunning: false, is_running: true, endsAt: null, remainingTime: 5 }),
    ).toEqual({ mode: "focus", isRunning: false, endsAt: null, remainingTime: 5 });
  });

  it("treats missing endsAt/remainingTime as null", () => {
    expect(parseTimerData({ mode: "focus", isRunning: false })).toEqual({
      mode: "focus",
      isRunning: false,
      endsAt: null,
      remainingTime: null,
    });
  });

  it.each([
    ["null", null],
    ["a string", "timer"],
    ["an array", []],
    ["an empty object", {}],
    ["an unknown mode", { mode: "nap", isRunning: false, endsAt: null, remainingTime: null }],
    ["a non-boolean isRunning", { mode: "focus", isRunning: "yes", endsAt: null, remainingTime: null }],
    ["a string endsAt", { mode: "focus", isRunning: true, endsAt: "soon", remainingTime: null }],
    ["a NaN remainingTime", { mode: "focus", isRunning: false, endsAt: null, remainingTime: NaN }],
    ["running without endsAt", { mode: "focus", isRunning: true, endsAt: null, remainingTime: null }],
  ])("rejects %s", (_label, input) => {
    expect(parseTimerData(input)).toBeNull();
  });
});
