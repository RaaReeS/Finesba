# syntax=docker/dockerfile:1
# Imagen del frontend de Finesba (salida "standalone" de Next.js).
FROM node:24-alpine AS deps
WORKDIR /app
RUN corepack enable
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

FROM node:24-alpine AS build
WORKDIR /app
RUN corepack enable
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# Las variables NEXT_PUBLIC_* se incrustan en el bundle durante la compilación.
ARG NEXT_PUBLIC_SUPABASE_URL
ARG NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
ENV NEXT_TELEMETRY_DISABLED=1 NEXT_OUTPUT_STANDALONE=1
RUN pnpm build

FROM node:24-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup -S -g 10001 finesba && adduser -S -u 10001 -G finesba finesba
COPY --from=build --chown=finesba:finesba /app/.next/standalone ./
COPY --from=build --chown=finesba:finesba /app/.next/static ./.next/static
COPY --from=build --chown=finesba:finesba /app/public ./public
USER finesba
EXPOSE 3000
CMD ["node", "server.js"]
