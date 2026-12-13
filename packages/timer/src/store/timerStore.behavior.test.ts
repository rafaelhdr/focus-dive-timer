import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@focusdive/config", () => ({ isDebug: false }));

import { useTimerStore } from "./timerStore";

const MIN = 60_000;
const initial = useTimerStore.getState();
const store = () => useTimerStore.getState();

// 12:00:00.250 — start() rounds endsAt up to the next whole second (…:01.000).
const NOW = Date.UTC(2026, 0, 1, 12, 0, 0, 250);
const NEXT_SECOND = NOW + 750;

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
});

afterEach(() => {
  useTimerStore.setState(initial, true);
  vi.useRealTimers();
});

describe("initial state", () => {
  it("is a stopped 25 min focus session with 5 min breaks and autostart on", () => {
    expect(store()).toMatchObject({
      mode: "focus",
      isRunning: false,
      endsAt: null,
      remainingTime: 25 * MIN,
      focusDuration: 25 * MIN,
      breakDuration: 5 * MIN,
      autostartFocus: true,
      autostartBreak: true,
    });
  });
});

describe("start / pause / resume", () => {
  it("start() runs the full duration, aligned to the next whole second", () => {
    store().start();
    expect(store()).toMatchObject({ isRunning: true, endsAt: NEXT_SECOND + 25 * MIN, remainingTime: 0 });
  });

  it("pause() keeps the remaining time and clears endsAt", () => {
    store().start();
    vi.advanceTimersByTime(10 * MIN);
    store().pause();

    expect(store()).toMatchObject({ isRunning: false, endsAt: null, remainingTime: 15 * MIN + 750 });
  });

  it("start() after pause() resumes from the remaining time", () => {
    store().start();
    vi.advanceTimersByTime(10 * MIN);
    store().pause();
    const remaining = store().remainingTime!;

    vi.advanceTimersByTime(3 * MIN); // paused time does not count
    store().start();
    const now = Date.now();
    const nextSecond = now + (1000 - (now % 1000));
    expect(store().endsAt).toBe(nextSecond + remaining);
  });

  it("pause() after endsAt has passed keeps zero, never a negative remaining time", () => {
    store().start();
    vi.advanceTimersByTime(30 * MIN);
    store().pause();
    expect(store().remainingTime).toBe(0);
  });

  it("start() resumes a session paused on another device (server remainingTime)", () => {
    store().setFromServer({ mode: "break", isRunning: false, endsAt: null, remainingTime: 2 * MIN });
    store().start();
    expect(store()).toMatchObject({ mode: "break", isRunning: true, endsAt: NEXT_SECOND + 2 * MIN });
  });

  it("pause() is a no-op when the timer is not running", () => {
    const before = store();
    store().pause();
    expect(store()).toBe(before);
  });
});

describe("reset / setMode", () => {
  it("reset() stops and restores the full duration of the current mode", () => {
    store().start();
    store().reset();
    expect(store()).toMatchObject({ mode: "focus", isRunning: false, endsAt: null, remainingTime: 25 * MIN });
  });

  it("setMode() switches mode and resets to that mode's duration", () => {
    store().start();
    store().setMode("break");
    expect(store()).toMatchObject({ mode: "break", isRunning: false, endsAt: null, remainingTime: 5 * MIN });

    store().start();
    expect(store().endsAt).toBe(NEXT_SECOND + 5 * MIN);
  });
});

describe("durations and config", () => {
  it("changing a duration while stopped resets the displayed time", () => {
    store().setFocusDuration(40);
    expect(store()).toMatchObject({ focusDuration: 40 * MIN, remainingTime: 40 * MIN });

    store().setMode("break");
    store().setBreakDuration(10);
    expect(store()).toMatchObject({ breakDuration: 10 * MIN, remainingTime: 10 * MIN });
  });

  it("changing a duration while running does not touch the running session", () => {
    store().start();
    const { endsAt } = store();
    store().setFocusDuration(50);
    expect(store()).toMatchObject({ focusDuration: 50 * MIN, isRunning: true, endsAt });
  });

  it("applyConfig() sets durations and autostart flags", () => {
    store().applyConfig({ focusMinutes: 30, breakMinutes: 10, autostartFocus: false, autostartBreak: false });
    expect(store()).toMatchObject({
      focusDuration: 30 * MIN,
      breakDuration: 10 * MIN,
      autostartFocus: false,
      autostartBreak: false,
      remainingTime: 30 * MIN,
    });
  });
});

describe("addFocusMinutes", () => {
  it("extends a running focus session", () => {
    store().start();
    const { endsAt } = store();
    store().addFocusMinutes(5);
    expect(store()).toMatchObject({ isRunning: true, endsAt: endsAt! + 5 * MIN });
  });

  it("starts a paused focus session with its remaining time plus the extra minutes", () => {
    store().start();
    vi.advanceTimersByTime(20 * MIN);
    store().pause();
    const remaining = store().remainingTime!;
    store().addFocusMinutes(5);

    const now = Date.now();
    const nextSecond = now + (1000 - (now % 1000));
    expect(store()).toMatchObject({ mode: "focus", isRunning: true, endsAt: nextSecond + remaining + 5 * MIN });
  });

  it("during a break switches to a running focus session of just the extra minutes", () => {
    store().setMode("break");
    store().start();
    store().addFocusMinutes(5);
    expect(store()).toMatchObject({ mode: "focus", isRunning: true, endsAt: NEXT_SECOND + 5 * MIN, remainingTime: 0 });
  });
});

describe("setFromServer", () => {
  it("replaces the timer fields and leaves durations and flags alone", () => {
    store().applyConfig({ focusMinutes: 30, breakMinutes: 10, autostartFocus: false, autostartBreak: true });
    store().setFromServer({ mode: "break", isRunning: true, endsAt: NOW + 4 * MIN, remainingTime: 0 });

    expect(store()).toMatchObject({
      mode: "break",
      isRunning: true,
      endsAt: NOW + 4 * MIN,
      remainingTime: 0,
      focusDuration: 30 * MIN,
      breakDuration: 10 * MIN,
      autostartFocus: false,
    });
  });
});
