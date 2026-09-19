# Frontend Technical Design

## Overview

The frontend is a Next.js 15 (App Router) application written in TypeScript with Tailwind CSS v4. It is a thin, typed client over the backend API: it never talks to Postgres, Supabase Storage or Replicate directly. See [`frontend/README.md`](../../frontend/README.md) for the day-to-day commands and [Configuration.md](../app_maintenance/Configuration.md) for the environment variables.

## Design Decisions & Justifications

### Client components, not server rendering

**Decision:** the app uses the App Router, but nearly every page is a client component (`"use client"`). Server-side rendering is limited to the static shell (`layout.tsx`) and the `/contact` page, whose form is itself a client component.

**Justification:** the session is a JWT kept in `localStorage` (see [Authentication](#authentication)), so the server never knows who the visitor is and cannot personalise the HTML. There is no public gallery to pre-render; every data view sits behind the login gate. Pages that read search params (`/login`, `/verify-email`, `/accept-invite`) wrap the reader in `<Suspense>` because `useSearchParams` suspends during static prerendering.

### Component organization

**Decision:** reusable UI lives under `src/components/` in three tiers, with an explicit layout rule per tier:

- **Atoms** (`atoms/`) — buttons, inputs, badges. Each atom is a folder `Name/` containing `Name.tsx`, `Name.types.ts` (props and shared unions, when the atom has any) and an `index.ts` barrel that re-exports the component and its public types. Import from `@/components/atoms/Name`.
- **Molecules** (`molecules/`) — small compositions such as `ContactForm`, `ModelSelector`, `Stars`, `TagChip` and `UploadForm`. A molecule with a types file or several exports uses the folder-plus-barrel layout (`ContactForm/`); a single-export molecule may be a flat `Name.tsx` directly under the tier (`Stars.tsx`, `TagChip.tsx`, `UploadForm.tsx`).
- **Organisms** (`organisms/`) — larger compositions. `NavLinkBar/` follows the folder-plus-barrel layout. `organisms/PageSections/` holds the large single-use sections of the home page (`HelpSection`, `MissionSection`) plus the site `Footer`, which is rendered only on `/` through `ConditionalFooter`; these are flat single-export files because nothing else composes them.

Page-level subsystems that are not reusable building blocks (`BackgroundVideoPlayer`, `NotebookLoader`, `SlotMachineIntro`, `ErrorBoundary`, `ProtectedRoute`, `ConditionalFooter`, `SpeciesCard`, `SpeciesList`) live as flat files directly under `src/components/`. `src/components/providers/` holds React context providers (`AuthSessionProvider`).

### Tailwind CSS

**Decision:** utility-first CSS with Tailwind v4. Design tokens (the ocean palette, fonts) are declared in the `@theme` block of `src/app/globals.css`; there is no `tailwind.config.ts`.

**Justification:** avoids maintaining separate stylesheets and naming schemes for one-off styles, keeps the CSS bundle small (unused utilities are dropped at build time) and makes tokens visible in one place.

### State management

**Decision:** React state inside client components plus one context (`AuthSessionProvider`). There is no global store. The only URL state is `?redirect=` on `/login` and `?token=` on `/verify-email` and `/accept-invite`.

**Justification:** every page is a view over server data. Long-running server work (image generation, LoRA training) is observed through Server-Sent Events rather than mirrored into a client store.

### Header comments and JSDoc

Every module starts with a `//` header comment block, placed after `"use client"` (when present) and before the imports, that states what the module is for and any non-obvious decision (for example why login performs a hard navigation, or why `ModelSelector` fetches on open rather than on mount). Exported functions with a non-trivial contract carry a short JSDoc block (`resolveApiUrl`, `createAuthenticatedSSE`). Inline comments are reserved for the *why* of a specific line.

## Architecture

### Routes (`src/app/`)

Each route is a `page.tsx`; `layout.tsx` provides the fonts, the `AuthSessionProvider`, `ErrorBoundary` and `ConditionalFooter`.

| Route | Purpose | Auth |
| --- | --- | --- |
| `/` | Landing page: hero video, help and mission sections. | Public |
| `/login` | Email/password login; honours `?redirect=` (validated by `getSafeRedirectPath`). | Public |
| `/register` | Account creation; shows a "check your email" message instead of redirecting. | Public |
| `/verify-email` | Consumes `?token=` from the verification email. | Public |
| `/accept-invite` | Consumes `?token=` from an admin invitation and lets the user set a password. | Public |
| `/contact` | Public contact form. | Public |
| `/background-player` | Demo of the MSE streaming background video player. | Public |
| `/tool/landing` | Tool hub with the Generate, Upload and Rate cards. | Protected |
| `/tool` | Image generation tool (species picker, tags, LoRA model selector, prompt composer). | Protected |
| `/tool/upload` | Upload form for community images. | Protected |
| `/tool/rating` | Community rating gallery with species filters and 1 to 5 star ratings. | Protected |
| `/tool/train` | LoRA training: import from HuggingFace, train, retrain, live jobs list. | Protected |
| `/profile` | View and edit the signed-in user's profile. | Protected |

There is no admin UI. Admin actions (list, approve and invite users) exist only as backend endpoints; see the Authentication section of [backend.md](backend.md).

Protected routes wrap their content in `ProtectedRoute`, which waits for the session provider to settle and then redirects unauthenticated visitors to `/login?redirect=<current path>`.

### Authentication

- `src/lib/auth.ts` stores the JWT issued by `POST /auth/login` in `localStorage` under `ecoloop_auth_token` and attaches it as an `Authorization: Bearer` header (`withAuthHeaders`). A header is used instead of a cookie because the API may be served from a different origin and because SSE needs the token too. Every write dispatches an `auth-token-changed` event so the provider can re-check the session in the same tab.
- `src/components/providers/AuthSessionProvider.tsx` validates the stored token against `GET /auth/me`, exposes `status`, `session` and `signOut`, and re-validates on token changes and cross-tab `storage` events.
- `src/lib/api.ts` (`apiFetch`, `apiService`) normalises FastAPI `{detail}` errors into `ApiError` (carrying the backend's `X-Request-ID`) and clears the token on a 401 so the provider signs the user out.

### API base URL resolution

`src/lib/config.ts` decides where the API lives once per page load:

1. If `NEXT_PUBLIC_API_URL` was set at build time, it is used verbatim.
2. Otherwise the browser probes same-origin `/api/v1`, which `next.config.ts` rewrites to the backend when `API_PROXY_TARGET` was set at build time (or in `next dev`, where it defaults to `http://127.0.0.1:8000`).
3. Only when the page is not served from localhost and `NEXT_PUBLIC_FALLBACK_API_URL` is set is that second origin probed as well.

No production URL is hardcoded: a deployment that sets neither variable talks only to same-origin `/api/v1`. The probe is an unauthenticated `GET /auth/me`; a JSON answer or an `X-Request-ID` header identifies a real backend.

### Real-time updates

`src/lib/sse.ts` implements an authenticated Server-Sent Events client over `fetch` and `ReadableStream`, because the native `EventSource` cannot send an `Authorization` header. It reconnects with jittered exponential backoff but never on 401. Two hooks consume it:

- `src/hooks/useImageGenerationSSE.ts` — submits `POST /images/generate`, then listens for the generation's events on the shared `/sse/events` stream, polling `GET /images/generation/{id}/status` only if the stream is not open.
- `src/hooks/useTrainingSSE.ts` — keeps the training-jobs list live from `training_update` events, refetching the list when an unknown job appears, and polls as a fallback while the stream is down.

### Background video player

`src/components/BackgroundVideoPlayer.tsx` with `src/lib/streaming/` (`mse-loader.ts`, `timing-worker.ts`, `types.ts`) streams fragmented MP4 clips through Media Source Extensions using bounded `Range` requests against the bucket named by `NEXT_PUBLIC_VIDEO_CDN_BASE_URL`. iOS Safari, which lacks MSE, falls back to native `<video>` playback of whole clips.

## Key Locations

| Path | Contents |
| --- | --- |
| `src/app/` | Routes, `layout.tsx`, `globals.css`, bundled fonts (`fonts/`, see its README for licences). |
| `src/components/` | Atoms, molecules, organisms, providers and the flat page-level subsystems listed above. |
| `src/lib/api.ts` | Typed API client and `formatApiError`. |
| `src/lib/auth.ts` | Token storage, `withAuthHeaders`, `getSafeRedirectPath`. |
| `src/lib/config.ts` | API base URL resolution. |
| `src/lib/sse.ts` | Authenticated SSE client. |
| `src/lib/streaming/` | MSE loader and timing worker for the background player. |
| `src/lib/whaleData.ts` | Decorative species silhouettes and facts for the loader animations (not the selectable species list). |
| `src/data/species.tsx` | The six selectable species; `common` must match the `whale_species.common_name` seed values. |
| `src/hooks/` | `useImageGenerationSSE`, `useTrainingSSE`. |
| `src/types/` | `lora.ts` and `user.ts`, mirrors of the backend response schemas. |
| `e2e/` | Playwright specs; every API call is mocked with `page.route`, so no backend is needed. |
