/**
 * The API answers a rate-limited /login or /verify with 429 and
 * `{"detail": {"message": "...", "retry_after": <seconds>}}`. openapi-react-query
 * throws that parsed body, so read the wait time from it.
 *
 * Returns a user-facing message, or null if the error is not a rate limit.
 */
export function rateLimitMessage(error: unknown): string | null {
  const detail = (error as { detail?: unknown } | null | undefined)?.detail;
  if (!detail || typeof detail !== "object" || !("retry_after" in detail)) {
    return null;
  }
  const seconds = Number((detail as { retry_after: unknown }).retry_after);
  if (!Number.isFinite(seconds)) return null;
  if (seconds < 60) {
    return "Too many attempts, try again in a minute.";
  }
  const minutes = Math.ceil(seconds / 60);
  return `Too many attempts, try again in ${minutes} minute${minutes === 1 ? "" : "s"}.`;
}
