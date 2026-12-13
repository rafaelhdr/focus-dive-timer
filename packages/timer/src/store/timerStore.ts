import { type TimerData, type TimerMode } from "../types";
import { isDebug } from "@focusdive/config";
import { create } from "zustand";
import { timerEvents } from "../events/timerEvents";

// A finish noticed later than this (page loaded or woke up long after endsAt)
// is applied silently: no alarm and no auto-started session.
export const FINISH_GRACE_MS = 5 * 60_000;

// An advance from another client that arrives up to this long before our own
// session would end still counts as our finish (clock skew, throttled tabs).
export const EARLY_ADVANCE_MS = 3_000;

const getResetTime = (mode: TimerMode, focusDuration: number, breakDuration: number) => {
  const ms = mode === "focus" ? focusDuration : breakDuration;
  if (isDebug) {
    return ms / 60;
  }
  return ms;
}

export interface TimerState {
  mode: TimerMode;

  focusDuration: number;
  setFocusDuration: (minutes: number) => void;
  autostartFocus: boolean;
  breakDuration: number;
  setBreakDuration: (minutes: number) => void;
  autostartBreak: boolean;
  applyConfig: (config: { focusMinutes: number; breakMinutes: number; autostartFocus: boolean; autostartBreak: boolean }) => void;

  endsAt: number | null; // timestamp in ms when the timer will end when running
  remainingTime: number | null; // remaining time in ms when paused (null = full duration)

  isRunning: boolean;
  finishedAt: number | null; // avoid race conditions on finish
  serverTimer: { data: TimerData; at: number } | null; // last timer received from the server

  start: () => void;
  pause: () => void;
  reset: () => void;
  addFocusMinutes: (minutes: number) => void;
  setMode: (mode: TimerMode) => void;
  finish: ({expectedMode}: {expectedMode: TimerMode}) => void;

  setFromServer: (data: TimerData) => void;
}

const FOCUS_MS = 25 * 60 * 1000;
const BREAK_MS = 5 * 60 * 1000;

export const useTimerStore = create<TimerState>((set, get) => ({
  mode: "focus",
  focusDuration: FOCUS_MS,
  setFocusDuration: (minutes: number) => {
    set({ focusDuration: minutes * 60 * 1000 });
    if (!get().isRunning) {
      get().reset();
    }
  },
  autostartFocus: true,
  breakDuration: BREAK_MS,
  setBreakDuration: (minutes: number) => {
    set({ breakDuration: minutes * 60 * 1000 });
    if (!get().isRunning) {
      get().reset();
    }
  },
  autostartBreak: true,
  applyConfig: ({ focusMinutes, breakMinutes, autostartFocus, autostartBreak }) => {
    set({
      focusDuration: focusMinutes * 60 * 1000,
      breakDuration: breakMinutes * 60 * 1000,
      autostartFocus,
      autostartBreak,
    });
    if (!get().isRunning) {
      get().reset();
    }
  },

  endsAt: null,
  remainingTime: FOCUS_MS,
  isRunning: false,
  finishedAt: null,
  serverTimer: null,

  start: () => {
    const { mode, remainingTime, focusDuration, breakDuration } = get();
    const defaultMs = mode === "focus" ? focusDuration : breakDuration;
    const ms = remainingTime && remainingTime > 0 ? remainingTime : defaultMs;
    
    const now = Date.now();
    const nextSecond = now + (1000 - (now % 1000));

    set({
      mode,
      isRunning: true,
      endsAt: nextSecond + ms,
      remainingTime: 0,
    });
  },

  pause: () => {
    const { endsAt, isRunning } = get();
    if (!isRunning || !endsAt) return;

    const remaining = Math.max(0, endsAt - Date.now());

    set({
      isRunning: false,
      endsAt: null,
      remainingTime: remaining,
    });
  },

  reset: () => {
    const { mode, focusDuration, breakDuration } = get();
    const ms = getResetTime(mode, focusDuration, breakDuration);

    set({
      mode,
      isRunning: false,
      endsAt: null,
      remainingTime: ms,
    });
  },

  setMode: (mode) => {
    set({ mode });
    get().reset();
  },

  addFocusMinutes: (minutes) => {
    const s = get();
    const addMs = minutes * 60 * 1000;
    const now = Date.now();
    const nextSecond = now + (1000 - (now % 1000));

    if (s.mode === "focus") {
      const baseEndsAt =
        s.isRunning && s.endsAt
          ? s.endsAt
          : nextSecond + Math.max(0, s.remainingTime ?? 0);

          set({
            isRunning: true,
            endsAt: baseEndsAt + addMs,
            remainingTime: 0,
            finishedAt: null,
          });

          return;
    }

    set({
      mode: "focus",
      isRunning: true,
      endsAt: nextSecond + addMs,
      remainingTime: 0,
      finishedAt: null,
    });
  },

  setFromServer: ({ mode, endsAt, remainingTime, isRunning }) => {
    const s = get();
    const now = Date.now();
    // Another client advanced our session before our own timeout fired. Finish it
    // here first, so this client still plays its alarm; the server's state wins below.
    const serverTimer = { data: { mode, endsAt, remainingTime, isRunning }, at: now };
    const advancesOurSession =
      s.isRunning &&
      s.endsAt !== null &&
      s.endsAt <= now + EARLY_ADVANCE_MS &&
      mode !== s.mode &&
      (endsAt === null || endsAt > s.endsAt);
    if (advancesOurSession && !(s.finishedAt && s.finishedAt >= s.endsAt!)) {
      // Record the server state first: the finish listeners push, and must see it.
      set({ finishedAt: now, serverTimer });
      emitFinish(s.mode, s.endsAt!, now);
    }

    set({
      mode,
      endsAt,
      remainingTime,
      isRunning,
      serverTimer,
    });
  },

  finish: ({ expectedMode }) => {
    const s = get();
    const mode = s.mode;

    if (mode !== expectedMode) return;
    if (!s.isRunning || !s.endsAt) return;
    if (s.finishedAt && s.finishedAt >= s.endsAt) return;

    const now = Date.now();
    set({
      isRunning: false,
      endsAt: null,
      remainingTime: 0,
      finishedAt: now,
    });

    emitFinish(s.mode, s.endsAt, now);
  },
}));

function emitFinish(mode: TimerMode, endsAt: number, now: number) {
  const event = now - endsAt > FINISH_GRACE_MS ? "timer_expired" : "timer_finished";
  timerEvents.emit(event, { mode, endsAt });
}
