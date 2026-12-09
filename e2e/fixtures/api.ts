import type { BrowserContext, Page, Request, Route } from "@playwright/test";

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

function corsHeaders(request: Request): Record<string, string> {
  const origin = request.headers()["origin"] ?? "*";
  return {
    "access-control-allow-origin": origin,
    "access-control-allow-credentials": "true",
    "access-control-allow-headers": "authorization, content-type",
    "access-control-allow-methods": "GET, POST, PUT, OPTIONS",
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

  // Match on the path only, so the suite works whatever VITE_API_URL was baked in.
  await target.route(/^https?:\/\/[^/]+\/v1\//, async (route: Route) => {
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

  // The timer socket: answer get_timer and echo timer_data back as
  // timer_updated, like the real server does.
  await target.routeWebSocket(/\/ws\/timer/, (ws) => {
    let timer: Json = { mode: "focus", isRunning: false, endsAt: null, remainingTime: 25 * 60 * 1000 };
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
