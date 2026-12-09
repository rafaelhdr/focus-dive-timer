# End-to-end tests

Playwright smoke tests for the web app (`apps/web`) and the Chrome extension
(`apps/extension`). They need no backend: every API call and the timer
WebSocket are answered by a fake API in `fixtures/api.ts`, built from
`packages/api-client/openapi.json`.

## Run

From the repo root:

```bash
pnpm install
pnpm --dir e2e exec playwright install chromium   # once, if Chromium is not installed

pnpm e2e                      # everything
pnpm e2e:web                  # web app only
pnpm e2e:extension            # extension only (the web server still starts)
pnpm e2e:web --headed         # watch it run; any Playwright flag works
```

Traces are off by default. Add `--trace on` when debugging a failure;
screenshots of failed tests are saved in `e2e/test-results/`.

## What happens

- **Web**: Playwright's `webServer` builds `apps/web` into `e2e/.output/web` and
  serves it with `vite preview` on `http://127.0.0.1:4173`. Locally, a server
  already on that port is reused, so stop a stale one if you changed app code.
- **Extension**: the `extension-build` setup project builds the Chrome MV3
  extension into `e2e/.output/extension`. Each test launches Chromium (new
  headless, `channel: "chromium"`) with the extension loaded and opens its popup page.

Builds go to `e2e/.output`, so your `apps/*/dist` folders are not touched.

Both builds use their own env (`vite/shared.ts`), not `.env`: the API is
`http://127.0.0.1:59999`, where nothing listens, and `@focusdive/config` is
compiled from source (`vite/*.config.ts` wrap the apps' Vite configs). So no
`.env` or `pnpm config:build` is needed, and a request the fake API does not
answer can never reach a real API. The fake API also aborts every request to a
host other than 127.0.0.1, except the stubbed third-party scripts and fonts.

## Writing tests

- Import `test`/`expect` from `fixtures/web` or `fixtures/extension`. The fake
  API is installed automatically; use the `api` fixture to read the requests
  the app made or to override a response (`api.on("POST /v1/users/login", ...)`).
- Prefer role, label and text locators. Add an `aria-label` to the app when an
  element has no accessible name, rather than a `data-testid`.
- Use `page.clock` instead of waiting for real time to pass.
