import { apiUrl } from "@focusdive/config";
import { fdFetch } from "@focusdive/api-client";

let socket: WebSocket | null = null;
let connecting: Promise<WebSocket> | null = null;

async function fetchWsTicket(): Promise<string> {
  const { data, error } = await fdFetch.POST("/v1/users/ws-ticket");
  if (error || !data) {
    throw new Error("Not authenticated: could not get a WebSocket ticket");
  }
  return data.ticket;
}

export async function getTimerSocket(): Promise<WebSocket> {
  if (socket && socket.readyState === WebSocket.OPEN) return socket;
  if (connecting) return connecting;

  connecting = (async () => {
    // A fresh single-use ticket per (re)connect keeps the access token out of the URL
    // (proxies and access logs record it). Tickets expire after ~30 s.
    const ticket = await fetchWsTicket();

    const wsUrl = apiUrl.replace(/^http/, "ws");
    const s = new WebSocket(`${wsUrl}/ws/timer?ticket=${encodeURIComponent(ticket)}`);

    await new Promise<void>((resolve, reject) => {
      s.onopen = () => resolve();
      s.onerror = (err) => reject(err);
    });

    socket = s;
    return s;
  })().finally(() => {
    connecting = null;
  });

  return connecting;
}

export function disconnectTimerSocket(): void {
  socket?.close();
  socket = null;
  connecting = null;
}

export async function reconnectTimerSocket(): Promise<WebSocket> {
  disconnectTimerSocket();
  return getTimerSocket();
}

export function getExistingTimerSocket(): WebSocket | null {
  return socket;
}

