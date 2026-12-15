import { beforeEach, describe, expect, it, vi } from "vitest";

// Only the local (logged-out) path is under test: keep auth and the API out.
vi.mock("@focusdive/auth", () => ({ useAuthStore: vi.fn() }));
vi.mock("../services/preferences", () => ({ fetchPreferences: vi.fn(), updatePreferences: vi.fn() }));

const store = new Map<string, string>();
vi.stubGlobal("localStorage", {
  getItem: (key: string) => store.get(key) ?? null,
  setItem: (key: string, value: string) => void store.set(key, value),
  removeItem: (key: string) => void store.delete(key),
});

import { DEFAULT_PREFERENCES, fetchPreferencesLocal, updatePreferencesLocal } from "./preferences";

const KEY = "focusdive:preferences";

beforeEach(() => store.clear());

describe("local preferences", () => {
  it("returns the defaults when nothing is stored", async () => {
    expect(await fetchPreferencesLocal()).toEqual(DEFAULT_PREFERENCES);
  });

  it("fills missing fields from the defaults", async () => {
    store.set(KEY, JSON.stringify({ defaultFocusDuration: 50, autostartBreak: false }));

    expect(await fetchPreferencesLocal()).toEqual({
      ...DEFAULT_PREFERENCES,
      defaultFocusDuration: 50,
      autostartBreak: false,
    });
  });

  it("falls back to the defaults for a corrupt stored value", async () => {
    store.set(KEY, "{oops");
    expect(await fetchPreferencesLocal()).toEqual(DEFAULT_PREFERENCES);
  });

  it("merges a patch into the stored preferences and persists the whole object", async () => {
    store.set(KEY, JSON.stringify({ alarmSound: "wooden" }));

    const next = await updatePreferencesLocal({ focusBeepVolume: 30 });

    const expected = { ...DEFAULT_PREFERENCES, alarmSound: "wooden", focusBeepVolume: 30 };
    expect(next).toEqual(expected);
    expect(JSON.parse(store.get(KEY)!)).toEqual(expected);
    expect(await fetchPreferencesLocal()).toEqual(expected);
  });
});
