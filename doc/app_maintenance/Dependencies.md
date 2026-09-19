# Dependency Manifest

## Overview

This document lists the primary open-source libraries and tools used by **EcoLoop**. Exact pins are in `backend/requirements.txt` / `backend/requirements-dev.txt` (Python) and `frontend/package.json` / `package-lock.json` (Node); those files, not this page, are authoritative. Licenses of the bundled fonts, the vendored training script and the AI models are in the repository's third-party notices.

## Backend (Python 3.11)

Runtime dependencies from `requirements.txt`. torch is installed from the PyTorch CPU wheel index on Linux (`--extra-index-url https://download.pytorch.org/whl/cpu`) so the image does not carry CUDA libraries; CLIP scoring runs on CPU.

| Library | Version | License | Purpose |
| --- | --- | --- | --- |
| **FastAPI** | `0.119.1` | MIT | Web framework, OpenAPI docs. |
| **Uvicorn** | `0.38.0` | BSD-3-Clause | ASGI server. |
| **Pydantic** | `2.12.3` | MIT | Request/response and row models. |
| **pydantic-settings** | `2.11.0` | MIT | Typed settings from the environment and `.env`. |
| **email-validator** | `2.2.0` | Unlicense | `EmailStr` validation for Pydantic. |
| **python-multipart** | `0.0.12` | Apache-2.0 | Multipart form parsing for uploads. |
| **python-jose[cryptography]** | `3.5.0` | MIT | JWT signing and verification. |
| **bcrypt** | `5.0.0` | Apache-2.0 | Password hashing. |
| **SQLAlchemy[asyncio]** | `2.0.41` | MIT | Async ORM for the `auth_users` table. |
| **psycopg[binary]** | `3.2.3` | LGPL-3.0 | PostgreSQL driver for SQLAlchemy. |
| **supabase** (+ `supabase-auth`, `supabase-functions`, `storage3`, `postgrest`, `realtime`) | `2.24.0` | MIT | PostgREST client and Storage API for every other table. |
| **replicate** | `1.0.7` | Apache-2.0 | Replicate SDK: generation, training, model creation. |
| **huggingface_hub** | `0.36.2` | Apache-2.0 | Validating and importing LoRA repositories; model downloads. |
| **transformers** | `4.57.1` | Apache-2.0 | Runs the CLIP model (`openai/clip-vit-base-patch32`) for image screening. |
| **torch** | `2.10.0` (CPU build) | BSD-3-Clause | Tensor runtime for CLIP and the centroid scripts. |
| **numpy** | `2.3.5` | BSD-3-Clause | Array conversion between torch and transformers. |
| **Pillow** | `11.1.0` | MIT-CMU (HPND) | Image decoding for CLIP and uploads. |
| **requests** | `2.32.3` | Apache-2.0 | Image downloads, Replicate REST calls, Resend API. |
| **python-dotenv** | `1.1.0` | BSD-3-Clause | `.env` loading (used through pydantic-settings). |

Development and CI tooling from `requirements-dev.txt`:

| Tool | Version | License | Purpose |
| --- | --- | --- | --- |
| **black** | `24.10.0` | MIT | Formatter; CI runs `black --check .`. |
| **pylint** | `3.3.5` | GPL-2.0-or-later | Linter (settings in `pyproject.toml`). |
| **pytest** | `8.4.2` | MIT | Test runner. |
| **pytest-asyncio** | `1.2.0` | Apache-2.0 | Async test support. |

## Frontend (Node.js 20+)

Runtime dependencies from `package.json`:

| Library | Version | License | Purpose |
| --- | --- | --- | --- |
| **Next.js** | `15.5.25` | MIT | React framework (App Router), build and server. |
| **React** / **react-dom** | `19.1.2` | MIT | UI library. |
| **Framer Motion** | `12.x` | MIT | Landing-page reveal and scroll animations, nav bar and mission section transitions. |

Development dependencies:

| Tool | Version | License | Purpose |
| --- | --- | --- | --- |
| **TypeScript** | `5.9.3` | Apache-2.0 | Type checking (`npm run typecheck`). |
| **Tailwind CSS** / **@tailwindcss/postcss** | `4.x` | MIT | Utility CSS; tokens in `src/app/globals.css`. |
| **ESLint** / **eslint-config-next** | `9.x` / `15.5.25` | MIT | Linting (`npm run lint`). |
| **Prettier** | `3.x` | MIT | Formatting (`npm run format`, `npm run format:check`). |
| **@playwright/test** | `1.55.x` | Apache-2.0 | End-to-end tests (`npm run test:e2e`). |

Fonts: Aileron (CC0 1.0) is bundled under `frontend/src/app/fonts/`; Caveat (SIL OFL 1.1) is fetched by `next/font/google` at build time.

## Other components

- **Cog** (`replicate_model/cog.yaml`) — Apache-2.0; packages the SDXL inference model for Replicate. Its Python pins are frozen to the published model version.
- **diffusers example script** (`training/train_dreambooth_lora_sdxl.py`) — Apache-2.0, vendored unmodified from HuggingFace `diffusers`.
- **Supabase CLI** — MIT; local Postgres/Storage stack and migration tooling.

## License links

- [MIT](https://opensource.org/licenses/MIT)
- [Apache-2.0](https://opensource.org/licenses/Apache-2.0)
- [BSD-3-Clause](https://opensource.org/licenses/BSD-3-Clause)
- [LGPL-3.0](https://www.gnu.org/licenses/lgpl-3.0.html)
- [GPL-2.0](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html)
- [Unlicense](https://unlicense.org/)
- [HPND / MIT-CMU](https://opensource.org/license/mit-cmu)
