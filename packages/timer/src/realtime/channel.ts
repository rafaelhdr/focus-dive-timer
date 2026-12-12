import type { TimerData } from "../types";
import { parseTimerData } from "../mappers";
import type { TimerConnection } from "./socketClient";

const TIMER_EVENTS = new Set(["timer_state", "timer_updated"]);

/**
 * Calls `cb` with every timer payload the server sends (`timer_state` replies and
 * `timer_updated` broadcasts). Payloads are validated at the boundary (camelCase or
 * legacy snake_case); invalid ones never reach the store.
 */
export function onServerTimer(
  conn: TimerConnection,
  cb: (data: TimerData) => void,
): () => void {
  return conn.onMessage(({ event, data }) => {
    if (!TIMER_EVENTS.has(event)) return;
    const parsed = parseTimerData(data);
    if (parsed) cb(parsed);
    else console.warn(`[WS] ignoring invalid ${event} payload`, data);
  });
}
