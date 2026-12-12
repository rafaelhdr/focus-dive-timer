import { TimerMode } from "@focusdive/timer";
import { getState, restoreState, setState } from "./state";
import { type TimerSyncPayload } from "../types";

export async function applyTimerSync(synced: TimerSyncPayload) {
  await setState({
    endsAt: synced.endsAt ?? null,
    mode: synced.mode ?? "focus",
    remainingTime: synced.remainingTime ?? null,
    isRunning: synced.isRunning ?? false,
    focusBeepEnabled: synced.focusBeepEnabled ?? false,
    focusBeepVolume: synced.focusBeepVolume ?? 50,
    alarmSound: synced.alarmSound ?? "default",
    autostartFocus: synced.autostartFocus ?? false,
    autostartBreak: synced.autostartBreak ?? false,
    defaultFocusDuration: synced.defaultFocusDuration ?? 25,
    defaultBreakDuration: synced.defaultBreakDuration ?? 5,
  });
}

// endsAt values claimed during this background lifetime. Checked and set before
// any await, so claims stay atomic even while storage reads keep failing (then
// setState retries the read and yields before assigning).
const claimed = new Set<number>();

// Records that the session ending at `endsAt` has been handled. Returns false if
// it already was (e.g. both the countdown tick and the alarm noticed it).
export async function claimFinish(endsAt: number): Promise<boolean> {
  if (claimed.has(endsAt)) return false;
  claimed.add(endsAt);
  await restoreState();
  if (getState().lastFinishedEndsAt === endsAt) return false;
  await setState({ lastFinishedEndsAt: endsAt });
  return true;
}

export async function restartTimerStore(nextMode: TimerMode, durationMinutes: number) {
  const now = Date.now();
  const endsAt = now + durationMinutes * 60_000;

  await setState({
    mode: nextMode,
    endsAt,
    remainingTime: null,
    isRunning: true,
  });

  return {
    endsAt,
  }
}
