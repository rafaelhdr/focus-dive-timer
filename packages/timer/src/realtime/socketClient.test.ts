import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@focusdive/config", () => ({ apiUrl: "http://api.test" }));
vi.mock("@focusdive/auth-token", () => ({ getAccessToken: async () => "tok" }));
vi.mock("@focusdive/auth", () => ({ useAuthStore: {} }));

import { BACKOFF_BASE_MS, HEARTBEAT_MS, PENDING_MAX_AGE_MS, TimerConnection } from "./socketClient";
import { onServerTimer } from "./channel";
import { bindConnectionToAuth } from "./useTimerRealtime";

class FakeSocket {
  readyState: 0 | 1 | 2 | 3 = 0;
  sent: Array<{ event: string; data?: unknown }> = [];
  onopen: ((ev: Event) => unknown) | null = null;
  onclose: ((ev: CloseEvent) => unknown) | null = null;
  onmessage: ((ev: MessageEvent) => unknown) | null = null;
  constructor(public url: string) {}
  send(raw: string) {
    this.sent.push(JSON.parse(raw));
  }
  close() {
    this.readyState = 3;
    this.onclose?.({} as CloseEvent);
  }
  // test helpers
  open() {
    this.readyState = 1;
    this.onopen?.({} as Event);
  }
  receive(msg: unknown) {
    this.onmessage?.({ data: JSON.stringify(msg) } as MessageEvent);
  }
  drop() {
    this.close();
  }
}

function makeConnection(token: string | null = "tok") {
  const sockets: FakeSocket[] = [];
  const conn = new TimerConnection({
    getToken: async () => token,
    url: () => "ws://api.test",
    createSocket: (url) => {
      const s = new FakeSocket(url);
      sockets.push(s);
      return s;
    },
    random: () => 1, // no jitter: delay = full exponential step
  });
  return { conn, sockets };
}

function makeAuth(initial: boolean) {
  let state = { isAuthenticated: initial };
  const subs = new Set<(s: typeof state) => void>();
  return {
    getState: () => state,
    subscribe: (cb: (s: typeof state) => void) => {
      subs.add(cb);
      return () => subs.delete(cb);
    },
    set(isAuthenticated: boolean) {
      state = { isAuthenticated };
      subs.forEach((cb) => cb(state));
    },
  };
}

const TIMER = { mode: "focus", isRunning: true, endsAt: 4_000_000_000_000, remainingTime: null };

describe("TimerConnection", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("connects only after login and closes on logout", async () => {
    const { conn, sockets } = makeConnection();
    const auth = makeAuth(false);
    const unbind = bindConnectionToAuth(conn, auth);

    await vi.runAllTimersAsync();
    expect(sockets).toHaveLength(0);

    auth.set(true); // SPA login after the app mounted
    await vi.advanceTimersByTimeAsync(0);
    expect(sockets).toHaveLength(1);
    expect(sockets[0].url).toBe("ws://api.test/ws/timer?token=tok");
    sockets[0].open();
    expect(sockets[0].sent).toEqual([{ event: "get_timer" }]);

    auth.set(false);
    expect(sockets[0].readyState).toBe(3);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(sockets).toHaveLength(1); // no reconnect after logout

    unbind();
  });

  it("skips pushes while logged out instead of throwing", () => {
    const { conn, sockets } = makeConnection();
    expect(() => conn.send("timer_data", TIMER)).not.toThrow();
    expect(sockets).toHaveLength(0);
  });

  it("reconnects with exponential backoff and keeps listeners across reconnects", async () => {
    const { conn, sockets } = makeConnection();
    const received: unknown[] = [];
    onServerTimer(conn, (d) => received.push(d));

    conn.start();
    await vi.advanceTimersByTimeAsync(0);
    sockets[0].open();
    sockets[0].receive({ event: "timer_state", data: TIMER });

    // Network blip: the socket closes and fails to come back a few times.
    sockets[0].drop();
    await vi.advanceTimersByTimeAsync(BACKOFF_BASE_MS - 1);
    expect(sockets).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(sockets).toHaveLength(2);

    sockets[1].drop();
    await vi.advanceTimersByTimeAsync(2 * BACKOFF_BASE_MS - 1);
    expect(sockets).toHaveLength(2);
    await vi.advanceTimersByTimeAsync(1);
    expect(sockets).toHaveLength(3);

    // Reopened: resubscribes with get_timer, and the old listener still fires.
    sockets[2].open();
    expect(sockets[2].sent).toEqual([{ event: "get_timer" }]);
    sockets[2].receive({ event: "timer_updated", data: { ...TIMER, endsAt: 456 } });
    expect(received).toEqual([TIMER, { ...TIMER, endsAt: 456 }]);

    // A successful open resets the backoff.
    sockets[2].drop();
    await vi.advanceTimersByTimeAsync(BACKOFF_BASE_MS);
    expect(sockets).toHaveLength(4);
    conn.stop();
  });

  it("flushes the latest push made while disconnected, then resyncs", async () => {
    const { conn, sockets } = makeConnection();
    conn.start();
    conn.send("timer_data", { ...TIMER, endsAt: 1 });
    conn.send("timer_data", TIMER);
    await vi.advanceTimersByTimeAsync(0);
    sockets[0].open();
    expect(sockets[0].sent).toEqual([{ event: "timer_data", data: TIMER }, { event: "get_timer" }]);
    conn.stop();
  });

  it("heartbeats with ping (not get_timer) and ignores the server's reply", async () => {
    const { conn, sockets } = makeConnection();
    const received: unknown[] = [];
    onServerTimer(conn, (d) => received.push(d));
    conn.start();
    await vi.advanceTimersByTimeAsync(0);
    sockets[0].open();
    await vi.advanceTimersByTimeAsync(HEARTBEAT_MS * 2);
    expect(sockets[0].sent.map((m) => m.event)).toEqual(["get_timer", "ping", "ping"]);
    // Today's server answers ping with error/unknown_event: never applied as timer state.
    sockets[0].receive({ event: "error", data: { message: "unknown_event" } });
    expect(received).toEqual([]);
    conn.stop();
  });

  it("drops a queued push older than the max age on reconnect", async () => {
    const { conn, sockets } = makeConnection();
    conn.start();
    await vi.advanceTimersByTimeAsync(0);
    sockets[0].open();
    sockets[0].drop();
    conn.send("timer_data", TIMER); // queued while disconnected
    await vi.advanceTimersByTimeAsync(PENDING_MAX_AGE_MS + 1);
    // still offline: every reconnect attempt fails until now
    for (const s of sockets.slice(1)) s.drop();
    await vi.advanceTimersByTimeAsync(BACKOFF_BASE_MS * 64);
    const last = sockets.at(-1)!;
    last.open();
    expect(last.sent).toEqual([{ event: "get_timer" }]);
    conn.stop();
  });

  it("drops a queued push whose session already ended", async () => {
    const { conn, sockets } = makeConnection();
    conn.start();
    conn.send("timer_data", { ...TIMER, endsAt: Date.now() + 1_000 });
    await vi.advanceTimersByTimeAsync(2_000);
    sockets[0].open();
    expect(sockets[0].sent).toEqual([{ event: "get_timer" }]);
    conn.stop();
  });

  it("retries without opening a socket while no token is available", async () => {
    const { conn, sockets } = makeConnection(null);
    conn.start();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(sockets).toHaveLength(0);
    conn.stop();
  });

  it("ignores invalid timer payloads and non-timer events", async () => {
    const { conn, sockets } = makeConnection();
    const received: unknown[] = [];
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    onServerTimer(conn, (d) => received.push(d));
    conn.start();
    await vi.advanceTimersByTimeAsync(0);
    sockets[0].open();
    sockets[0].receive({ event: "timer_updated", data: { mode: "nap" } });
    sockets[0].receive({ event: "error", data: { message: "unknown_event" } });
    sockets[0].onmessage?.({ data: "not json" } as MessageEvent);
    // legacy snake_case is still accepted
    sockets[0].receive({ event: "timer_state", data: { mode: "break", is_running: false, ends_at: null, remaining_time: 5 } });
    expect(received).toEqual([{ mode: "break", isRunning: false, endsAt: null, remainingTime: 5 }]);
    warn.mockRestore();
    conn.stop();
  });
});
