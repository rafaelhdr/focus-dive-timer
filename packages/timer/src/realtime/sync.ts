import { getTimerSocket } from "./socketClient";
import { attachTimerChannel } from "./channel";
import type { TimerData } from "../types";

export async function pushTimerToServer(data: TimerData) {
  const socket = await getTimerSocket();
  const ch = attachTimerChannel(socket);
  ch.sendTimerData(data);
}
