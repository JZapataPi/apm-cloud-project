# Cremia MES frontend: Vite build (node) served by nginx.
#
# VITE_API_URL is baked into the bundle at build time. Leave it empty (default)
# so the SPA calls the API on its own origin and nginx proxies /api to
# mes-backend:8000; set it (e.g. http://localhost:8000) to call the API directly.

# ---- build stage ----------------------------------------------------------
FROM node:20-alpine AS build
WORKDIR /app

COPY package.json package-lock.json* ./
# npm ci needs a lockfile; fall back to npm install when none is committed.
RUN if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi

COPY . .

ARG VITE_API_URL=""
ARG VITE_SCADA_URL="http://localhost:1880"
ENV VITE_API_URL=${VITE_API_URL} \
    VITE_SCADA_URL=${VITE_SCADA_URL}
RUN npm run build

# ---- runtime stage --------------------------------------------------------
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
