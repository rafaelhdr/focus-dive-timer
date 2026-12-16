import type { TimerSyncMessage } from "../types";
import { syncBackgroundFromState } from "./timer";
import { applyTimerSync } from "./commands";
import { registerTimerFinishedListener } from "./listeners/timerFinished";
import { onMessage } from "../browser";
import { onAlarm } from "../browser/alarms";
import { BADGE_ALARM, FINISH_ALARM } from "./service_worker";

function isTimerSyncMessage(message: unknown): message is TimerSyncMessage {
  if (!message || typeof message !== "object") return false;

  const m = message as Record<string, unknown>;
  return m.type === "TIMER/SYNC_BACKGROUND";
}

// All listeners are registered synchronously at top level: MV3 / event pages
// only deliver the event that woke the background to listeners added in the
// first turn of the script.
onMessage(async (message: unknown) => {
  if (!isTimerSyncMessage(message)) return;

  await applyTimerSync(message);
  await syncBackgroundFromState();
});

onAlarm((alarm) => {
  if (alarm.name !== FINISH_ALARM && alarm.name !== BADGE_ALARM) return;
  void syncBackgroundFromState();
});

registerTimerFinishedListener();

// Resume after the browser stopped and restarted the background.
void syncBackgroundFromState();
