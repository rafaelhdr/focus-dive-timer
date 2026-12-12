import { useEffect } from "react";
import { useAuthStore } from "@focusdive/auth";
import { timerConnection, type TimerConnection } from "./socketClient";
import { onServerTimer } from "./channel";
import { useTimerStore } from "../store/timerStore";

type AuthStoreLike = {
  getState: () => { isAuthenticated: boolean };
  subscribe: (cb: (s: { isAuthenticated: boolean }) => void) => () => void;
};

/**
 * Keeps `conn` open exactly while the user is authenticated: connects on login
 * (including an SPA login after the app mounted), closes on logout.
 */
export function bindConnectionToAuth(
  conn: TimerConnection,
  auth: AuthStoreLike = useAuthStore,
): () => void {
  const apply = (authenticated: boolean) => {
    if (authenticated) conn.start();
    else conn.stop();
  };
  apply(auth.getState().isAuthenticated);
  const unsubscribe = auth.subscribe((s) => apply(s.isAuthenticated));
  return () => {
    unsubscribe();
    conn.stop();
  };
}

export function useTimerRealtime() {
  const setFromServer = useTimerStore((s) => s.setFromServer);

  useEffect(() => {
    const offTimer = onServerTimer(timerConnection, setFromServer);
    const unbind = bindConnectionToAuth(timerConnection);
    return () => {
      offTimer();
      unbind();
    };
  }, [setFromServer]);
}
