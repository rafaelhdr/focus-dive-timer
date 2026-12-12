import { timerConnection } from "./socketClient";
import type { TimerData } from "../types";

/**
 * Pushes the local timer to the server. Never throws: anonymous users have no
 * connection (the push is skipped), and while reconnecting the latest state is
 * sent as soon as the socket opens.
 */
export function pushTimerToServer(data: TimerData): void {
  timerConnection.send("timer_data", data);
}
