import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const pushed = vi.hoisted(() => [] as unknown[]);
vi.mock("../realtime/sync", () => ({ pushTimerToServer: (d: unknown) => pushed.push(d) }));

import { ADVANCE_PUSH_JITTER_MS, advanceAfterFinish } from "./index";
import { FINISH_GRACE_MS, useTimerStore } from "../store/timerStore";
import { timerEvents } from "../events/timerEvents";

const initial = useTimerStore.getState();
const NOW = 1_700_000_000_000;
const ENDED = { mode: "focus" as const, endsAt: NOW - 200 };

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
  pushed.length = 0;
});

afterEach(() => {
  useTimerStore.setState(initial, true);
  vi.useRealTimers();
});

describe("advanceAfterFinish", () => {
  it("auto-starts the next session anchored at the finished endsAt and pushes it once", async () => {
    advanceAfterFinish(ENDED, { autostart: true });

    const { breakDuration } = useTimerStore.getState();
    const expected = { mode: "break", isRunning: true, endsAt: ENDED.endsAt + breakDuration, remainingTime: 0 };
    expect(useTimerStore.getState()).toMatchObject(expected);
    expect(pushed).toEqual([]); // waits for the jitter

    await vi.advanceTimersByTimeAsync(ADVANCE_PUSH_JITTER_MS);
    expect(pushed).toEqual([expected]);
  });

  it("gives every client the same endsAt, whenever it noticed the finish", () => {
    advanceAfterFinish(ENDED, { autostart: true, push: false });
    const first = useTimerStore.getState().endsAt;

    useTimerStore.setState(initial, true);
    vi.setSystemTime(NOW + 900); // a slower tab
    advanceAfterFinish(ENDED, { autostart: true, push: false });
    expect(useTimerStore.getState().endsAt).toBe(first);
  });

  it("skips the push when another client's advance arrives first", async () => {
    advanceAfterFinish(ENDED, { autostart: true });
    const other = { mode: "break" as const, isRunning: true, endsAt: ENDED.endsAt + 300_000, remainingTime: 0 };
    useTimerStore.getState().setFromServer(other);

    await vi.advanceTimersByTimeAsync(ADVANCE_PUSH_JITTER_MS);
    expect(pushed).toEqual([]);
    expect(useTimerStore.getState()).toMatchObject(other);
  });

  it("re-applies the advance when a get_timer reply echoes the finished session", async () => {
    advanceAfterFinish(ENDED, { autostart: false });
    const next = { mode: "break", isRunning: false, endsAt: null, remainingTime: useTimerStore.getState().breakDuration };
    useTimerStore.getState().setFromServer({ ...ENDED, isRunning: true, remainingTime: 0 });

    await vi.advanceTimersByTimeAsync(ADVANCE_PUSH_JITTER_MS);
    expect(pushed).toEqual([next]);
    expect(useTimerStore.getState()).toMatchObject(next);
  });

  it("does not override a user action made during the jitter", async () => {
    advanceAfterFinish(ENDED, { autostart: true });
    useTimerStore.getState().pause();

    await vi.advanceTimersByTimeAsync(ADVANCE_PUSH_JITTER_MS);
    expect(pushed).toEqual([]);
  });

  it("without autostart switches mode, stays paused at full duration, and pushes", async () => {
    advanceAfterFinish(ENDED, { autostart: false });
    const s = useTimerStore.getState();
    expect(s).toMatchObject({ mode: "break", isRunning: false, endsAt: null, remainingTime: s.breakDuration });

    await vi.advanceTimersByTimeAsync(ADVANCE_PUSH_JITTER_MS);
    expect(pushed).toHaveLength(1);
  });

  it("never pushes with push: false", async () => {
    advanceAfterFinish(ENDED, { autostart: true, push: false });
    await vi.advanceTimersByTimeAsync(ADVANCE_PUSH_JITTER_MS);
    expect(pushed).toEqual([]);
  });
});

describe("finish()", () => {
  function finishWith(endsAt: number) {
    const events: string[] = [];
    const onFinished = () => events.push("finished");
    const onExpired = () => events.push("expired");
    timerEvents.on("timer_finished", onFinished);
    timerEvents.on("timer_expired", onExpired);
    useTimerStore.getState().setFromServer({ mode: "focus", isRunning: true, endsAt, remainingTime: 0 });
    useTimerStore.getState().finish({ expectedMode: "focus" });
    timerEvents.off("timer_finished", onFinished);
    timerEvents.off("timer_expired", onExpired);
    return events;
  }

  it("emits timer_finished for a session that just ended", () => {
    expect(finishWith(NOW - 1_000)).toEqual(["finished"]);
  });

  it("emits timer_expired (no alarm) for a stale running state found on load", () => {
    expect(finishWith(NOW - FINISH_GRACE_MS - 1)).toEqual(["expired"]);
  });
});
