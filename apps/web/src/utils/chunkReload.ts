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
  window.addEventListener("vite:preloadError", (event) => {
    if (reloadOnce()) event.preventDefault();
  });
}

/**
 * React.lazy that reloads once when the chunk fails to load. If the reload is
 * suppressed by the guard it throws a ChunkLoadError for <ChunkErrorBoundary>.
 */
export function lazyWithReload<T extends ComponentType<object>>(
  factory: () => Promise<{ default: T }>,
) {
  return lazy(() =>
    factory().catch((err: unknown) => {
      // Keep suspending (old page stays up) while the reload happens.
      if (reloadOnce()) return new Promise<never>(() => {});
      throw new ChunkLoadError(err);
    }),
  );
}
