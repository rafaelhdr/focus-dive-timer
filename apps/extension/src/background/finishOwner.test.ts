import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { TimerSyncPayload } from "../types";

const store = new Map<string, unknown>();
const handlers = vi.hoisted(() => new Map<string, (e: unknown) => unknown>());
const updateTimer = vi.hoisted(() => vi.fn());
const playAlarm = vi.hoisted(() => vi.fn());

vi.mock("@focusdive/storage", () => ({
  getJSON: async (key: string) => (store.has(key) ? structuredClone(store.get(key)) : null),
  setJSON: async (key: string, value: unknown) => void store.set(key, structuredClone(value)),
  remove: async (key: string) => void store.delete(key),
}));
vi.mock("@focusdive/timer", () => ({
  timerEvents: { on: (name: string, cb: (e: unknown) => unknown) => handlers.set(name, cb) },
  updateTimer,
}));
vi.mock("../browser", () => ({ playAlarm }));
vi.mock("./timer", () => ({ syncBackgroundFromState: vi.fn() }));

import { applyTimerSync, nextAfterFinish } from "./commands";
import { getState, setState } from "./state";
import {
  PUSH_RETRY_DELAYS_MS,
  advanceAfterSessionEnd,
  registerTimerFinishedListener,
} from "./listeners/timerFinished";

const RETRY_TOTAL_MS = PUSH_RETRY_DELAYS_MS.reduce((a, b) => a + b, 0);

const NOW = 1_700_000_000_000;
const PREFS: TimerSyncPayload = {
  endsAt: null,
  mode: "focus",
  remainingTime: null,
  isRunning: false,
  focusBeepEnabled: true,
  focusBeepVolume: 40,
  alarmSound: "bell",
  autostartFocus: false,
  autostartBreak: true,
  defaultFocusDuration: 25,
  defaultBreakDuration: 5,
};

describe("nextAfterFinish", () => {
  it("auto-starts the break anchored at the finished endsAt", () => {
    expect(nextAfterFinish({ mode: "focus", endsAt: NOW - 500 }, PREFS, NOW)).toEqual({
      mode: "break",
      isRunning: true,
      endsAt: NOW - 500 + 5 * 60_000,
      remainingTime: 0,
    });
  });

  it("leaves focus paused at full duration when autostartFocus is off", () => {
    expect(nextAfterFinish({ mode: "break", endsAt: NOW }, PREFS, NOW)).toEqual({
      mode: "focus",
      isRunning: false,
      endsAt: null,
      remainingTime: 25 * 60_000,
    });
  });

  it("never starts a session that would already be over", () => {
    const next = nextAfterFinish({ mode: "focus", endsAt: NOW - 10 * 60_000 }, PREFS, NOW);
    expect(next.endsAt).toBe(NOW + 1_000);
  });
});

describe("background finish listener (single owner)", () => {
  beforeEach(async () => {
    vi.setSystemTime(NOW);
    store.clear();
    handlers.clear();
    updateTimer.mockReset().mockResolvedValue({});
    playAlarm.mockReset().mockResolvedValue(undefined);
    registerTimerFinishedListener();
  });

  const finish = (e: { mode: "focus" | "break"; endsAt: number }) => handlers.get("timer_finished")!(e);

  it("plays the alarm and pushes the anchored next session once", async () => {
    await setState({ ...PREFS, endsAt: NOW - 500, isRunning: true });
    await finish({ mode: "focus", endsAt: NOW - 500 });

    expect(playAlarm).toHaveBeenCalledWith("bell", { volume: 40 });
    const next = { mode: "break", isRunning: true, endsAt: NOW - 500 + 5 * 60_000, remainingTime: 0 };
    expect(updateTimer).toHaveBeenCalledTimes(1);
    expect(updateTimer).toHaveBeenCalledWith(next);
    expect(getState()).toMatchObject(next);
  });

  it("stays silent when focusBeepEnabled is off but still advances", async () => {
    await setState({ ...PREFS, focusBeepEnabled: false });
    await finish({ mode: "break", endsAt: NOW });

    expect(playAlarm).not.toHaveBeenCalled();
    expect(updateTimer).toHaveBeenCalledWith(expect.objectContaining({ mode: "focus", isRunning: false }));
  });

  describe("when the push fails", () => {
    beforeEach(() => void vi.useFakeTimers({ now: NOW }));
    afterEach(() => void vi.useRealTimers());

    it("retries with backoff, then gives up quietly; a failed alarm doesn't stop it", async () => {
      await setState(PREFS);
      playAlarm.mockRejectedValue(new Error("no audio"));
      updateTimer.mockRejectedValue(new Error("offline"));
      const warn = vi.spyOn(console, "warn").mockImplementation(() => {});

      const done = finish({ mode: "focus", endsAt: NOW });
      await vi.advanceTimersByTimeAsync(RETRY_TOTAL_MS);
      await expect(done).resolves.toBeUndefined();

      expect(updateTimer).toHaveBeenCalledTimes(PUSH_RETRY_DELAYS_MS.length + 1);
      expect(getState()).toMatchObject({ mode: "break", isRunning: true });
      warn.mockRestore();
    });

    it("does not block the caller while retrying (the expire path runs inside tick)", async () => {
      await setState(PREFS);
      updateTimer.mockRejectedValue(new Error("offline"));
      const warn = vi.spyOn(console, "warn").mockImplementation(() => {});

      await advanceAfterSessionEnd({ mode: "focus", endsAt: NOW - 10 * 60_000 }, { stale: true });

      expect(updateTimer).toHaveBeenCalledTimes(1); // retries are still pending
      expect(getState()).toMatchObject({ mode: "break", isRunning: false });
      await vi.advanceTimersByTimeAsync(RETRY_TOTAL_MS);
      expect(updateTimer).toHaveBeenCalledTimes(PUSH_RETRY_DELAYS_MS.length + 1);
      warn.mockRestore();
    });

    it("stops retrying once the advance is superseded", async () => {
      await setState(PREFS);
      updateTimer.mockRejectedValueOnce(new Error("offline"));

      const done = finish({ mode: "focus", endsAt: NOW });
      await vi.advanceTimersByTimeAsync(0);
      await setState({ mode: "focus", isRunning: false, endsAt: null }); // a user action
      await vi.advanceTimersByTimeAsync(RETRY_TOTAL_MS);
      await done;

      expect(updateTimer).toHaveBeenCalledTimes(1);
    });

    it("pushes on the next attempt once the network is back", async () => {
      await setState(PREFS);
      updateTimer.mockRejectedValueOnce(new Error("offline"));

      const done = finish({ mode: "focus", endsAt: NOW });
      await vi.advanceTimersByTimeAsync(PUSH_RETRY_DELAYS_MS[0]);
      await done;

      expect(updateTimer).toHaveBeenCalledTimes(2);
      expect(updateTimer).toHaveBeenLastCalledWith(expect.objectContaining({ mode: "break", isRunning: true }));
    });
  });
});

describe("applyTimerSync", () => {
  it("keeps the background's running timer when the popup sends preferences only", async () => {
    await setState({ endsAt: NOW + 60_000, isRunning: true, mode: "focus" });
    const { endsAt, mode, remainingTime, isRunning, ...prefsOnly } = PREFS;
    void endsAt; void mode; void remainingTime; void isRunning;

    await applyTimerSync({ ...prefsOnly, focusBeepEnabled: false });
    expect(getState()).toMatchObject({ endsAt: NOW + 60_000, isRunning: true, focusBeepEnabled: false });
  });

  it("ignores a forwarded session that this background already finished", async () => {
    const advanced = { mode: "break" as const, isRunning: true, endsAt: NOW + 300_000, remainingTime: 0 };
    await setState({ ...advanced, lastFinishedEndsAt: NOW - 1_000 });

    // The popup forwards a stale server reply (the push failed): the old session.
    await applyTimerSync({ ...PREFS, mode: "focus", isRunning: true, endsAt: NOW - 1_000, remainingTime: 0 });

    expect(getState()).toMatchObject(advanced);
  });

  it("applies timer fields when the popup sends them", async () => {
    await applyTimerSync({ ...PREFS, endsAt: null, isRunning: false });
    expect(getState()).toMatchObject({ endsAt: null, isRunning: false });
  });
});
