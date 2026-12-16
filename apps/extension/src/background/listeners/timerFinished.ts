import { timerEvents, type TimerMode, updateTimer } from "@focusdive/timer";
import { getState } from "../state";
import { restartTimerStore } from "../commands";
import { playAlarm } from "../../browser";
import { syncBackgroundFromState } from "../timer";
import { type TimerSyncPayload } from "../../types";

const restartTimer = async (preferences: TimerSyncPayload, mode: TimerMode) => {
  if (mode === "focus") {
    if (!preferences.autostartBreak) return;

    const { endsAt } = await restartTimerStore("break", preferences.defaultBreakDuration);
    await syncBackgroundFromState();
    updateTimer({ endsAt, mode: "break", isRunning: true, remainingTime: null });
    return;
  }

  if (mode === "break") {
    if (!preferences.autostartFocus) return;

    const { endsAt } = await restartTimerStore("focus", preferences.defaultFocusDuration);
    await syncBackgroundFromState();
    updateTimer({ endsAt, mode: "focus", isRunning: true, remainingTime: null });
    return;
  }
}

// Emitted by service_worker.tick() only after claimFinish() succeeded, so each
// session end is handled once even across worker restarts.
export function registerTimerFinishedListener() {
  timerEvents.on("timer_finished", async ({ mode }) => {
    const s = getState();

    await playAlarm(s.alarmSound, { volume: s.focusBeepVolume });
    await restartTimer(s, mode);
  });
}
