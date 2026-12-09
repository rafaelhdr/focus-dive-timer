import { test as base, expect } from "@playwright/test";
import { mockApi, type ApiMock } from "./api";

// Third-party scripts in apps/web/index.html (analytics etc.). Answer them
// with an empty script so tests never depend on the internet.
const THIRD_PARTY = /^https:\/\/(cloud\.umami\.is|cdn\.gpteng\.co)\//;

export const test = base.extend<{ api: ApiMock; consoleErrors: string[] }>({
  // Auto: every web test runs against the fake API, with third parties stubbed.
  api: [
    async ({ page }, use) => {
      await page.route(THIRD_PARTY, (route) =>
        route.fulfill({ status: 200, contentType: "text/javascript", body: "" }),
      );
      await use(await mockApi(page));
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
