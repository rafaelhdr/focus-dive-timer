# FocusDive Timer

Block distractions and enable deep work with a Pomodoro-style timer.

**[focusdive.app](https://focusdive.app)** · [Chrome extension](https://chromewebstore.google.com/detail/focusdive-pomodoro-timer/klihekakgnmpmpmmgkiiikbgmblcfknl) · [Firefox extension](https://addons.mozilla.org/en-US/firefox/addon/focus-dive-extension/)

## Requirements

- Node.js 22 (see `.nvmrc`; `nvm use` / `fnm use`)
- pnpm 10 (`corepack enable` picks the pinned version)
- [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/) for the API and the recipes below

## Setup

```bash
pnpm install
cp .env.example .env  # fill in your values
pnpm web:dev          # http://localhost:8080
```

## Checks

```bash
just test       # API pytest + frontend tests
just typecheck  # tsc for the whole monorepo
just lint       # ruff + eslint
just fmt        # ruff format + ruff --fix + eslint --fix
```

## Build extension

```bash
pnpm extension:build:chrome
pnpm extension:build:firefox
```

The output is in `apps/extension/dist/`. It is bundled and minified (not obfuscated) by
Vite. For an unminified build to debug, run
`BUILD_TARGET=extension pnpm --filter @focusdive/extension build --mode development`.

### Source code for add-on reviewers (AMO)

The submitted package is built from this repository with no other inputs:

1. Install Node.js 22 (the version CI uses) and pnpm 10.15.1 (`corepack enable` picks the pinned version).
2. `pnpm install --frozen-lockfile`
3. `cp .env.example .env` and set the `VITE_*` values to the production ones. They end up
   in the public bundle anyway: URLs, the Slack client ID and the Sentry DSN, no secrets.
4. `pnpm config:build && pnpm extension:build:firefox`
5. Compare `apps/extension/dist/` with the submitted package.

## Authentication

Email OTP — no password needed.

## License

MIT
