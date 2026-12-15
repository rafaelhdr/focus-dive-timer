import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const post = vi.fn();
vi.mock("@focusdive/api-client", () => ({ fdFetch: { POST: post } }));
vi.mock("@focusdive/config", () => ({ apiUrl: "https://api.example.test" }));

class FakeWebSocket {
  static OPEN = 1;
  static instances: FakeWebSocket[] = [];
  readyState = 0;
  onopen: (() => void) | null = null;
  onerror: ((err: unknown) => void) | null = null;
  constructor(public url: string) {
    FakeWebSocket.instances.push(this);
    queueMicrotask(() => {
      this.readyState = FakeWebSocket.OPEN;
      this.onopen?.();
    });
  }
  close() {
    this.readyState = 3;
  }
}

describe("socketClient", () => {
  beforeEach(() => {
    vi.resetModules();
    post.mockReset();
    FakeWebSocket.instances = [];
    vi.stubGlobal("WebSocket", FakeWebSocket);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("connects with a fresh ticket on every (re)connect, never the token", async () => {
    post
      .mockResolvedValueOnce({ data: { ticket: "t1", expires_in: 30 } })
      .mockResolvedValueOnce({ data: { ticket: "t2", expires_in: 30 } });
    const { getTimerSocket, reconnectTimerSocket } = await import("./socketClient");

    await getTimerSocket();
    await reconnectTimerSocket();

    expect(post).toHaveBeenCalledWith("/v1/users/ws-ticket");
    expect(FakeWebSocket.instances.map((s) => s.url)).toEqual([
      "wss://api.example.test/ws/timer?ticket=t1",
      "wss://api.example.test/ws/timer?ticket=t2",
    ]);
  });

  it("fails without opening a socket when no ticket is issued", async () => {
    post.mockResolvedValueOnce({ error: { detail: "Invalid token" } });
    const { getTimerSocket } = await import("./socketClient");

    await expect(getTimerSocket()).rejects.toThrow(/ticket/);
    expect(FakeWebSocket.instances).toEqual([]);
  });
});
