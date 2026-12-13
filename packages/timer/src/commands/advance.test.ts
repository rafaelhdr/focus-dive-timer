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

describe("an advance from another client before our own timeout fired", () => {
  const RUNNING_FOCUS = { mode: "focus" as const, isRunning: true, remainingTime: 0 };

  function collect() {
    const events: Array<[string, unknown]> = [];
    const onFinished = (e: unknown) => events.push(["finished", e]);
    const onExpired = (e: unknown) => events.push(["expired", e]);
    timerEvents.on("timer_finished", onFinished);
    timerEvents.on("timer_expired", onExpired);
    const stop = () => {
      timerEvents.off("timer_finished", onFinished);
      timerEvents.off("timer_expired", onExpired);
    };
    return { events, stop };
  }

  it("still emits timer_finished (alarm) once, and keeps the server's advance", async () => {
    const E = NOW + 1_000; // our timeout would fire in 1 s (skewed clock)
    useTimerStore.getState().setFromServer({ ...RUNNING_FOCUS, endsAt: E });
    const advance = { mode: "break" as const, isRunning: true, endsAt: E + 300_000, remainingTime: 0 };
    const { events, stop } = collect();
    const advanceOnFinish = (e: { mode: "focus" | "break"; endsAt: number }) =>
      advanceAfterFinish(e, { autostart: true });
    timerEvents.on("timer_finished", advanceOnFinish);

    useTimerStore.getState().setFromServer(advance);
    useTimerStore.getState().finish({ expectedMode: "focus" }); // a late local timeout: no-op
    useTimerStore.getState().setFromServer(advance); // a duplicate broadcast: no second alarm
    await vi.advanceTimersByTimeAsync(ADVANCE_PUSH_JITTER_MS);
    stop();
    timerEvents.off("timer_finished", advanceOnFinish);

    expect(events).toEqual([["finished", { mode: "focus", endsAt: E }]]);
    expect(useTimerStore.getState()).toMatchObject(advance);
    expect(pushed).toEqual([]); // the other client already wrote it
  });

  it("does not push an advance the server already holds, even if the clock ticks", async () => {
    const E = NOW + 1_000;
    useTimerStore.getState().setFromServer({ ...RUNNING_FOCUS, endsAt: E });
    const advance = { mode: "break" as const, isRunning: true, endsAt: E + 300_000, remainingTime: 0 };
    const advanceOnFinish = (e: { mode: "focus" | "break"; endsAt: number }) => {
      vi.setSystemTime(Date.now() + 5); // the finish listener runs a few ms later
      advanceAfterFinish(e, { autostart: true });
    };
    timerEvents.on("timer_finished", advanceOnFinish);

    useTimerStore.getState().setFromServer(advance);
    await vi.advanceTimersByTimeAsync(ADVANCE_PUSH_JITTER_MS);
    timerEvents.off("timer_finished", advanceOnFinish);

    expect(useTimerStore.getState()).toMatchObject(advance);
    expect(pushed).toEqual([]);
  });

  it("does not fire for a session that ends later, or after a local finish", () => {
    const { events, stop } = collect();
    useTimerStore.getState().setFromServer({ ...RUNNING_FOCUS, endsAt: NOW + 60_000 });
    useTimerStore.getState().setFromServer({ mode: "break", isRunning: false, endsAt: null, remainingTime: null });
    expect(events).toEqual([]); // a user switching modes elsewhere, not a finish

    useTimerStore.getState().setFromServer({ ...RUNNING_FOCUS, endsAt: NOW - 100 });
    useTimerStore.getState().finish({ expectedMode: "focus" }); // finished locally first
    useTimerStore.getState().setFromServer({ mode: "break", isRunning: true, endsAt: NOW + 300_000, remainingTime: 0 });
    stop();

    expect(events.map(([name]) => name)).toEqual(["finished"]); // only the local finish
  });
});
