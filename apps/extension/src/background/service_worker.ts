import { formatRemainingTime, timerEvents } from "@focusdive/timer";
import { clearBadge, setBadge } from "../libs/badge";
import { clearAlarm, createAlarm } from "../browser/alarms";
import { getState } from "./state";
import { claimFinish } from "./commands";
import { resumeAction } from "./schedule";
import { advanceAfterSessionEnd } from "./listeners/timerFinished";

// Fires at endsAt and wakes a terminated service worker / unloaded event page.
export const FINISH_ALARM = "focusdive:timer-finish";
// Wakes the background every minute so the (minute-resolution) badge keeps
// updating even after the browser has stopped the worker.
export const BADGE_ALARM = "focusdive:badge-refresh";

// Per-second badge updates while the background happens to be alive. Never
// relied on for completion: it dies with the worker.
let intervalId: ReturnType<typeof setInterval> | null = null;

function stopInterval() {
  if (intervalId !== null) {
    clearInterval(intervalId);
    intervalId = null;
  }
}

async function stopCountdown() {
  stopInterval();
  await Promise.all([clearAlarm(FINISH_ALARM), clearAlarm(BADGE_ALARM), clearBadge()]);
}

// Reconciles badge, alarms and finish handling with the current state. Safe to
// call any number of times (popup sync, alarm wake, interval tick, startup).
export async function tick(): Promise<void> {
  const s = getState();
  const action = resumeAction(s, Date.now());

  if (action === "countdown" && s.endsAt) {
    const text = formatRemainingTime({
      isRunning: true,
      endsAt: s.endsAt,
      remainingTime: 0,
      format: "badge",
    });
    await setBadge(text ?? "", s.mode);
    return;
  }

  await stopCountdown();
  // A newer session may have armed its alarms while ours were being cleared
  // (popup sync or auto-restart racing this tick): re-arm from current state.
  if (getState().endsAt !== s.endsAt) {
    await startCountdown();
    return;
  }
  if (!s.endsAt) return;

  if (action === "finish") {
    if (await claimFinish(s.endsAt)) {
      timerEvents.emit("timer_finished", { mode: s.mode, endsAt: s.endsAt });
    }
  } else if (action === "expire") {
    // Noticed long after it ended: advance and push silently (no alarm, no autostart).
    if (await claimFinish(s.endsAt)) {
      await advanceAfterSessionEnd({ mode: s.mode, endsAt: s.endsAt }, { stale: true });
    }
  }
}

export async function startCountdown(): Promise<void> {
  const { endsAt } = getState();
  if (resumeAction(getState(), Date.now()) !== "countdown" || !endsAt) {
    await tick();
    return;
  }

  // Re-creating an alarm with the same name replaces it.
  await Promise.all([
    createAlarm(FINISH_ALARM, { when: endsAt }),
    createAlarm(BADGE_ALARM, { periodInMinutes: 1 }),
  ]);

  stopInterval();
  intervalId = setInterval(() => void tick(), 1000);
  await tick();
}
