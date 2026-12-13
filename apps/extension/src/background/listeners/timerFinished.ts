import { timerEvents, updateTimer, type TimerMode } from "@focusdive/timer";
import { getState, setState } from "../state";
import { nextAfterFinish } from "../commands";
import { playAlarm } from "../../browser";
import { syncBackgroundFromState } from "../timer";
import type { TimerFields } from "../../types";

type FinishedSession = { mode: TimerMode; endsAt: number };

// Delays between attempts to push the next session (REST). Kept short: they only
// run while the background is alive.
export const PUSH_RETRY_DELAYS_MS = [2_000, 10_000, 30_000];

// The background is the extension's single owner of a session end: the popup
// only displays. Emitted by service_worker.tick() only after claimFinish()
// succeeded, so each session end is handled once, even across worker restarts.
export function registerTimerFinishedListener() {
  timerEvents.on("timer_finished", (finished) => advanceAfterSessionEnd(finished, { stale: false }));
}

/**
 * Plays the alarm (unless `stale`), moves to the next session and pushes it.
 * A stale end (noticed more than STALE_FINISH_MS late) is applied silently: no
 * alarm and no auto-start, the same policy as the web client's timer_expired
 * (#37). It is still pushed, so the server stops reporting the long-finished
 * session as running.
 */
export async function advanceAfterSessionEnd(
  finished: FinishedSession,
  { stale }: { stale: boolean },
): Promise<void> {
  const s = getState();

  if (!stale && s.focusBeepEnabled) {
    try {
      await playAlarm(s.alarmSound, { volume: s.focusBeepVolume });
    } catch (err) {
      console.warn("[background] alarm failed", err);
    }
  }

  const prefs = stale ? { ...s, autostartBreak: false, autostartFocus: false } : s;
  const next = nextAfterFinish(finished, prefs, Date.now());
  await setState(next);
  await syncBackgroundFromState();

  // REST PUT broadcasts timer_updated to every open client (web, popup).
  // Not awaited: the retries can take ~42 s and must not block the caller
  // (the service worker's tick on the expire path).
  void pushWithRetry(next).catch((err) => {
    console.warn("[background] could not push the next session", err);
  });
}

async function pushWithRetry(next: TimerFields): Promise<void> {
  for (let attempt = 0; ; attempt++) {
    try {
      await updateTimer(next);
      return;
    } catch (err) {
      const delay = PUSH_RETRY_DELAYS_MS[attempt];
      if (delay === undefined) {
        console.warn("[background] could not push the next session", err);
        return;
      }
      await new Promise((resolve) => setTimeout(resolve, delay));
      // Superseded meanwhile (user action, popup sync): don't overwrite it.
      if (!sameTimer(getState(), next)) return;
    }
  }
}

function sameTimer(a: TimerFields, b: TimerFields): boolean {
  return a.mode === b.mode && a.isRunning === b.isRunning && a.endsAt === b.endsAt;
}
