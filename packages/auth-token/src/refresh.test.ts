import { beforeEach, describe, expect, it, vi } from "vitest";

const store = vi.hoisted(() => new Map<string, string>());

vi.mock("@focusdive/storage", () => ({
  get: async (key: string) => store.get(key) ?? null,
  set: async (key: string, value: string) => void store.set(key, value),
  remove: async (key: string) => void store.delete(key),
}));

const refreshAccessToken = vi.hoisted(() => vi.fn());
vi.mock("./services", () => ({ refreshAccessToken }));

import { getAccessToken, getTokens, setTokens, tokenEvents } from "./index";

const b64url = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, "");
const jwt = (exp: number) => `${b64url({ alg: "HS256" })}.${b64url({ exp })}.sig`;
const EXPIRED = jwt(1);

function deferred<T>() {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

beforeEach(() => {
  store.clear();
  refreshAccessToken.mockReset();
  tokenEvents.all.clear();
});

describe("refresh single-flight", () => {
  it("returns null without refreshing when there is no refresh token", async () => {
    store.set("focus_dive_access_token", jwt(Date.now() / 1000 + 3600));

    await expect(getAccessToken()).resolves.toBeNull();
    expect(refreshAccessToken).not.toHaveBeenCalled();
  });

  it("refreshes when only the access token is missing", async () => {
    store.set("focus_dive_refresh_token", "r");
    refreshAccessToken.mockResolvedValue({ access_token: "a2", refresh_token: "r2" });

    await expect(getAccessToken()).resolves.toBe("a2");
    expect(refreshAccessToken).toHaveBeenCalledWith("r");
  });

  it("shares one in-flight refresh between callers that arrive while it runs", async () => {
    await setTokens(EXPIRED, "r");
    const pending = deferred<{ access_token: string; refresh_token: string }>();
    refreshAccessToken.mockReturnValue(pending.promise);

    const first = getAccessToken();
    await vi.waitFor(() => expect(refreshAccessToken).toHaveBeenCalledTimes(1));
    const late = getAccessToken(); // arrives after the refresh started
    pending.resolve({ access_token: "a2", refresh_token: "r2" });

    await expect(Promise.all([first, late])).resolves.toEqual(["a2", "a2"]);
    expect(refreshAccessToken).toHaveBeenCalledTimes(1);
  });

  it("rejects every waiting caller and emits session_expired once on failure", async () => {
    await setTokens(EXPIRED, "r");
    refreshAccessToken.mockRejectedValue(new Error("401"));
    const onExpired = vi.fn();
    tokenEvents.on("session_expired", onExpired);

    const results = await Promise.allSettled([getAccessToken(), getAccessToken(), getAccessToken()]);

    expect(results.map((r) => r.status)).toEqual(["rejected", "rejected", "rejected"]);
    expect(refreshAccessToken).toHaveBeenCalledTimes(1);
    expect(onExpired).toHaveBeenCalledTimes(1);
    await expect(getTokens()).resolves.toEqual({ accessToken: null, refreshToken: null });
  });

  it("starts a new refresh after the previous one settled", async () => {
    await setTokens(EXPIRED, "r1");
    refreshAccessToken.mockResolvedValueOnce({ access_token: "a2", refresh_token: "r2" });
    await expect(getAccessToken()).resolves.toBe("a2");

    await setTokens(EXPIRED, "r2"); // the new access token expired later on
    refreshAccessToken.mockResolvedValueOnce({ access_token: "a3", refresh_token: "r3" });
    await expect(getAccessToken()).resolves.toBe("a3");
    expect(refreshAccessToken.mock.calls).toEqual([["r1"], ["r2"]]);
  });

  it("can refresh again after a failed refresh once new tokens are stored", async () => {
    await setTokens(EXPIRED, "r1");
    refreshAccessToken.mockRejectedValueOnce(new Error("network"));
    await expect(getAccessToken()).rejects.toThrow("network");

    await setTokens(EXPIRED, "r-login"); // the user logs in again
    refreshAccessToken.mockResolvedValueOnce({ access_token: "a2", refresh_token: "r2" });
    await expect(getAccessToken()).resolves.toBe("a2");
  });
});
