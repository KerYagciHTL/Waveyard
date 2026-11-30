# Builds the Feishin web player from upstream source, adds the Waveyard UI (overlay + patch)
# and serves it with nginx, which also acts as the single entry point for Navidrome and the API.

FROM node:23-alpine AS builder
ARG FEISHIN_VERSION=v1.17.0
RUN apk add --no-cache git
WORKDIR /app
RUN git clone --depth 1 --branch "${FEISHIN_VERSION}" https://github.com/jeffvli/feishin.git .
RUN corepack enable && corepack prepare "$(node -p 'require("./package.json").packageManager')" --activate
# Electron is not needed for the web build, so skip install scripts (no Electron download).
RUN pnpm install --frozen-lockfile --ignore-scripts

COPY patches /waveyard/patches
COPY overlay/ /app/
RUN git apply --verbose /waveyard/patches/*.patch
RUN NODE_OPTIONS=--max-old-space-size=6144 pnpm run build:web

FROM nginxinc/nginx-unprivileged:alpine-slim
COPY --chown=nginx:nginx --from=builder /app/out/web /usr/share/nginx/html
COPY --chown=nginx:nginx --from=builder /app/settings.js.template /etc/nginx/templates/settings.js.template
COPY --chown=nginx:nginx nginx.conf.template /etc/nginx/templates/default.conf.template

ENV SERVER_LOCK=true SERVER_NAME="Waveyard" SERVER_TYPE="navidrome" SERVER_URL="" REMOTE_URL="" \
    LEGACY_AUTHENTICATION="" ANALYTICS_DISABLED="true" PUBLIC_PATH="/" \
    NAVIDROME_UPSTREAM="http://navidrome:4533" API_UPSTREAM="http://api:8000"

EXPOSE 9180
CMD ["nginx", "-g", "daemon off;"]
