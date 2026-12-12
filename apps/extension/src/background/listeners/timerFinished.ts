import { timerEvents, updateTimer } from "@focusdive/timer";
import { getState, setState } from "../state";
import { nextAfterFinish } from "../commands";
import { playAlarm } from "../../browser";
import { syncBackgroundFromState } from "../timer";

// The background is the extension's single owner of a session end: the popup
// only displays. Emitted by service_worker.tick() only after claimFinish()
// succeeded, so each session end is handled once, even across worker restarts.
export function registerTimerFinishedListener() {
  timerEvents.on("timer_finished", async (finished) => {
    const s = getState();

    if (s.focusBeepEnabled) {
      try {
        await playAlarm(s.alarmSound, { volume: s.focusBeepVolume });
      } catch (err) {
        console.warn("[background] alarm failed", err);
      }
    }

    const next = nextAfterFinish(finished, s, Date.now());
    await setState(next);
    await syncBackgroundFromState();

    // REST PUT broadcasts timer_updated to every open client (web, popup).
    try {
      await updateTimer(next);
    } catch (err) {
      console.warn("[background] could not push the next session", err);
    }
  });
}
