import { test as base, chromium, expect, type BrowserContext, type Page } from "@playwright/test";
import path from "node:path";
import { mockApi, TOKENS, type ApiMock } from "./api";

export const EXTENSION_DIR = path.resolve(import.meta.dirname, "../.output/extension");

type ExtensionFixtures = {
  context: BrowserContext;
  extensionId: string;
  api: ApiMock;
  /** Opens the action popup (index.html) as a regular tab. */
  openPopup: () => Promise<Page>;
  /** Stores tokens in chrome.storage.local, as a completed login would. */
  logIn: () => Promise<void>;
};

export const test = base.extend<ExtensionFixtures>({
  // MV3 extensions need a persistent context. The "chromium" channel uses the
  // full browser in new headless mode, which (unlike headless shell) loads extensions.
  // eslint-disable-next-line no-empty-pattern -- Playwright requires a destructured first argument
  context: async ({}, use) => {
    const context = await chromium.launchPersistentContext("", {
      channel: "chromium",
      headless: true,
      args: [`--disable-extensions-except=${EXTENSION_DIR}`, `--load-extension=${EXTENSION_DIR}`],
    });
    await use(context);
    await context.close();
  },
  extensionId: async ({ context }, use) => {
    const worker = context.serviceWorkers()[0] ?? (await context.waitForEvent("serviceworker"));
    await use(new URL(worker.url()).host);
  },
  api: [async ({ context }, use) => use(await mockApi(context)), { auto: true }],
  openPopup: async ({ context, extensionId }, use) => {
    await use(async () => {
      const page = await context.newPage();
      await page.goto(`chrome-extension://${extensionId}/index.html`);
      return page;
    });
  },
  logIn: async ({ context }, use) => {
    await use(async () => {
      const worker = context.serviceWorkers()[0] ?? (await context.waitForEvent("serviceworker"));
      await worker.evaluate(
        (t) => chrome.storage.local.set({ focus_dive_access_token: t.access_token, focus_dive_refresh_token: t.refresh_token }),
        TOKENS,
      );
    });
  },
});

export { expect };

declare const chrome: { storage: { local: { set: (items: Record<string, string>) => Promise<void> } } };
