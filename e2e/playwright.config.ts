import { defineConfig, devices } from "@playwright/test";
import { BUILD_ENV, WEB_ORIGIN } from "./vite/shared";

// The suite builds the apps itself into e2e/.output, so it never touches
// apps/*/dist, and with its own env (vite/shared.ts), so it does not depend on
// .env or `pnpm config:build`. No backend is needed: every API and WebSocket
// call is answered by fixtures/api.ts.
const WEB_PORT = new URL(WEB_ORIGIN).port;
const WEB_OUT = "../../e2e/.output/web"; // relative to apps/web
const VITE_WEB = "--config ../../e2e/vite/web.config.ts";

export default defineConfig({
  testDir: "./tests",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: process.env.CI ? 2 : undefined,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    trace: "off",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "web",
      testMatch: "web/**/*.spec.ts",
      use: { ...devices["Desktop Chrome"], baseURL: WEB_ORIGIN },
    },
    {
      name: "extension-build",
      testMatch: "extension/build.setup.ts",
    },
    {
      name: "extension",
      testMatch: "extension/**/*.spec.ts",
      dependencies: ["extension-build"],
    },
  ],
  webServer: {
    command:
      `pnpm --dir ../apps/web exec vite build ${VITE_WEB} --outDir ${WEB_OUT} --emptyOutDir --logLevel warn` +
      ` && pnpm --dir ../apps/web exec vite preview ${VITE_WEB} --outDir ${WEB_OUT} --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
    url: WEB_ORIGIN,
    env: BUILD_ENV,
    reuseExistingServer: !process.env.CI,
    timeout: 180_000,
  },
});
