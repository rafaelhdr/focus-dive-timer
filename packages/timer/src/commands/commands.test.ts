import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const pushed = vi.hoisted(() => [] as unknown[]);
vi.mock("@focusdive/config", () => ({ isDebug: false }));
vi.mock("../realtime/sync", () => ({ pushTimerToServer: (d: unknown) => void pushed.push(d) }));

import { addFocusMinutes, pauseTimer, resetTimer, setTimerMode, startTimer } from "./index";
import { useTimerStore } from "../store/timerStore";

const initial = useTimerStore.getState();
const store = () => useTimerStore.getState();
const timerOf = () => {
  const { mode, endsAt, remainingTime, isRunning } = store();
  return { mode, endsAt, remainingTime, isRunning };
};

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(Date.UTC(2026, 0, 1, 12, 0, 0, 0));
  pushed.length = 0;
});

afterEach(() => {
  useTimerStore.setState(initial, true);
  vi.useRealTimers();
});

describe("timer commands apply the change locally and push exactly that state", () => {
  it("startTimer", async () => {
    await startTimer();
    expect(store().isRunning).toBe(true);
    expect(pushed).toEqual([timerOf()]);
  });

  it("pauseTimer", async () => {
    await startTimer();
    vi.advanceTimersByTime(60_000);
    await pauseTimer();
    expect(store()).toMatchObject({ isRunning: false, endsAt: null });
    expect(pushed).toHaveLength(2);
    expect(pushed[1]).toEqual(timerOf());
  });

  it("resetTimer", async () => {
    await startTimer();
    await resetTimer();
    expect(pushed[1]).toEqual({ mode: "focus", isRunning: false, endsAt: null, remainingTime: 25 * 60_000 });
  });

  it("setTimerMode", async () => {
    await setTimerMode("break");
    expect(pushed).toEqual([{ mode: "break", isRunning: false, endsAt: null, remainingTime: 5 * 60_000 }]);
  });

  it("addFocusMinutes", async () => {
    await startTimer();
    const before = store().endsAt!;
    await addFocusMinutes(5);
    expect(pushed[1]).toEqual({ mode: "focus", isRunning: true, endsAt: before + 5 * 60_000, remainingTime: 0 });
  });

  it("pushes only timer fields, never durations or flags", async () => {
    await startTimer();
    expect(Object.keys(pushed[0] as object).sort()).toEqual(["endsAt", "isRunning", "mode", "remainingTime"]);
  });
});
