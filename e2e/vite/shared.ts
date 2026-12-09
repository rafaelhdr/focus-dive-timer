import path from "node:path";
import type { UserConfig } from "vite";

// The fake API lives at an unreachable local address, so a request the mock
// does not answer fails instead of reaching a real (or production) API.
export const API_ORIGIN = "http://127.0.0.1:59999";
export const WEB_ORIGIN = "http://127.0.0.1:4173";

/** Env for the e2e builds. Vite reads VITE_* from the process env. */
export const BUILD_ENV = {
  VITE_API_URL: API_ORIGIN,
  VITE_API_DOMAIN: new URL(API_ORIGIN).host,
  VITE_APP_URL: WEB_ORIGIN,
  VITE_SENTRY_DSN: "",
  VITE_DEBUG: "false",
};

// TODO(#23): remove alias once config is source-only.
// Compile @focusdive/config from source so BUILD_ENV is what ends up in the
// bundle, not whatever a previous `pnpm config:build` baked into its dist.
export const e2eOverrides: UserConfig = {
  resolve: {
    alias: {
      "@focusdive/config": path.resolve(import.meta.dirname, "../../packages/config/src/index.ts"),
    },
  },
};
