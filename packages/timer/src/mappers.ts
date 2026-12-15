import { TimerData, TimerDataApi, TimerMode } from "./types";

export function fromTimerApi(data: TimerDataApi): TimerData {
  return {
    mode: data.mode,
    endsAt: data.ends_at,
    remainingTime: data.remaining_time,
    isRunning: data.is_running,
  };
}

export function toTimerApiPatch(patch: TimerData): TimerDataApi {
  return {
    mode: patch.mode,
    ends_at: patch.endsAt,
    remaining_time: patch.remainingTime,
    is_running: patch.isRunning,
  };
}

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

const isMode = (v: unknown): v is TimerMode => v === "focus" || v === "break";

// Missing or null → null; a finite number → itself; anything else → undefined (invalid).
function nullableMs(v: unknown): number | null | undefined {
  if (v === undefined || v === null) return null;
  if (typeof v === "number" && Number.isFinite(v)) return v;
  return undefined;
}

/**
 * Validate a timer payload received from the server (WebSocket or REST).
 *
 * The server stores and sends both camelCase (`endsAt`) and legacy snake_case
 * (`ends_at`) documents, so both are accepted. Returns `null` when the payload
 * is not a usable timer, so callers can drop it instead of corrupting the store.
 */
export function parseTimerData(raw: unknown): TimerData | null {
  if (!isRecord(raw)) return null;

  const pick = (camel: string, snake: string) =>
    camel in raw ? raw[camel] : raw[snake];

  const mode = raw.mode;
  const isRunning = pick("isRunning", "is_running");
  const endsAt = nullableMs(pick("endsAt", "ends_at"));
  const remainingTime = nullableMs(pick("remainingTime", "remaining_time"));

  if (!isMode(mode)) return null;
  if (typeof isRunning !== "boolean") return null;
  if (endsAt === undefined || remainingTime === undefined) return null;
  if (isRunning && endsAt === null) return null;

  return { mode, isRunning, endsAt, remainingTime };
}
