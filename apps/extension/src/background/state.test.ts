import { beforeEach, describe, expect, it, vi } from "vitest";

const store = new Map<string, unknown>();
let failReads = false;

vi.mock("@focusdive/storage", () => ({
  getJSON: vi.fn(async (key: string) => {
    if (failReads) throw new Error("storage unavailable");
    return store.has(key) ? structuredClone(store.get(key)) : null;
  }),
  setJSON: vi.fn(async (key: string, value: unknown) => {
    store.set(key, structuredClone(value));
  }),
  remove: vi.fn(async (key: string) => {
    store.delete(key);
  }),
}));

// Each import is a fresh background lifetime (a restarted service worker).
async function freshWorker() {
  vi.resetModules();
  const state = await import("./state");
  const commands = await import("./commands");
  return { ...state, ...commands };
}

const KEY = "timer_state_v1";

describe("background state persistence", () => {
  beforeEach(() => {
    store.clear();
    failReads = false;
  });

  it("restores the persisted state after a restart", async () => {
    const first = await freshWorker();
    await first.setState({ endsAt: 123_000, mode: "break", isRunning: true });

    const second = await freshWorker();
    const restored = await second.restoreState();
    expect(restored).toMatchObject({ endsAt: 123_000, mode: "break", isRunning: true });
  });

  it("does not clobber stored state when the first write happens before restore", async () => {
    store.set(KEY, { endsAt: 999, mode: "focus", isRunning: true, autostartBreak: true });

    const w = await freshWorker();
    await w.setState({ lastFinishedEndsAt: 1 });

    expect(store.get(KEY)).toMatchObject({
      endsAt: 999,
      isRunning: true,
      autostartBreak: true,
      lastFinishedEndsAt: 1,
    });
  });

  it("normalizes junk and partial stored data to defaults", async () => {
    store.set(KEY, { endsAt: "soon", mode: "nap", focusBeepVolume: 70, extra: 1 });

    const w = await freshWorker();
    const s = await w.restoreState();
    expect(s).toEqual({ ...w.INITIAL_STATE, focusBeepVolume: 70 });
  });

  it("falls back to defaults when storage cannot be read", async () => {
    failReads = true;
    const w = await freshWorker();
    expect(await w.restoreState()).toEqual(w.INITIAL_STATE);
  });

  it("never persists defaults over stored state after a failed read, and retries", async () => {
    const stored = { endsAt: 999, mode: "break", isRunning: true, autostartBreak: true };
    store.set(KEY, stored);
    failReads = true;

    const w = await freshWorker();
    await w.setState({ focusBeepVolume: 70 });
    expect(store.get(KEY)).toEqual(stored); // untouched

    failReads = false;
    const s = await w.restoreState();
    expect(s).toMatchObject({ endsAt: 999, mode: "break", autostartBreak: true, focusBeepVolume: 70 });

    await w.setState({ lastFinishedEndsAt: 1 });
    expect(store.get(KEY)).toMatchObject({ endsAt: 999, focusBeepVolume: 70, lastFinishedEndsAt: 1 });
  });

  it("claims each finish exactly once, even concurrently and across restarts", async () => {
    const w = await freshWorker();
    const results = await Promise.all([w.claimFinish(500), w.claimFinish(500)]);
    expect(results.sort()).toEqual([false, true]);

    const after = await freshWorker();
    expect(await after.claimFinish(500)).toBe(false);
    expect(await after.claimFinish(600)).toBe(true);
  });

  it("claims a finish once even while storage reads keep failing", async () => {
    failReads = true;
    const w = await freshWorker();
    const results = await Promise.all([w.claimFinish(700), w.claimFinish(700), w.claimFinish(700)]);
    expect(results.filter(Boolean)).toHaveLength(1);
  });
});
