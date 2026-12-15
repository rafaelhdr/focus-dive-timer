// Loaded with a dynamic import() after the page has loaded, so Session Replay
// (about 120 kB of the Sentry bundle) is not part of the initial chunk.
// Sample rates stay in Sentry.init (replaysSessionSampleRate / replaysOnErrorSampleRate).
import { replayIntegration } from "@sentry/react";

export function createReplay() {
  return replayIntegration({
    // Emails and Slack settings are shown on screen: keep them out of replays.
    maskAllText: true,
    blockAllMedia: true,
  });
}
