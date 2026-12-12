import { useTimerFinished } from "@focusdive/timer";
import { usePreferences } from "@focusdive/preferences";

export function useOnTimerFinished() {
  const { data: preferences } = usePreferences();

  const autostartBreak = preferences?.autostartBreak ?? false;
  const autostartFocus = preferences?.autostartFocus ?? false;

  // The background worker pushes the advance for the extension (single writer);
  // the popup only mirrors it locally.
  useTimerFinished({ autostartBreak, autostartFocus, push: false });
}
