import type { TimerData, TimerMode } from "../types";
import { useTimerStore } from "../store/timerStore";
import { pushTimerToServer } from "../realtime/sync";

export async function startTimer() {
  useTimerStore.getState().start();

  const { endsAt, remainingTime, mode, isRunning } = useTimerStore.getState();
  pushTimerToServer({ endsAt, remainingTime, mode, isRunning });
}

export async function pauseTimer() {
  useTimerStore.getState().pause();

  const { endsAt, remainingTime, mode, isRunning } = useTimerStore.getState();
  pushTimerToServer({ endsAt, remainingTime, mode, isRunning });
}

export async function resetTimer() {
  useTimerStore.getState().reset();

  const { endsAt, remainingTime, mode, isRunning } = useTimerStore.getState();
  pushTimerToServer({ endsAt, remainingTime, mode, isRunning });
}

export async function addFocusMinutes(minutes: number) {
  useTimerStore.getState().addFocusMinutes(minutes);

  const { endsAt, remainingTime, mode, isRunning } = useTimerStore.getState();
  pushTimerToServer({ endsAt, remainingTime, mode, isRunning });
}

export async function setTimerMode(mode: TimerMode) {
  useTimerStore.getState().setMode(mode);

  const { endsAt, remainingTime, isRunning } = useTimerStore.getState();
  pushTimerToServer({ endsAt, remainingTime, mode, isRunning });
}

// Every open client (web tabs, the extension) sees the same session end. Each
// applies the same advance locally, but only one should write it: each waits a
// random moment and skips the push if another client's advance already arrived.
export const ADVANCE_PUSH_JITTER_MS = 1_500;

type FinishedSession = { mode: TimerMode; endsAt: number };

/**
 * Moves to the next mode after `finished` ended, starting it if `autostart`.
 * The next session is anchored at the finished `endsAt` (not "now"), so every
 * client computes the same `endsAt` and a duplicate push changes nothing.
 * With `push: false` the advance stays local (another component owns the push).
 */
export function advanceAfterFinish(
  finished: FinishedSession,
  { autostart, push = true }: { autostart: boolean; push?: boolean },
): void {
  const store = useTimerStore;
  store.getState().setMode(finished.mode === "focus" ? "break" : "focus");

  if (autostart) {
    const ms = store.getState().remainingTime ?? 0;
    const endsAt = Math.max(finished.endsAt + ms, Date.now() + 1_000);
    store.setState({ isRunning: true, endsAt, remainingTime: 0 });
  }
  if (!push) return;

  const { endsAt, remainingTime, mode, isRunning } = store.getState();
  const next: TimerData = { endsAt, remainingTime, mode, isRunning };
  const advancedAt = Date.now();

  setTimeout(() => {
    const s = store.getState();
    const server = s.serverTimer;
    // Another client's advance (or any newer server state) already arrived.
    if (server && server.at >= advancedAt && server.data.endsAt !== finished.endsAt) return;
    // The server already holds this advance (it arrived just before our finish).
    if (server && sameTimer(server.data, next)) return;

    if (s.isRunning && s.endsAt === finished.endsAt) {
      // A server echo of the finished session (get_timer reply) reverted us.
      store.setState(next);
    } else if (!sameTimer(s, next)) {
      return; // the user acted meanwhile; that action was pushed already
    }
    pushTimerToServer(next);
  }, Math.random() * ADVANCE_PUSH_JITTER_MS);
}

function sameTimer(a: TimerData, b: TimerData): boolean {
  return (
    a.mode === b.mode &&
    a.endsAt === b.endsAt &&
    a.isRunning === b.isRunning &&
    a.remainingTime === b.remainingTime
  );
}
