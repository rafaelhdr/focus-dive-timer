import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { STALE_FINISH_MS, resumeAction } from "./schedule";

const store = new Map<string, unknown>();
const emitted: unknown[] = [];
const pushed: unknown[] = [];
const alarms = new Map<string, unknown>();

vi.mock("@focusdive/storage", () => ({
  getJSON: async (key: string) => (store.has(key) ? structuredClone(store.get(key)) : null),
  setJSON: async (key: string, value: unknown) => void store.set(key, structuredClone(value)),
  remove: async (key: string) => void store.delete(key),
}));

vi.mock("@focusdive/timer", () => ({
  timerEvents: { emit: (_: string, payload: unknown) => emitted.push(payload), on: vi.fn() },
  updateTimer: async (next: unknown) => void pushed.push(next),
  formatRemainingTime: ({ endsAt }: { endsAt: number }) =>
    String(Math.floor((endsAt - Date.now()) / 60_000)),
}));

vi.mock("../libs/badge", () => ({ setBadge: vi.fn(), clearBadge: vi.fn() }));
vi.mock("../browser", () => ({ playAlarm: vi.fn() }));

// Runs once inside the next clearAlarm, before the clear takes effect.
let beforeClear: (() => Promise<void>) | null = null;

vi.mock("../browser/alarms", () => ({
  createAlarm: async (name: string, info: unknown) => void alarms.set(name, info),
  clearAlarm: async (name: string) => {
    const hook = beforeClear;
    beforeClear = null;
    await hook?.();
    alarms.delete(name);
  },
}));

const NOW = 1_700_000_000_000;
const KEY = "timer_state_v1";

async function restartWorker() {
  vi.resetModules();
  const timer = await import("./timer");
  const sw = await import("./service_worker");
  return { ...timer, ...sw };
}

describe("resumeAction", () => {
  it.each([
    [{ endsAt: null, lastFinishedEndsAt: null }, NOW, "idle"],
    [{ endsAt: NOW + 1, lastFinishedEndsAt: null }, NOW, "countdown"],
    [{ endsAt: NOW - 1, lastFinishedEndsAt: null }, NOW, "finish"],
    [{ endsAt: NOW - 1, lastFinishedEndsAt: NOW - 1 }, NOW, "idle"],
    [{ endsAt: NOW - STALE_FINISH_MS - 1, lastFinishedEndsAt: null }, NOW, "expire"],
  ] as const)("%o at now -> %s", (s, now, expected) => {
    expect(resumeAction(s, now)).toBe(expected);
  });
});

describe("background countdown across restarts", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(NOW);
    store.clear();
    alarms.clear();
    emitted.length = 0;
    beforeClear = null;
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("re-arms the finish alarm from storage after the worker restarts", async () => {
    store.set(KEY, { endsAt: NOW + 10 * 60_000, mode: "focus", isRunning: true });

    const w = await restartWorker();
    await w.syncBackgroundFromState();

    expect(alarms.get(w.FINISH_ALARM)).toEqual({ when: NOW + 10 * 60_000 });
    expect(alarms.get(w.BADGE_ALARM)).toEqual({ periodInMinutes: 1 });
    expect(emitted).toEqual([]);
  });

  it("finishes once when woken by the alarm after the worker was terminated", async () => {
    const endsAt = NOW + 60_000;
    store.set(KEY, { endsAt, mode: "break", isRunning: true });

    // Worker was killed; the browser wakes a new one when the alarm fires.
    vi.setSystemTime(endsAt + 1_000);
    const w = await restartWorker();
    await Promise.all([w.syncBackgroundFromState(), w.syncBackgroundFromState()]);

    expect(emitted).toEqual([{ mode: "break", endsAt }]);
    expect(alarms.size).toBe(0);
    expect(store.get(KEY)).toMatchObject({ lastFinishedEndsAt: endsAt });

    // A later restart must not replay the same finish.
    const again = await restartWorker();
    await again.syncBackgroundFromState();
    expect(emitted).toHaveLength(1);
  });

  it("finishes from the per-second tick while the worker stays alive", async () => {
    const endsAt = NOW + 3_000;
    store.set(KEY, { endsAt, mode: "focus", isRunning: true });

    const w = await restartWorker();
    await w.syncBackgroundFromState();
    await vi.advanceTimersByTimeAsync(4_000);

    expect(emitted).toEqual([{ mode: "focus", endsAt }]);
  });

  it("records a long-missed finish silently and still pushes the advance", async () => {
    const endsAt = NOW - STALE_FINISH_MS - 60_000;
    // autostartBreak on: a stale finish must still not auto-start the break.
    store.set(KEY, { endsAt, mode: "focus", isRunning: true, autostartBreak: true });
    pushed.length = 0;

    const w = await restartWorker();
    await w.syncBackgroundFromState();

    const silentNext = { mode: "break", isRunning: false, endsAt: null, remainingTime: 5 * 60_000 };
    expect(emitted).toEqual([]); // no timer_finished: no alarm
    expect(store.get(KEY)).toMatchObject({ lastFinishedEndsAt: endsAt, ...silentNext });
    // Without this push the server keeps the long-finished session "running".
    expect(pushed).toEqual([silentNext]);
  });

  it("does not drop a newer session's alarm when it is armed during a finish", async () => {
    const endsAt = NOW - 1_000;
    const next = NOW + 5 * 60_000;
    store.set(KEY, { endsAt, mode: "focus", isRunning: true });

    const w = await restartWorker();
    const { setState } = await import("./state");
    // Popup sync for a new session lands while the old session's alarms are cleared.
    beforeClear = async () => {
      await setState({ endsAt: next, mode: "break" });
      await w.startCountdown();
    };
    await w.syncBackgroundFromState();

    expect(alarms.get(w.FINISH_ALARM)).toEqual({ when: next });
    expect(emitted).toEqual([]);
  });
});
