import * as Sentry from "@sentry/react";
import { lazy, type ComponentType } from "react";

// After a deploy the old hashed chunks are gone (nginx answers with
// index.html), so a lazy import from an already-open tab rejects. Reload once
// to pick up the new build; a timestamp in sessionStorage stops reload loops
// when the chunk is genuinely broken.
const RELOAD_KEY = "focusdive:chunk-reload-at";
const RELOAD_GUARD_MS = 10_000;

let reloading = false;

export class ChunkLoadError extends Error {
  constructor(cause: unknown) {
    super(`Failed to load app chunk: ${String(cause)}`);
    this.name = "ChunkLoadError";
  }
}

// Browser messages for a dynamic import that could not be fetched (404, network,
// or a text/html MIME type): Chromium, Firefox, Safari, and Vite's CSS preload.
// A module that throws while evaluating rejects with its own error instead.
const CHUNK_LOAD_MESSAGE =
  /dynamically imported module|Importing a module script failed|Unable to preload CSS/i;

export function isChunkLoadFailure(err: unknown): boolean {
  return err instanceof Error && CHUNK_LOAD_MESSAGE.test(err.message);
}

/** Reload the page unless we already did so recently. Returns true if reloading. */
export function reloadOnce(): boolean {
  if (reloading) return true;
  try {
    const last = Number(sessionStorage.getItem(RELOAD_KEY)) || 0;
    if (Date.now() - last < RELOAD_GUARD_MS) return false;
    sessionStorage.setItem(RELOAD_KEY, String(Date.now()));
  } catch {
    // No sessionStorage means no loop guard, so never auto-reload.
    return false;
  }
  reloading = true;
  window.location.reload();
  return true;
}

/** Wire Vite's preload failure event (fired for missing chunk deps). */
export function installPreloadErrorReload() {
  // Vite also fires this when the imported module itself throws, so narrow it.
  window.addEventListener("vite:preloadError", (event) => {
    if (isChunkLoadFailure(event.payload) && reloadOnce()) event.preventDefault();
  });
}

/**
 * React.lazy that reloads once when the chunk cannot be fetched. If the reload is
 * suppressed by the guard it throws a ChunkLoadError for <ChunkErrorBoundary>.
 */
export function lazyWithReload<T extends ComponentType<object>>(
  factory: () => Promise<{ default: T }>,
) {
  return lazy(() =>
    factory().catch((err: unknown) => {
      // A real bug in the page module: let <SentryErrorBoundary> report it.
      if (!isChunkLoadFailure(err)) throw err;
      Sentry.captureException(err, { level: "warning", tags: { chunk_load: true } });
      // Keep suspending (old page stays up) while the reload happens.
      if (reloadOnce()) return new Promise<never>(() => {});
      throw new ChunkLoadError(err);
    }),
  );
}
