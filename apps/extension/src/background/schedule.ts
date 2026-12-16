import type { TimerState } from "./state";

// A finish we only notice this long after endsAt (browser was closed, machine
// asleep) is recorded silently: no sound and no auto-started next session.
export const STALE_FINISH_MS = 5 * 60_000;

export type ResumeAction = "idle" | "countdown" | "finish" | "expire";

export function resumeAction(
  s: Pick<TimerState, "endsAt" | "lastFinishedEndsAt">,
  now: number,
): ResumeAction {
  if (!s.endsAt) return "idle";
  if (s.endsAt > now) return "countdown";
  if (s.lastFinishedEndsAt === s.endsAt) return "idle";
  return now - s.endsAt > STALE_FINISH_MS ? "expire" : "finish";
}
