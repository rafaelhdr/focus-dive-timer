FROM node:22 AS builder
WORKDIR /repo

RUN corepack enable

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/ ./apps/web/
COPY packages/ ./packages/
RUN pnpm install --frozen-lockfile

COPY . .
ARG BUILD_ENV=production
# Optional BuildKit secret: with it, source maps are uploaded to Sentry.
#   docker build --secret id=sentry_auth_token,env=SENTRY_AUTH_TOKEN ...
# Maps are removed from dist either way, so they never reach the nginx image.
RUN --mount=type=secret,id=sentry_auth_token,required=false \
    mv tsconfig.web-build.json tsconfig.json && \
    if [ -f /run/secrets/sentry_auth_token ]; then \
      export SENTRY_AUTH_TOKEN="$(cat /run/secrets/sentry_auth_token)"; \
    fi && \
    pnpm exec dotenv -e .env.${BUILD_ENV} -- sh -c \
        "pnpm --filter ./packages/config build && pnpm --filter @focusdive/webapp build" && \
    find apps/web/dist -name '*.map' -delete

FROM nginx:alpine

COPY --from=builder /repo/apps/web/dist /usr/share/nginx/html
COPY apps/web/nginx/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
