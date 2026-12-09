# ── Stage 1: base ────────────────────────────────────────────────────────────
FROM node:20-alpine AS base

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci --silent

# ── Stage 2: development ──────────────────────────────────────────────────────
FROM base AS development

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev"]

# ── Stage 3: build ────────────────────────────────────────────────────────────
FROM base AS build

ARG VITE_SHOW_DEMO_ACCOUNTS=true
ENV VITE_SHOW_DEMO_ACCOUNTS=$VITE_SHOW_DEMO_ACCOUNTS
COPY . .
RUN npm run build

# ── Stage 4: production (nginx serves the SPA and proxies /api) ──────────────
FROM nginx:alpine AS production
ENV PORT=8080 \
    BACKEND_URL=http://backend:8000 \
    BACKEND_HOST=backend
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
# The nginx image runs envsubst on /etc/nginx/templates/* before starting; only
# PORT, BACKEND_URL and BACKEND_HOST are substituted (NGINX_ENVSUBST_FILTER).
ENV NGINX_ENVSUBST_FILTER="^(PORT|BACKEND_URL|BACKEND_HOST)$"
CMD ["nginx", "-g", "daemon off;"]
