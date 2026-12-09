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

// Records that the session ending at `endsAt` has been handled. Returns false if
// it already was (e.g. both the countdown tick and the alarm noticed it).
export async function claimFinish(endsAt: number): Promise<boolean> {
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
