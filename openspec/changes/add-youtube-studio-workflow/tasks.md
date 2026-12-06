## 1. Planning
- [x] 1.1 Define OAuth scopes, routes, workspace ownership, data shapes, upload defaults, and UI scope in proposal, specs, design, and tasks.

## 2. FastAPI persistence and contracts
- [x] 2.1 Add validated production-sheet/project schemas and SQLAlchemy record, then write Alembic revision 0006 for project and encrypted YouTube connection records.
- [x] 2.2 Add workspace-scoped project create/list/update routes with CSRF, 422 validation, and 404 ownership behavior.
- [x] 2.3 Add unit and API tests for schema validation, project persistence, workspace isolation, and migration upgrade/downgrade.

## 3. YouTube OAuth and service layer
- [x] 3.1 Add documented settings in `.env.example` and exact Python dependencies; implement OAuth state/session binding, encrypted token persistence, disconnect, and refresh behavior.
- [x] 3.2 Implement mocked YouTube Data and Analytics service clients with safe errors and token refresh persistence.
- [x] 3.3 Add OAuth callback/login, connection status/disconnect, 28-day analytics, and latest-10 routes with authentication and CSRF tests.
- [x] 3.4 Add resumable upload endpoint, input validation, progress-safe retry behavior, temporary-file cleanup, and tests using mocked Google calls.

## 4. Next.js YouTube Studio
- [x] 4.1 Extend the same-origin API proxy and `web/lib/api.ts` types/functions for OAuth redirects, projects, analytics, recent videos, and upload progress.
- [x] 4.2 Build the dashboard, connection state, analytics cards, and recent-video list with responsive empty/loading/error states.
- [x] 4.3 Build the JSON importer modal and saved editing checklist/teleprompter view.
- [x] 4.4 Build the upload form with private default, explicit visibility selection, progress, validation, and YouTube Studio result link.
- [x] 4.5 Add Vitest and Playwright coverage for import/editing, OAuth UI states, analytics rendering, upload metadata/default privacy, and no-secret UI behavior.

## 5. Setup and verification
- [x] 5.1 Document Google Cloud setup, redirect URI, required environment variables, API enablement, consent screen, and install commands without including credentials.
- [x] 5.2 Run full FastAPI pytest, web `npm test`, `npm run lint`, `npx tsc --noEmit -p .`, `npm run build`, Playwright, and `openspec validate --all --strict`.
- [ ] 5.3 Human review: connect a test YouTube channel, confirm analytics, upload a private test video, and review the project importer with a real production sheet.
