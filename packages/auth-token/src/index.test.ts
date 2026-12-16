import { beforeEach, describe, expect, it, vi } from "vitest";

const store = vi.hoisted(() => new Map<string, string>());

vi.mock("@focusdive/storage", () => ({
  get: async (key: string) => store.get(key) ?? null,
  set: async (key: string, value: string) => void store.set(key, value),
  remove: async (key: string) => void store.delete(key),
}));

const refreshAccessToken = vi.hoisted(() => vi.fn());
vi.mock("./services", () => ({ refreshAccessToken }));

import {
  EXPIRY_SKEW_MS,
  getAccessToken,
  getTokens,
  isExpired,
  setTokens,
  tokenEvents,
} from "./index";

function base64Url(text: string): string {
  return btoa(text).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function jwt(payload: Record<string, unknown>): string {
  return `${base64Url('{"alg":"HS256"}')}.${base64Url(JSON.stringify(payload))}.sig`;
}

const NOW = 1_800_000_000_000;

describe("isExpired", () => {
  it("decodes base64url payloads containing - and _", () => {
    // "u>>>???" encodes to "+" and "/" in standard base64.
    const token = jwt({ sub: "u>>>???", exp: NOW / 1000 + 3600 });
    const payload = token.split(".")[1];
    expect(payload).toMatch(/[-_]/);
    expect(isExpired(token, NOW)).toBe(false);
  });

  it("treats tokens within the skew margin as expired", () => {
    const exp = NOW / 1000 + 60;
    expect(isExpired(jwt({ exp }), NOW)).toBe(false);
    expect(isExpired(jwt({ exp }), exp * 1000 - EXPIRY_SKEW_MS)).toBe(true);
    expect(isExpired(jwt({ exp }), exp * 1000 - EXPIRY_SKEW_MS - 1)).toBe(false);
  });

  it("treats malformed tokens and missing exp as expired", () => {
    expect(isExpired("not-a-jwt", NOW)).toBe(true);
    expect(isExpired(jwt({ sub: "x" }), NOW)).toBe(true);
  });
});

describe("getAccessToken", () => {
  beforeEach(() => {
    store.clear();
    refreshAccessToken.mockReset();
    tokenEvents.all.clear();
  });

  it("returns a fresh access token without refreshing", async () => {
    const access = jwt({ exp: Date.now() / 1000 + 3600 });
    await setTokens(access, "refresh");
    await expect(getAccessToken()).resolves.toBe(access);
    expect(refreshAccessToken).not.toHaveBeenCalled();
  });

  it("refreshes an expired token once for concurrent callers", async () => {
    await setTokens(jwt({ exp: 1 }), "refresh");
    refreshAccessToken.mockResolvedValue({ access_token: "new-a", refresh_token: "new-r" });

    const [a, b] = await Promise.all([getAccessToken(), getAccessToken()]);

    expect([a, b]).toEqual(["new-a", "new-a"]);
    expect(refreshAccessToken).toHaveBeenCalledTimes(1);
    await expect(getTokens()).resolves.toEqual({ accessToken: "new-a", refreshToken: "new-r" });
  });

  it("clears tokens and emits session_expired when refresh fails", async () => {
    await setTokens(jwt({ exp: 1 }), "refresh");
    refreshAccessToken.mockRejectedValue(new Error("401"));
    const onExpired = vi.fn();
    tokenEvents.on("session_expired", onExpired);

    await expect(getAccessToken()).rejects.toThrow("401");

    expect(onExpired).toHaveBeenCalledTimes(1);
    await expect(getTokens()).resolves.toEqual({ accessToken: null, refreshToken: null });
  });
});
