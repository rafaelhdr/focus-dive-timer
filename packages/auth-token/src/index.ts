import mitt from "mitt";
import { refreshAccessToken } from "./services";
import { get, set, remove } from "@focusdive/storage";

const ACCESS_TOKEN_KEY = "focus_dive_access_token";
const REFRESH_TOKEN_KEY = "focus_dive_refresh_token";

/** Treat an access token as expired this long before its `exp`, to absorb clock skew. */
export const EXPIRY_SKEW_MS = 30_000;

type TokenEvents = {
  /** The stored session can no longer be refreshed; the tokens were cleared. */
  session_expired: void;
};

export const tokenEvents = mitt<TokenEvents>();

export async function getTokens() {
  const [accessToken, refreshToken] = await Promise.all([
    get(ACCESS_TOKEN_KEY),
    get(REFRESH_TOKEN_KEY),
  ]);

  return {
    accessToken,
    refreshToken,
  };
}

export async function hasTokens(): Promise<boolean> {
  const { accessToken, refreshToken } = await getTokens();
  return !!accessToken && !!refreshToken;
}

export async function setTokens(
  accessToken: string,
  refreshToken: string
) {
  await Promise.all([
    set(ACCESS_TOKEN_KEY, accessToken),
    set(REFRESH_TOKEN_KEY, refreshToken),
  ]);
}

export async function clearTokens() {
  await Promise.all([
    remove(ACCESS_TOKEN_KEY),
    remove(REFRESH_TOKEN_KEY),
  ]);
}

let refreshPromise: Promise<string> | null = null;

function decodeBase64Url(segment: string): string {
  const base64 = segment.replace(/-/g, "+").replace(/_/g, "/");
  const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
  const bytes = Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

/**
 * True when the JWT is unreadable, has no numeric `exp`, or expires within
 * `skewMs` of `now`.
 */
export function isExpired(
  token: string,
  now: number = Date.now(),
  skewMs: number = EXPIRY_SKEW_MS,
): boolean {
  try {
    const payload = JSON.parse(decodeBase64Url(token.split(".")[1]));
    if (typeof payload?.exp !== "number") return true;
    return now >= payload.exp * 1000 - skewMs;
  } catch {
    return true;
  }
}

export async function getAccessToken(): Promise<string | null> {
  const { accessToken, refreshToken } = await getTokens();

  if (!refreshToken) return null;

  if (accessToken && !isExpired(accessToken)) {
    return accessToken;
  }

  if (!refreshPromise) {
    refreshPromise = refreshAccessToken(refreshToken)
      .then(async ({ access_token: newAccess, refresh_token: newRefresh }) => {
        await setTokens(newAccess, newRefresh);
        return newAccess;
      })
      .catch(async (err) => {
        await clearTokens();
        tokenEvents.emit("session_expired");
        throw err;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }

  return refreshPromise;
}
