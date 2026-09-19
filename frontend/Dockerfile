# EcoLoop frontend image: Next.js standalone server, built in three stages.

# --- deps: install ALL dependencies. `next build` needs the devDependencies
# (typescript, tailwind/postcss); the runner stage copies only the standalone
# output, so they never reach the final image.
FROM node:22-alpine AS deps
RUN apk add --no-cache libc6-compat
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci && npm cache clean --force

# --- builder: compile the app. Both values below are baked in at build time:
# NEXT_PUBLIC_API_URL is inlined into the client bundle and API_PROXY_TARGET
# decides whether next.config.ts emits the /api/v1 -> backend rewrite (Next
# evaluates rewrites() during `next build`, not at `next start`).
FROM node:22-alpine AS builder
WORKDIR /app

COPY --from=deps /app/node_modules ./node_modules
COPY . .

ARG NEXT_PUBLIC_API_URL
ARG API_PROXY_TARGET
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
ENV API_PROXY_TARGET=$API_PROXY_TARGET
ENV NEXT_TELEMETRY_DISABLED=1

RUN npm run build

# --- runner: minimal image with just the standalone server, run as non-root.
FROM node:22-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 nextjs

COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs

EXPOSE 3000

ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

CMD ["node", "server.js"]
