import type { BrowserContext, Page, Request, Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import { API_ORIGIN } from "../vite/shared";

// Fake FocusDive API. Response shapes follow packages/api-client/openapi.json
// (LoginOut, VerifyOut, MeOut, UserPreferencesInOut, SlackPreferencesInOut,
// SlackStatusOut) and the /ws/timer protocol in apps/api/src/focusdive_api/ws/timer.py.

export const TEST_USER = { id: "u_e2e", email: "diver@example.com", is_beta_user: false };
// The app reads `exp` from the access token (packages/auth-token) and refreshes
// expired or malformed ones, so the fakes are unsigned JWTs valid until 2100.
const fakeJwt = (type: string) =>
  ["e30", btoa(JSON.stringify({ type, sub: TEST_USER.email, exp: 4102444800 })), "sig"].join(".");
export const TOKENS = { access_token: fakeJwt("access"), refresh_token: fakeJwt("refresh") };

export const API_PREFERENCES = {
  alarm_sound: "minimalistic",
  focus_beep_enabled: false,
  focus_beep_volume: 50,
  autostart_focus: true,
  autostart_break: true,
  default_focus_duration: 25,
  default_break_duration: 5,
};

type Json = Record<string, unknown>;
type Handler = (request: Request) => { status?: number; body: Json };

export type ApiMock = {
  /** Requests the app made to the API, as "METHOD /path". */
  calls: string[];
  /** JSON bodies the app sent, by "METHOD /path". */
  bodies: Map<string, Json>;
  /** Messages the app sent over the timer WebSocket. */
  wsMessages: Json[];
  /** Override a handler, e.g. to return an error. */
  on: (key: string, handler: Handler) => void;
};

// Mirror the real API's CORS policy, read from its CORSMiddleware setup, so a
// client that sends credentials the server does not allow fails here too.
// TODO(#22): replace with constant false once #22 merges.
const API_MAIN_PY = path.resolve(import.meta.dirname, "../../apps/api/src/focusdive_api/main.py");
const API_ALLOWS_CREDENTIALS = (() => {
  const match = readFileSync(API_MAIN_PY, "utf8").match(
    // Within the add_middleware(CORSMiddleware, ...) call: stop at the next add_middleware(.
    /add_middleware\(\s*CORSMiddleware\s*,(?:(?!add_middleware\()[\s\S])*?\ballow_credentials\s*=\s*(True|False)\b/,
  );
  if (!match) {
    throw new Error(
      `e2e fake API: could not find allow_credentials=True|False in the add_middleware(CORSMiddleware, ...) call in ${API_MAIN_PY}. ` +
        "Update the CORS mirroring in e2e/fixtures/api.ts.",
    );
  }
  return match[1] === "True";
})();

function corsHeaders(request: Request): Record<string, string> {
  const origin = request.headers()["origin"] ?? "*";
  return {
    "access-control-allow-origin": origin,
    ...(API_ALLOWS_CREDENTIALS ? { "access-control-allow-credentials": "true" } : {}),
    "access-control-allow-headers": "authorization, content-type",
    "access-control-allow-methods": "GET, POST, PUT, OPTIONS",
    "access-control-expose-headers": "Retry-After",
  };
}

export async function mockApi(target: Page | BrowserContext): Promise<ApiMock> {
  let preferences: Json = { ...API_PREFERENCES };
  const handlers = new Map<string, Handler>([
    ["POST /v1/users/login", () => ({ body: { message: "Login code sent to your email" } })],
    ["POST /v1/users/verify", () => ({ body: TOKENS })],
    ["POST /v1/users/refresh-token", () => ({ body: TOKENS })],
    ["GET /v1/users/me", () => ({ body: TEST_USER })],
    ["GET /v1/preferences", () => ({ body: preferences })],
    ["PUT /v1/preferences", (req) => {
      preferences = { ...preferences, ...(req.postDataJSON() as Json) };
      return { body: preferences };
    }],
    ["GET /v1/integrations/slack/status", () => ({ body: { is_connected: false } })],
    ["GET /v1/integrations/slack/preferences", () => ({
      body: { slack_enabled: false, slack_dnd_emoji: ":no_bell:", slack_dnd_text: "Focusing" },
    })],
  ]);
  const mock: ApiMock = {
    calls: [],
    bodies: new Map(),
    wsMessages: [],
    on: (key, handler) => void handlers.set(key, handler),
  };

  // Safety net: only the app itself (127.0.0.1) may be reached. Registered
  // first, so the more specific routes registered after it take precedence.
  await target.route(/^https?:\/\/(?!127\.0\.0\.1[:/])/, (route) => route.abort("blockedbyclient"));

  await target.route(`${API_ORIGIN}/v1/**`, async (route: Route) => {
    const request = route.request();
    if (request.method() === "OPTIONS") {
      return route.fulfill({ status: 204, headers: corsHeaders(request) });
    }
    const key = `${request.method()} ${new URL(request.url()).pathname}`;
    mock.calls.push(key);
    if (request.postData()) mock.bodies.set(key, request.postDataJSON() as Json);
    const handler = handlers.get(key);
    const { status = 200, body } = handler ? handler(request) : { status: 404, body: { detail: "Not mocked" } };
    await route.fulfill({ status, headers: corsHeaders(request), json: body });
  });

  // The timer socket: answer get_timer with a new user's timer (DEFAULT_TIMER
  // in apps/api) and echo timer_data back as timer_updated, like the server.
  await target.routeWebSocket(`${API_ORIGIN.replace(/^http/, "ws")}/ws/timer**`, (ws) => {
    let timer: Json = { mode: "focus", isRunning: false, endsAt: null, remainingTime: null };
    ws.onMessage((raw) => {
      const msg = JSON.parse(String(raw)) as { event: string; data?: Json };
      mock.wsMessages.push(msg);
      if (msg.event === "get_timer") {
        ws.send(JSON.stringify({ event: "timer_state", data: timer }));
      } else if (msg.event === "timer_data" && msg.data) {
        timer = msg.data;
        ws.send(JSON.stringify({ event: "timer_updated", data: timer }));
      }
    });
  });

  return mock;
}
