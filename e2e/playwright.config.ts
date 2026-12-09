import { defineConfig, devices } from "@playwright/test";

// The suite builds the apps itself into e2e/.output so it never touches
// apps/*/dist. The API base URL comes from packages/config (baked in by
// `pnpm config:build`), so run that first. No backend is needed: every API
// and WebSocket call is answered by fixtures/api.ts.
const WEB_PORT = 4173;
const WEB_OUT = "../../e2e/.output/web"; // relative to apps/web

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
      use: { ...devices["Desktop Chrome"], baseURL: `http://127.0.0.1:${WEB_PORT}` },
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
      `pnpm --dir ../apps/web exec vite build --outDir ${WEB_OUT} --emptyOutDir --logLevel warn` +
      ` && pnpm --dir ../apps/web exec vite preview --outDir ${WEB_OUT} --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
    url: `http://127.0.0.1:${WEB_PORT}`,
    // Keep Sentry off so a placeholder DSN in .env cannot log errors.
    env: { VITE_SENTRY_DSN: "" },
    reuseExistingServer: !process.env.CI,
    timeout: 180_000,
  },
});
