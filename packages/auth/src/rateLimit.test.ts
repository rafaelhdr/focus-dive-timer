import { describe, expect, it } from "vitest";
import { rateLimitMessage } from "./rateLimit";

describe("rateLimitMessage", () => {
  it("formats the API's 429 body in minutes", () => {
    expect(
      rateLimitMessage({ detail: { message: "Too many attempts", retry_after: 900 } }),
    ).toBe("Too many attempts, try again in 15 minutes.");
    expect(rateLimitMessage({ detail: { retry_after: 61 } })).toBe(
      "Too many attempts, try again in 2 minutes.",
    );
    expect(rateLimitMessage({ detail: { retry_after: 60 } })).toBe(
      "Too many attempts, try again in 1 minute.",
    );
  });

  it("rounds short back-offs up to 'a minute'", () => {
    expect(rateLimitMessage({ detail: { retry_after: 2 } })).toBe(
      "Too many attempts, try again in a minute.",
    );
  });

  it("returns null for other errors", () => {
    expect(rateLimitMessage({ detail: "Invalid token" })).toBeNull();
    expect(rateLimitMessage(new Error("network"))).toBeNull();
    expect(rateLimitMessage(undefined)).toBeNull();
    expect(rateLimitMessage({ detail: { retry_after: "soon" } })).toBeNull();
  });
});
