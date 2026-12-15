import { describe, expect, it } from "vitest";
import { fromPreferencesApi, toPreferencesApiPatch } from "./mappers";
import type { Preferences } from "./types";

const PREFS: Preferences = {
  focusBeepEnabled: false,
  focusBeepVolume: 40,
  alarmSound: "minimalistic",
  autostartBreak: true,
  autostartFocus: false,
  defaultFocusDuration: 45,
  defaultBreakDuration: 10,
};

describe("preferences mappers", () => {
  it("maps to the API's snake_case and back without loss", () => {
    const api = toPreferencesApiPatch(PREFS);

    expect(api).toEqual({
      focus_beep_enabled: false,
      focus_beep_volume: 40,
      alarm_sound: "minimalistic",
      autostart_break: true,
      autostart_focus: false,
      default_focus_duration: 45,
      default_break_duration: 10,
    });
    expect(fromPreferencesApi(api)).toEqual(PREFS);
  });
});
