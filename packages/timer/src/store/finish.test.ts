import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@focusdive/config", () => ({ isDebug: false }));

import { useTimerStore } from "./timerStore";
import { timerEvents } from "../events/timerEvents";

const initial = useTimerStore.getState();
const store = () => useTimerStore.getState();
const NOW = Date.UTC(2026, 0, 1, 12, 0, 0, 0);

let finished: Array<{ mode: string; endsAt: number }> = [];
const onFinished = (e: { mode: string; endsAt: number }) => finished.push(e);

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
  finished = [];
  timerEvents.on("timer_finished", onFinished);
});

afterEach(() => {
  timerEvents.off("timer_finished", onFinished);
  useTimerStore.setState(initial, true);
  vi.useRealTimers();
});

// A session that ended a moment ago (well inside any grace period).
function endedJustNow(mode: "focus" | "break" = "focus") {
  const endsAt = NOW - 500;
  store().setFromServer({ mode, isRunning: true, endsAt, remainingTime: 0 });
  return endsAt;
}

describe("finish()", () => {
  it("stops the timer and emits timer_finished with the mode and endsAt", () => {
    const endsAt = endedJustNow("break");
    store().finish({ expectedMode: "break" });

    expect(store()).toMatchObject({ isRunning: false, endsAt: null, remainingTime: 0 });
    expect(store().finishedAt).toBe(NOW);
    expect(finished).toEqual([{ mode: "break", endsAt }]);
  });

  it("emits once even if called repeatedly for the same session", () => {
    endedJustNow();
    store().finish({ expectedMode: "focus" });
    store().finish({ expectedMode: "focus" });
    expect(finished).toHaveLength(1);
  });

  it("ignores a finish scheduled for a mode the user already switched away from", () => {
    endedJustNow("focus");
    store().setFromServer({ mode: "break", isRunning: true, endsAt: NOW - 500, remainingTime: 0 });
    store().finish({ expectedMode: "focus" });

    expect(finished).toEqual([]);
    expect(store().isRunning).toBe(true);
  });

  it("does nothing when the timer is paused or stopped", () => {
    store().setFromServer({ mode: "focus", isRunning: false, endsAt: null, remainingTime: 60_000 });
    store().finish({ expectedMode: "focus" });
    expect(finished).toEqual([]);
    expect(store().remainingTime).toBe(60_000);
  });

  it("finishes the next session too once it was started", () => {
    endedJustNow("focus");
    store().finish({ expectedMode: "focus" });

    store().setMode("break");
    store().start();
    const { endsAt } = store();
    vi.setSystemTime(endsAt! + 100);
    store().finish({ expectedMode: "break" });

    expect(finished.map((e) => e.mode)).toEqual(["focus", "break"]);
    expect(finished[1].endsAt).toBe(endsAt);
  });
});
