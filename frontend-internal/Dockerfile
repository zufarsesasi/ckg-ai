# frontend-internal: Vite SPA build → static files served by nginx on :3000.
# Build context is the repo root (docker-compose `context: .`; root .dockerignore).
# All three VITE_* values are baked in at build time; changing one = rebuild.
FROM node:22-alpine AS deps
WORKDIR /app
RUN npm install -g corepack@latest && corepack enable && corepack prepare pnpm@10.33.0 --activate
COPY frontend-internal/package.json frontend-internal/pnpm-lock.yaml frontend-internal/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

FROM node:22-alpine AS builder
WORKDIR /app
RUN npm install -g corepack@latest && corepack enable && corepack prepare pnpm@10.33.0 --activate
COPY --from=deps /app/node_modules ./node_modules
COPY frontend-internal/ ./
# compose maps the existing .env names (NEXT_PUBLIC_*) onto these.
ARG VITE_API_URL
ENV VITE_API_URL=${VITE_API_URL}
# Default /admin: an empty value would build the app at the root instead.
ARG VITE_BASE_PATH=/admin
ENV VITE_BASE_PATH=${VITE_BASE_PATH}
# Where puskesmas staff sign in (SIMPUS); "/" = SIMPUS root on simpus.app.
ARG VITE_SIMPUS_URL=/
ENV VITE_SIMPUS_URL=${VITE_SIMPUS_URL}
RUN pnpm build
# CSP connect-src needs the API origin when the API is cross-origin; a relative
# VITE_API_URL (same-origin, e.g. /api) yields "" and 'self' covers it.
RUN node -e 'let o="";try{o=new URL(process.env.VITE_API_URL||"").origin}catch{}process.stdout.write(o&&o!=="null"?" "+o:"")' > /app/api_origin

FROM nginx:1.27-alpine AS runner
ARG VITE_BASE_PATH=/admin
COPY frontend-internal/nginx/default.conf.template /tmp/default.conf.template
COPY --from=builder /app/api_origin /tmp/api_origin
RUN case "$VITE_BASE_PATH" in /?*) ;; *) echo "VITE_BASE_PATH must be like /admin (got '$VITE_BASE_PATH')" >&2; exit 1;; esac \
 && BASE_PATH="${VITE_BASE_PATH%/}" API_ORIGIN="$(cat /tmp/api_origin)" \
    envsubst '${BASE_PATH} ${API_ORIGIN}' < /tmp/default.conf.template > /etc/nginx/conf.d/default.conf \
 && rm /tmp/default.conf.template /tmp/api_origin \
 && rm -rf /usr/share/nginx/html/* \
 && nginx -t
COPY --from=builder /app/dist /usr/share/nginx/html${VITE_BASE_PATH}
EXPOSE 3000
