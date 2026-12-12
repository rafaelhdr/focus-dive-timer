// The Slack OAuth `state` is issued and checked by the API (single use, bound to the user).
// Keeping a copy in sessionStorage also ties the callback to the tab that started the flow:
// a link with someone else's code and state is rejected before anything is sent.

const KEY = "focusdive:slack-oauth-state";

export function rememberSlackOAuthState(state: string): void {
  try {
    sessionStorage.setItem(KEY, state);
  } catch {
    // Storage blocked: the API check still applies.
  }
}

/** True when `state` is the one this tab started with. Pure, so safe in render. */
export function matchesSlackOAuthState(state: string | null): boolean {
  if (!state) return false;
  try {
    return sessionStorage.getItem(KEY) === state;
  } catch {
    return true; // Storage blocked: leave the decision to the API.
  }
}

/** The state is single use: forget it once the callback has been handled. */
export function clearSlackOAuthState(): void {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // Nothing to clear.
  }
}
