import { useEffect, useRef } from "react";
import { sendMessage } from "../browser";
import { useTimerStore } from "@focusdive/timer";
import { usePreferences } from "@focusdive/preferences";
import { useShallow } from 'zustand/react/shallow'
import { type TimerFields, type TimerPreferencesPayload, type TimerSyncMessage } from "../types";

// remainingTime is ignored: applying preferences resets it on a stopped timer
// before the server's state has arrived.
const sameSession = (a: TimerFields, b: TimerFields) =>
  a.mode === b.mode && a.endsAt === b.endsAt && a.isRunning === b.isRunning;

/**
 * Builds the popup → background sync. Timer fields are included only once the
 * popup's session differs from what it had at mount (a server reply or a user
 * action; pass `atMount: null` after that): the popup store starts from
 * defaults, and sending those would stop the background's running timer every
 * time the popup opens.
 */
export function buildSyncMessage(
  timer: TimerFields,
  atMount: TimerFields | null,
  prefs: TimerPreferencesPayload,
): TimerSyncMessage {
  const base: TimerSyncMessage = { type: "TIMER/SYNC_BACKGROUND", ...prefs };
  return atMount && sameSession(timer, atMount) ? base : { ...base, ...timer };
}

export function useTimerWorkerBridge() {
  const timer = useTimerStore(
    useShallow(
      (s): TimerFields => ({
        mode: s.mode,
        endsAt: s.endsAt,
        isRunning: s.isRunning,
        remainingTime: s.remainingTime,
      }),
    ));
  const atMount = useRef(timer);
  // Once the timer has changed, keep sending it even if it changes back.
  const touched = useRef(false);

  const { data: preferences } = usePreferences();

  useEffect(() => {
    if (!preferences) return;

    const message = buildSyncMessage(timer, touched.current ? null : atMount.current, {
      focusBeepEnabled: preferences.focusBeepEnabled,
      focusBeepVolume: preferences.focusBeepVolume,
      alarmSound: preferences.alarmSound,
      autostartFocus: preferences.autostartFocus,
      autostartBreak: preferences.autostartBreak,
      defaultFocusDuration: preferences.defaultFocusDuration,
      defaultBreakDuration: preferences.defaultBreakDuration,
    });
    if ("endsAt" in message) touched.current = true;
    sendMessage(message);
  }, [timer, preferences]);
}
