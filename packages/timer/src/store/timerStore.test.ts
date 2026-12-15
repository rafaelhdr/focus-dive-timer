import { afterEach, describe, expect, it, vi } from "vitest";
import { useTimerStore } from "./timerStore";

const initial = useTimerStore.getState();

afterEach(() => {
  useTimerStore.setState(initial, true);
  vi.useRealTimers();
});

describe("timerStore with a nullable remainingTime", () => {
  it("setFromServer stores null remainingTime and only the timer fields", () => {
    useTimerStore.getState().setFromServer({
      mode: "break",
      isRunning: false,
      endsAt: null,
      remainingTime: null,
    });

    const s = useTimerStore.getState();
    expect(s.mode).toBe("break");
    expect(s.remainingTime).toBeNull();
    expect(s.focusDuration).toBe(initial.focusDuration);
  });

  it("start() with a null remainingTime falls back to the mode's full duration", () => {
    vi.useFakeTimers();
    vi.setSystemTime(1_000_000);

    useTimerStore.getState().setFromServer({
      mode: "break",
      isRunning: false,
      endsAt: null,
      remainingTime: null,
    });
    useTimerStore.getState().start();

    const s = useTimerStore.getState();
    expect(s.isRunning).toBe(true);
    // start() rounds up to the next whole second
    expect(s.endsAt).toBe(1_001_000 + s.breakDuration);
  });
});
