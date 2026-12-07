# Tasks

## 1. Backend
- [x] 1.1 Implement shared Bangla rules, ASSISTANT_MODEL, authenticated config/chat, injected streaming client, safe logging, rate-limit migration and disconnect cleanup; verify supplied assistant/config/auth pytest checks and migration tests pass.

## 2. Studio
- [x] 2.1 Implement streaming API helper, scoped right panel, shortcuts, storage, safe messages, retry/stop and accessible theme styles; verify supplied Vitest/lint/type/build checks pass.
- [x] 2.2 Integrate topic/script handoff and live form context with existing length limits and notices; verify component and mocked Playwright assistant/studio flows pass.

## 3. Integration and review
- [x] 3.1 Run all requested verification commands, validate the strict OpenSpec change, verify incremental SSE through the Next proxy, document results and confirm no secrets were printed or committed.
- [ ] 3.2 Human review: chat in English and Bangla with the real key; inspect light/dark at 1440 px and 375 px. Leave unchecked for the creator.

## Workflow follow-up
- Do not archive or commit without a separate explicit request.
