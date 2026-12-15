import { Dashboard } from "./Dashboard";
import { useTimerRealtime } from "@focusdive/timer";
import { usePreferencesTimerBridge } from "@/hooks/usePreferencesTimerBridge";
import { useTimerWorkerBridge } from "@/hooks/useTimerWorkerBridge";

// The popup only displays the timer and forwards user actions. The background
// worker owns session completion (alarm sound and auto-advance), so there is no
// elapsed detector, finish handler or alarm here: with the popup open those used
// to run a second time.
function TimerEffects() {
  useTimerRealtime();
  usePreferencesTimerBridge();
  useTimerWorkerBridge();
  return null;
}

export const LoggedScreen = () => {
  return (
    <>
      <TimerEffects />
      <Dashboard />
    </>
  );
}
