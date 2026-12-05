FROM node:22 AS builder
WORKDIR /repo

RUN corepack enable

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/ ./apps/web/
COPY packages/ ./packages/
RUN pnpm install --frozen-lockfile

COPY . .
ARG BUILD_ENV=production
RUN mv tsconfig.web-build.json tsconfig.json && \
    pnpm exec dotenv -e .env.${BUILD_ENV} -- sh -c \
        "pnpm --filter ./packages/config build && pnpm --filter @focusdive/webapp build"

FROM nginx:alpine

COPY --from=builder /repo/apps/web/dist /usr/share/nginx/html
COPY apps/web/nginx/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
