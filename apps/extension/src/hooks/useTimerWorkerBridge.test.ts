import { describe, expect, it, vi } from "vitest";

vi.mock("@focusdive/timer", () => ({ useTimerStore: vi.fn() }));
vi.mock("@focusdive/preferences", () => ({ usePreferences: vi.fn() }));
vi.mock("../browser", () => ({ sendMessage: vi.fn() }));

import { buildSyncMessage } from "./useTimerWorkerBridge";
import type { TimerFields, TimerPreferencesPayload } from "../types";

const PREFS: TimerPreferencesPayload = {
  focusBeepEnabled: true,
  focusBeepVolume: 50,
  alarmSound: "default",
  autostartFocus: false,
  autostartBreak: true,
  defaultFocusDuration: 30,
  defaultBreakDuration: 5,
};
const DEFAULTS: TimerFields = { mode: "focus", isRunning: false, endsAt: null, remainingTime: 25 * 60_000 };

describe("buildSyncMessage", () => {
  it("sends only preferences while the popup still shows its mount-time defaults", () => {
    const msg = buildSyncMessage(DEFAULTS, DEFAULTS, PREFS);
    expect(msg).toEqual({ type: "TIMER/SYNC_BACKGROUND", ...PREFS });
    expect("endsAt" in msg).toBe(false);
  });

  it("ignores the preference-driven reset of remainingTime on a stopped timer", () => {
    const reset = { ...DEFAULTS, remainingTime: 30 * 60_000 };
    expect("endsAt" in buildSyncMessage(reset, DEFAULTS, PREFS)).toBe(false);
  });

  it("includes the timer once server state or a user action changed the session", () => {
    const running = { mode: "focus" as const, isRunning: true, endsAt: 123_000, remainingTime: 0 };
    expect(buildSyncMessage(running, DEFAULTS, PREFS)).toMatchObject(running);
  });

  it("always includes the timer after it was first sent", () => {
    expect(buildSyncMessage(DEFAULTS, null, PREFS)).toMatchObject(DEFAULTS);
  });
});
