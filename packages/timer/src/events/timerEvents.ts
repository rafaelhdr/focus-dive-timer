import mitt from "mitt";
import { TimerMode } from "../types";

type TimerEvents = {
  /** A session ended while the app was watching: play the alarm, auto-advance. */
  timer_finished: { mode: TimerMode, endsAt: number};
  /** A session that ended long ago (e.g. found on load): advance silently, no alarm. */
  timer_expired: { mode: TimerMode, endsAt: number};
};

export const timerEvents = mitt<TimerEvents>();
