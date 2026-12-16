import type { TimerMode } from "@focusdive/timer";
import { getJSON, setJSON, remove } from "@focusdive/storage";

export type TimerState = {
  endsAt: number | null;
  mode: TimerMode;
  isRunning: boolean;
  remainingTime: number | null;
  focusBeepEnabled: boolean;
  focusBeepVolume: number;
  alarmSound: string;
  autostartFocus: boolean;
  autostartBreak: boolean;
  defaultFocusDuration: number;
  defaultBreakDuration: number;
  lastFinishedEndsAt: number | null;
};

const STORAGE_KEY = "timer_state_v1";

export const INITIAL_STATE: TimerState = {
  endsAt: null,
  mode: "focus",
  isRunning: false,
  remainingTime: null,
  focusBeepEnabled: false,
  focusBeepVolume: 50,
  alarmSound: "default",
  autostartFocus: false,
  autostartBreak: false,
  defaultFocusDuration: 25,
  defaultBreakDuration: 5,
  lastFinishedEndsAt: null,
};

let state: TimerState = { ...INITIAL_STATE };
let restoring: Promise<TimerState> | null = null;
let restored = false;

// Keep only known keys whose type matches the default (nullable numbers may be null).
export function normalizeState(stored: unknown): TimerState {
  const out: TimerState = { ...INITIAL_STATE };
  if (!stored || typeof stored !== "object") return out;

  const src = stored as Record<string, unknown>;
  const target = out as Record<string, unknown>;
  for (const key of Object.keys(INITIAL_STATE) as (keyof TimerState)[]) {
    const value = src[key];
    const fallback = INITIAL_STATE[key];
    const ok =
      fallback === null
        ? value === null || (typeof value === "number" && Number.isFinite(value))
        : typeof value === typeof fallback;
    if (ok) target[key] = value;
  }
  if (out.mode !== "focus" && out.mode !== "break") out.mode = "focus";
  return out;
}

export function getState(): TimerState {
  return state;
}

// Writes made while storage could not be read: kept in memory and re-applied on
// top of the stored state once a read succeeds, never persisted over it.
let unsaved: Partial<TimerState> = {};

// Loads the persisted state once per background lifetime. setState waits for it,
// so a freshly started worker never overwrites storage with INITIAL_STATE. A failed
// read is not cached: the next call retries.
export function restoreState(): Promise<TimerState> {
  restoring ??= getJSON<unknown>(STORAGE_KEY).then(
    (stored) => {
      state = { ...normalizeState(stored), ...unsaved };
      unsaved = {};
      restored = true;
      return state;
    },
    () => {
      restoring = null;
      return state;
    },
  );
  return restoring;
}

export async function setState(next: Partial<TimerState>) {
  if (!restored) await restoreState();
  // Synchronous once restored, so check-then-set callers (claimFinish) are atomic.
  state = { ...state, ...next };
  if (!restored) {
    unsaved = { ...unsaved, ...next };
    return;
  }
  await setJSON(STORAGE_KEY, state);
}

export async function clearState() {
  state = { ...INITIAL_STATE };
  await remove(STORAGE_KEY);
}
