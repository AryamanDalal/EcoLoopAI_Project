# EcoLoop frontend

Next.js 15 (App Router) client for EcoLoop, written in TypeScript with Tailwind CSS v4. It talks only to the FastAPI backend and keeps the session JWT in the browser. Design notes are in [doc/technical_docs/frontend.md](../doc/technical_docs/frontend.md); environment variables are described in [doc/app_maintenance/Configuration.md](../doc/app_maintenance/Configuration.md).

## Scripts

Requires Node.js 20 or newer (`engines` in `package.json`; CI and Docker use 22).

| Command                                   | What it does                                                                                                                                                                                                                                                           |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `npm install`                             | Install dependencies (`npm ci` in CI and Docker).                                                                                                                                                                                                                      |
| `npm run dev`                             | Development server on <http://localhost:3000>; `/api/v1/*` is proxied to `http://127.0.0.1:8000` unless `API_PROXY_TARGET` says otherwise.                                                                                                                             |
| `npm run build`                           | Production build (standalone output for the Docker image).                                                                                                                                                                                                             |
| `npm start`                               | Serve the production build.                                                                                                                                                                                                                                            |
| `npm run lint` / `npm run lint:fix`       | ESLint (Next core-web-vitals + TypeScript presets plus the house rules).                                                                                                                                                                                               |
| `npm run typecheck`                       | `tsc --noEmit`.                                                                                                                                                                                                                                                        |
| `npm run format` / `npm run format:check` | Prettier write / check. `.prettierignore` excludes `.next`, `public/`, `package-lock.json` and test artifacts.                                                                                                                                                         |
| `npm run test:e2e`                        | Playwright suite in `e2e/`. Run `npm run build` first and `npx playwright install` once: the config starts `next start` on `127.0.0.1:3100` and every API call is mocked with `page.route`, so no backend is needed. CI runs `npx playwright test --project=chromium`. |

CI (`.github/workflows/ci.yml`) runs `prettier --check`, `lint`, `typecheck`, `build` and the chromium e2e job on every push and pull request to `main`.

## Configuration

Copy `.env.example` to `.env.local`. All values are read at build time, so a change needs a rebuild.

| Variable                         | Purpose                                                                                                                                                     |
| -------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `NEXT_PUBLIC_API_URL`            | Absolute API base URL including `/api/v1`. Leave unset locally (same-origin `/api/v1` through the dev proxy); set it when the backend is on another origin. |
| `NEXT_PUBLIC_FALLBACK_API_URL`   | Optional second origin probed only off-localhost when same-origin `/api/v1` does not answer. No default.                                                    |
| `NEXT_PUBLIC_VIDEO_CDN_BASE_URL` | Bucket base URL for the `/background-player` media.                                                                                                         |
| `API_PROXY_TARGET`               | Backend origin for the `/api/v1` rewrite in `next.config.ts`; read by `next build` and `next dev`. The Dockerfile passes it as a build arg.                 |

`src/lib/config.ts` explains how the API URL is resolved at runtime.

## Routes

| Route                                                    | Page                                                              |
| -------------------------------------------------------- | ----------------------------------------------------------------- |
| `/`                                                      | Landing page (hero video, help and mission sections).             |
| `/login`, `/register`, `/verify-email`, `/accept-invite` | Account flows; the last two consume `?token=` from emailed links. |
| `/contact`                                               | Public contact form.                                              |
| `/background-player`                                     | Demo of the MSE streaming background video player.                |
| `/tool/landing`                                          | Tool hub (Generate, Upload, Rate cards). Protected.               |
| `/tool`                                                  | Image generation. Protected.                                      |
| `/tool/upload`                                           | Community image upload. Protected.                                |
| `/tool/rating`                                           | Rating gallery. Protected.                                        |
| `/tool/train`                                            | LoRA import, training, retraining and jobs. Protected.            |
| `/profile`                                               | Profile view and edit. Protected.                                 |

Protected pages wrap their content in `ProtectedRoute`, which redirects to `/login?redirect=<path>`.

## Code conventions

- TypeScript `strict`; imports use the `@/` alias for `src/`.
- Prettier: 4-space indent, double quotes, semicolons, trailing commas (es5), 100-column lines. ESLint mirrors the indent/quotes/semicolon rules; run `npm run format` before committing.
- Functional components only; pages are client components (`"use client"`) because the session lives in `localStorage`.
- Every module starts with a `//` header comment (after `"use client"`, before imports) explaining its purpose and any non-obvious decision. Exported functions with a real contract get a short JSDoc block.
- Components: `src/components/{atoms,molecules,organisms}/`. A component with a types file or several exports lives in a folder `Name/` with `Name.tsx`, `Name.types.ts` and an `index.ts` barrel; a single-export component may be a flat `Name.tsx`. Page-level subsystems (`BackgroundVideoPlayer`, `NotebookLoader`, `SlotMachineIntro`, `ErrorBoundary`, `ProtectedRoute`, `ConditionalFooter`) sit directly under `src/components/`; providers under `src/components/providers/`.
- Tailwind utilities for styling; design tokens live in the `@theme` block of `src/app/globals.css` (there is no `tailwind.config.ts`).
- Fonts: Aileron is bundled under `src/app/fonts/` (CC0, see its README); Caveat comes from `next/font/google` at build time.

## Key modules

| Path                                                                | Purpose                                                                                      |
| ------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `src/lib/api.ts`                                                    | Typed API client (`apiService`), `ApiError` with request id, `formatApiError`.               |
| `src/lib/auth.ts`                                                   | Bearer-token storage, `withAuthHeaders`, `getSafeRedirectPath`.                              |
| `src/lib/config.ts`                                                 | API base URL resolution and probing.                                                         |
| `src/lib/sse.ts`                                                    | Authenticated Server-Sent Events client over `fetch`.                                        |
| `src/lib/streaming/`                                                | MSE loader, timing worker and types for the background player.                               |
| `src/hooks/useImageGenerationSSE.ts`, `src/hooks/useTrainingSSE.ts` | Live generation and training updates with polling fallbacks.                                 |
| `src/components/providers/AuthSessionProvider.tsx`                  | Session context (`status`, `session`, `signOut`).                                            |
| `src/data/species.tsx`                                              | The selectable whale species; `common` must match the backend's `whale_species.common_name`. |
| `src/types/`                                                        | Mirrors of the backend response schemas (`lora.ts`, `user.ts`).                              |

## Docker

`Dockerfile` builds a standalone Next.js server in three stages (`node:22-alpine`). `NEXT_PUBLIC_API_URL` and `API_PROXY_TARGET` are build args; the root `docker-compose.yaml` sets them to `/api/v1` and `http://backend:8000`. See [doc/app_maintenance/Deployment.md](../doc/app_maintenance/Deployment.md).
