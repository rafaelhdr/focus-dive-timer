import { restoreState } from "./state";
import { startCountdown } from "./service_worker";

// Brings badge, alarms and finish handling in line with the persisted state.
// Called on background start, on every alarm wake and after every state change.
export async function syncBackgroundFromState(): Promise<void> {
  await restoreState();
  await startCountdown();
}
