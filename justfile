[parallel]
dev: web api

web:
    pnpm config:build && pnpm web:dev

api:
    cd apps/api && uv run fastapi dev src/focusdive_api/main.py

# Docker Compose (local development with hot-reload)
compose:
    docker compose up --watch

compose-build:
    docker compose build

compose-down:
    docker compose down

compose-logs:
    docker compose logs -f

[parallel]
lint: lint-backend lint-frontend

lint-backend:
    cd apps/api && uv run ruff check .

lint-frontend:
    pnpm lint

lint-fix: lint-backend-fix lint-frontend-fix

lint-backend-fix:
    cd apps/api && uv run ruff check --fix .

lint-frontend-fix:
    pnpm lint:fix

[parallel]
test: test-backend test-frontend

test-backend:
    cd apps/api && uv run pytest -q

test-frontend:
    pnpm test

typecheck:
    pnpm typecheck

fmt: fmt-backend lint-frontend-fix

fmt-backend:
    cd apps/api && uv run ruff format . && uv run ruff check --fix .

openapi:
    pnpm openapi:generate && pnpm openapi:convert

betterleaks:
    betterleaks dir .

betterleaks-git:
    betterleaks git .

build-frontend env="production":
    docker build \
      --build-arg BUILD_ENV={{env}} \
      -t ghcr.io/rafaelhdr/focus-dive-frontend:{{env}} \
      -f apps/web/docker/Dockerfile \
      .

push-frontend env="production":
    docker push ghcr.io/rafaelhdr/focus-dive-frontend:{{env}}
