## Why

The Jobs page lists every project in one long table with only a status dropdown. As projects pile up, creators can't quickly find a project by name or topic, and the page grows without limit.

## What Changes

- Add a search box to the Jobs page that matches title, topic, language, format ratio, status label and "CLI run".
- Replace the status dropdown with quick filter chips: All, In progress (queued + running), Completed, Failed, Stopped (cancelled + interrupted). Each chip shows its count for the current search.
- Show 10 projects per page, with Previous/Next, "Page X of Y" and "Showing A–B of N". Changing the search or filter goes back to page 1. Removing a project never leaves the user on an empty page.
- When nothing matches, show "No projects match" with a "Clear search and filters" button.
- The compact "Your recent projects" list on Generate Video is unchanged: the 5 newest, with no search, filters or pages.

## Capabilities

### New Capabilities

### Modified Capabilities
- `web-ui`: run history gains search, quick filters and pages.

## Impact

- `web/components/studio.tsx` (`HistoryTable`), `web/app/globals.css`, `web/tests/studio.test.tsx`.
- No API change: `GET /api/jobs` already returns the workspace's whole list. Filtering and paging happen in the browser because they only change the view, not any business rule. If workspaces grow to hundreds of jobs, server-side paging can be a later change made spec-first in FastAPI.
