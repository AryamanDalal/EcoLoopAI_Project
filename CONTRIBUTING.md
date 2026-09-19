# Contributing to EcoLoop

Thanks for your interest in EcoLoop. This started as a Duke University capstone project and is now maintained as an independent research tool, so the process here is lightweight: there is no formal governance, just a few conventions that keep the codebase consistent.

## Getting Set Up

Follow the [Quick Start](README.md#quick-start) in the README to get the backend and frontend running locally. If something in the setup instructions doesn't work, that is itself worth opening an issue for.

For backend development install the dev tooling on top of the runtime dependencies:

```bash
cd backend && pip install -r requirements-dev.txt   # black, pylint, pytest, pytest-asyncio
```

## Reporting Bugs / Requesting Features

Open a [GitHub issue](../../issues) using the provided templates. For bugs, include steps to reproduce and which part of the app is affected (backend, frontend, `replicate_model/`, `training/`, or docs). Security problems go through the private process in [SECURITY.md](SECURITY.md), never a public issue.

## Making Changes

1. Fork the repo and create a branch off `main` (`git checkout -b fix/short-description`).
2. Keep changes focused: a PR that fixes one bug or adds one feature is much easier to review than a bundle of unrelated changes.
3. Match the existing code style (details below) and run the same checks CI runs before pushing.
4. Add or update tests for anything behavior-affecting:
   - Backend: `backend/tests/`, run via `backend/run_tests.sh` or `TESTING=true python -m pytest tests/`.
   - Frontend: end-to-end coverage lives in `frontend/e2e/` (Playwright). Run `npm run build` first; the suite starts `next start` on port 3100 and mocks every API call, so no backend is needed.
5. Update the relevant docs (`README.md`, `doc/`, the per-package READMEs) if you change how something works, not just what it does. `backend/.env.example` and `frontend/.env.example` must list every variable the code reads.

## Code Style

### Backend (Python 3.11)

- Format with `black .` from `backend/` (88 columns, configured in `pyproject.toml`); CI runs `black --check .`. Keep `pylint` reasonably clean.
- Every module starts with a triple-quoted docstring explaining what it is for, and public functions and classes carry docstrings. Use `logger = logging.getLogger(__name__)` with `%`-style lazy formatting (`logger.info("user %s", user_id)`), never f-strings in log calls, and never log email addresses, tokens or passwords.
- Request/response shapes are Pydantic schemas in `app/api/v1/schemas/`; database row models in `app/models/`; business logic in `app/services/`; data access behind the abstract repositories in `app/db/repositories/` with Supabase implementations in `app/db/supabase/`. Endpoint modules own their `APIRouter(prefix=..., tags=...)`.
- Services take their repositories as optional constructor arguments (`repo: Optional[SomeRepository] = None`) so tests can inject fakes.
- Schema changes are SQL files in `backend/supabase/migrations/` (see `backend/supabase/README.md`); if a change touches `auth_users`, update `app/db/models.py` too.
- No dated changelog lines or TODO markers in code comments; explain *why* in the comment and put the task in `BACKLOG.md`.

### Frontend (TypeScript, Next.js App Router)

- Prettier is the formatter (4 spaces, double quotes, semicolons; `frontend/.prettierrc`): run `npm run format` before committing, and `npm run format:check`, `npm run lint`, `npm run typecheck` and `npm run build` must all pass. `frontend/.prettierignore` keeps build output and `public/` out of the check.
- Every module begins with a `//` header comment block (after `"use client"` if present, before the imports) that says what the file is for and why any non-obvious choice was made.
- Component organization under `src/components/`:
  - Reusable building blocks live in the `atoms/`, `molecules/` and `organisms/` tiers. A component with its own types file or more than one export lives in a folder `Name/` with `Name.tsx`, an optional `Name.types.ts`, and an `index.ts` barrel that re-exports the component and its public types. A single-export component with no types file may be a flat `Name.tsx` directly under its tier.
  - `organisms/PageSections/` holds the large single-use compositions of the home page (`HelpSection`, `MissionSection`) plus the site `Footer`; these are flat single-export files.
  - Single-purpose subsystems that are not reusable building blocks (`BackgroundVideoPlayer`, `NotebookLoader`, `SlotMachineIntro`, `ErrorBoundary`, `ProtectedRoute`, `ConditionalFooter`, `SpeciesList`/`SpeciesCard`) are flat files directly under `src/components/`; cross-cutting React context lives in `src/components/providers/`.
- Functional components, Tailwind utility classes (design tokens live in the `@theme` block of `src/app/globals.css`), and the API client in `src/lib/api.ts`. Types shared with the backend mirror the Pydantic schemas in `backend/app/api/v1/schemas/`.
- Prefer `next/image` for static images; a plain `<img>` needs an `eslint-disable-next-line` with the reason (for example a `blob:` preview).

## Pull Requests

Open a PR against `main` using the provided template. CI (`.github/workflows/ci.yml`) runs on every PR:

- `backend-tests`: `black --check .` and `python -m pytest tests/` with `TESTING=true` on Python 3.11.
- `frontend-checks`: `npm run format:check`, `npm run lint`, `npm run build`, then `npm run typecheck` (the build generates `next-env.d.ts`) on Node 22.
- `frontend-e2e`: `npm run build` then `npx playwright test --project=chromium`.

Please make sure it is green before requesting review. Dependabot opens weekly grouped dependency PRs; feel free to review those too.

## Code of Conduct

Be respectful and constructive. This is a small research project, not a large open-source community, but the same basic courtesy applies: assume good faith, keep feedback focused on the code, and be patient with newcomers.

## License

By contributing, you agree that your contributions will be licensed under the project's [GPLv3 license](LICENSE). Do not add third-party code, fonts or media without a compatible license and an entry in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
