import { beforeEach, describe, expect, it, vi } from "vitest";

const store = new Map<string, string>();

// The real @focusdive/storage web driver, backed by an in-memory localStorage.
vi.stubGlobal("localStorage", {
  getItem: (key: string) => store.get(key) ?? null,
  setItem: (key: string, value: string) => void store.set(key, value),
  removeItem: (key: string) => void store.delete(key),
});

vi.mock("@focusdive/config", () => ({ apiUrl: "http://api.test" }));

import { getAccessToken, hasTokens, setTokens } from "@focusdive/auth-token";
import { useAuthStore } from "./authStore";

describe("authStore", () => {
  beforeEach(() => {
    store.clear();
    useAuthStore.setState({ isAuthenticated: false });
    vi.restoreAllMocks();
  });

  it("hydrates from the token store", async () => {
    await useAuthStore.getState().hydrate();
    expect(useAuthStore.getState().isAuthenticated).toBe(false);

    await setTokens("a", "r");
    await useAuthStore.getState().hydrate();
    expect(useAuthStore.getState().isAuthenticated).toBe(true);
  });

  it("logs out when a refresh is rejected with 401", async () => {
    await setTokens("expired", "refresh");
    useAuthStore.setState({ isAuthenticated: true });
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "invalid" }), { status: 401 }),
    );

    await expect(getAccessToken()).rejects.toThrow();

    expect(useAuthStore.getState().isAuthenticated).toBe(false);
    await expect(hasTokens()).resolves.toBe(false);
  });
});
