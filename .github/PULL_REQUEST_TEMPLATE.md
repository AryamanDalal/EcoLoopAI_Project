## Description

<!--- Describe your changes in detail -->

## Motivation and Context

<!--- Why is this change required? What problem does it solve? -->
<!--- If it fixes an open issue, link it here (e.g. "Closes #12"). -->

## How Has This Been Tested?

<!--- Describe how you tested your changes: automated tests run, manual steps, environment. -->

## Screenshots (if appropriate)

## Type of Change

- [ ] Bug fix (non-breaking change which fixes an issue)
- [ ] New feature (non-breaking change which adds functionality)
- [ ] Breaking change (fix or feature that would change existing behavior)
- [ ] Documentation update

## Checklist

The same checks CI runs (`.github/workflows/ci.yml`):

- [ ] Backend: `cd backend && black --check . && ./run_tests.sh` (or `TESTING=true python -m pytest tests/`)
- [ ] Frontend: `cd frontend && npm run format:check && npm run lint && npm run typecheck && npm run build`
- [ ] Frontend e2e, if the UI changed: `npm run build && npx playwright test --project=chromium`
- [ ] New or changed environment variables are documented in `backend/.env.example` / `frontend/.env.example`
- [ ] Documentation updated where relevant (`README.md`, `doc/`, per-package READMEs, `CHANGELOG.md` for user-visible changes)
