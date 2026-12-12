import { apiUrl } from "@focusdive/config";
import { getAccessToken } from "@focusdive/auth-token";

export type SocketMessage = { event: string; data?: unknown };

type SocketLike = Pick<WebSocket, "readyState" | "send" | "close"> & {
  onopen: ((ev: Event) => unknown) | null;
  onclose: ((ev: CloseEvent) => unknown) | null;
  onmessage: ((ev: MessageEvent) => unknown) | null;
};

export type TimerConnectionDeps = {
  getToken: () => Promise<string | null>;
  url: () => string;
  createSocket?: (url: string) => SocketLike;
  random?: () => number;
};

export const HEARTBEAT_MS = 25_000;
export const BACKOFF_BASE_MS = 1_000;
export const BACKOFF_MAX_MS = 30_000;
const OPEN = 1;

/**
 * Owns the single timer WebSocket of a page.
 *
 * - `start()` while authenticated, `stop()` on logout: no socket for anonymous users.
 * - Reconnects with exponential backoff + jitter after any close.
 * - Listeners live on the connection, not the socket, so they survive reconnects.
 * - On every open: flushes the latest unsent `timer_data`, then asks for `get_timer`.
 * - Sends `get_timer` every 25 s as a heartbeat (keeps proxies from idling the
 *   socket out and resyncs state), and when the page becomes visible again.
 */
export class TimerConnection {
  private socket: SocketLike | null = null;
  private wanted = false;
  private generation = 0;
  private attempt = 0;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private pending: SocketMessage | null = null;
  private listeners = new Set<(msg: SocketMessage) => void>();
  private removeWindowListeners: (() => void) | null = null;

  constructor(private deps: TimerConnectionDeps) {}

  get isActive(): boolean {
    return this.wanted;
  }

  start(): void {
    if (this.wanted) return;
    this.wanted = true;
    this.attempt = 0;
    this.addWindowListeners();
    void this.connect();
  }

  stop(): void {
    this.wanted = false;
    this.generation++;
    this.pending = null;
    this.clearTimers();
    this.removeWindowListeners?.();
    this.removeWindowListeners = null;
    const s = this.socket;
    this.socket = null;
    s?.close();
  }

  /** Sends now if open; otherwise keeps the latest message for the next open. No-op when stopped. */
  send(event: string, data?: unknown): void {
    if (!this.wanted) return;
    const msg = { event, data };
    if (this.socket?.readyState === OPEN) this.socket.send(JSON.stringify(msg));
    else if (event === "timer_data") this.pending = msg;
  }

  onMessage(cb: (msg: SocketMessage) => void): () => void {
    this.listeners.add(cb);
    return () => this.listeners.delete(cb);
  }

  private async connect(): Promise<void> {
    const gen = ++this.generation;
    let token: string | null = null;
    try {
      token = await this.deps.getToken();
    } catch {
      token = null;
    }
    if (gen !== this.generation || !this.wanted) return;
    if (!token) {
      this.scheduleReconnect();
      return;
    }

    const url = `${this.deps.url()}/ws/timer?token=${encodeURIComponent(token)}`;
    const s = (this.deps.createSocket ?? ((u) => new WebSocket(u)))(url);
    this.socket = s;

    s.onopen = () => {
      if (this.socket !== s) return;
      this.attempt = 0;
      if (this.pending) s.send(JSON.stringify(this.pending));
      this.pending = null;
      s.send(JSON.stringify({ event: "get_timer" }));
      this.heartbeatTimer = setInterval(() => this.send("get_timer"), HEARTBEAT_MS);
    };
    s.onmessage = (ev) => {
      let msg: SocketMessage;
      try {
        msg = JSON.parse(String(ev.data));
      } catch {
        return;
      }
      if (msg && typeof msg.event === "string") this.listeners.forEach((cb) => cb(msg));
    };
    s.onclose = () => {
      if (this.socket !== s) return;
      this.socket = null;
      this.clearTimers();
      if (this.wanted) this.scheduleReconnect();
    };
  }

  private scheduleReconnect(): void {
    const exp = Math.min(BACKOFF_MAX_MS, BACKOFF_BASE_MS * 2 ** this.attempt);
    const delay = exp / 2 + (exp / 2) * (this.deps.random ?? Math.random)();
    this.attempt++;
    this.retryTimer = setTimeout(() => {
      this.retryTimer = null;
      void this.connect();
    }, delay);
  }

  /** Reconnect right away if we are waiting on a backoff timer. */
  private reconnectNow(): void {
    if (!this.wanted || this.socket || !this.retryTimer) return;
    clearTimeout(this.retryTimer);
    this.retryTimer = null;
    void this.connect();
  }

  private clearTimers(): void {
    if (this.retryTimer) clearTimeout(this.retryTimer);
    if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
    this.retryTimer = null;
    this.heartbeatTimer = null;
  }

  private addWindowListeners(): void {
    if (typeof window === "undefined" || typeof document === "undefined") return;
    const onVisible = () => {
      if (document.visibilityState !== "visible") return;
      if (this.socket?.readyState === OPEN) this.send("get_timer");
      else this.reconnectNow();
    };
    const onOnline = () => this.reconnectNow();
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("online", onOnline);
    this.removeWindowListeners = () => {
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("online", onOnline);
    };
  }
}

export const timerConnection = new TimerConnection({
  getToken: getAccessToken,
  url: () => apiUrl.replace(/^http/, "ws"),
});
