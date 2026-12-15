import { TimerMode } from "@focusdive/timer";
import { getState, restoreState, setState, type TimerState } from "./state";
import { type TimerFields, type TimerSyncPayload } from "../types";

export async function applyTimerSync(synced: Partial<TimerSyncPayload>) {
  await restoreState();
  const patch: Partial<TimerState> = {
    focusBeepEnabled: synced.focusBeepEnabled ?? false,
    focusBeepVolume: synced.focusBeepVolume ?? 50,
    alarmSound: synced.alarmSound ?? "default",
    autostartFocus: synced.autostartFocus ?? false,
    autostartBreak: synced.autostartBreak ?? false,
    defaultFocusDuration: synced.defaultFocusDuration ?? 25,
    defaultBreakDuration: synced.defaultBreakDuration ?? 5,
  };
  // A running session that already ended here was advanced by this background;
  // the popup forwarding it (a stale server reply, e.g. after a failed push)
  // must not revert that advance.
  const alreadyFinished =
    synced.isRunning === true && synced.endsAt != null && synced.endsAt === getState().lastFinishedEndsAt;
  if ("endsAt" in synced && !alreadyFinished) {
    Object.assign(patch, {
      endsAt: synced.endsAt ?? null,
      mode: synced.mode ?? "focus",
      remainingTime: synced.remainingTime ?? null,
      isRunning: synced.isRunning ?? false,
    });
  }
  await setState(patch);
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

type FinishedSession = { mode: TimerMode; endsAt: number };

/**
 * The timer after `finished` ended: the other mode, auto-started if enabled.
 * Anchored at the finished endsAt (not "now"), the same rule as the web client
 * (#37), so every client that writes the advance writes the same state.
 */
export function nextAfterFinish(
  finished: FinishedSession,
  prefs: TimerSyncPayload,
  now: number,
): TimerFields {
  const mode: TimerMode = finished.mode === "focus" ? "break" : "focus";
  const minutes = mode === "break" ? prefs.defaultBreakDuration : prefs.defaultFocusDuration;
  const ms = minutes * 60_000;
  const autostart = mode === "break" ? prefs.autostartBreak : prefs.autostartFocus;

  if (!autostart) return { mode, isRunning: false, endsAt: null, remainingTime: ms };
  return { mode, isRunning: true, endsAt: Math.max(finished.endsAt + ms, now + 1_000), remainingTime: 0 };
}
