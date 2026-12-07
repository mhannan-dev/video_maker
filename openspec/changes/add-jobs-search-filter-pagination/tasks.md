## 1. Web

- [x] 1.1 Add search, quick filter chips with counts, and 10-per-page pagination to `HistoryTable` on the Jobs page; keep the compact list unchanged. Verified: `npx vitest run tests/studio.test.tsx` passes 81 tests (search, grouped filters, paging, clear, compact list), `npx tsc --noEmit` and eslint are clean (2026-12-06).
- [x] 1.2 Style search, chips and pagination with theme tokens so light and dark themes both work, and stack them on narrow screens. Verified by inspecting the CSS in `web/app/globals.css` (2026-12-06).
- [ ] 1.3 Human review: open `/jobs` with more than 10 projects, try search, each chip, paging and Remove on the last page, in light and dark themes.
