import { test as base, expect } from "@playwright/test";
import { mockApi, type ApiMock } from "./api";

// Third-party scripts in apps/web/index.html (analytics etc.) and the Google
// Fonts stylesheet. Answer them empty so tests never depend on the internet.
const THIRD_PARTY = /^https:\/\/(cloud\.umami\.is|cdn\.gpteng\.co|fonts\.googleapis\.com)\//;

export const test = base.extend<{ api: ApiMock; consoleErrors: string[] }>({
  // Auto: every web test runs against the fake API, with third parties stubbed.
  api: [
    async ({ page }, use) => {
      const api = await mockApi(page);
      // After mockApi, so this wins over its catch-all that aborts other hosts.
      await page.route(THIRD_PARTY, (route) =>
        route.fulfill({
          status: 200,
          contentType: route.request().resourceType() === "stylesheet" ? "text/css" : "text/javascript",
          body: "",
        }),
      );
      await use(api);
    },
    { auto: true },
  ],
  consoleErrors: async ({ page }, use) => {
    const errors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") errors.push(msg.text());
    });
    page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
    await use(errors);
  },
});

export { expect };
