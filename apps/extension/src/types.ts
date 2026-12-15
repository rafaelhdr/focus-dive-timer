import { TimerMode } from "@focusdive/timer";

export type TimerFields = {
  endsAt: number | null;
  mode: TimerMode;
  remainingTime: number | null;
  isRunning: boolean;
};

export type TimerPreferencesPayload = {
  focusBeepEnabled: boolean;
  focusBeepVolume: number;
  alarmSound: string;

  autostartFocus: boolean;
  autostartBreak: boolean;
  defaultFocusDuration: number;
  defaultBreakDuration: number;
};

export type TimerSyncPayload = TimerFields & TimerPreferencesPayload;

// Timer fields are omitted until the popup has real timer state (a server reply
// or a user action), so opening the popup never overwrites the background's
// running timer with the popup store's defaults.
export type TimerSyncMessage = {
  type: "TIMER/SYNC_BACKGROUND";
} & TimerPreferencesPayload & Partial<TimerFields>;

type PlayAlarmMessagePayload = {
  soundId: string;
  volume: number;
};

export type PlayAlarmMessage = {
  type: "TIMER/PLAY_ALARM";
} & PlayAlarmMessagePayload;

export type ExtensionMessage = TimerSyncMessage | PlayAlarmMessage;
