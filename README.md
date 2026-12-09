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

## Authentication

Email OTP — no password needed.

## License

MIT
