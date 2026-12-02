# Tasks

## 1. FastAPI validation

- [ ] 1.1 Enforce `min(5000, floor(duration * 40))` on trimmed topic code points in `fast_api/app/schemas.py`; update API tests to cover 10-second 400/401 boundaries, duration-dependent limits, the 5000 cap, Unicode, and field-specific `422` with no job created; verify with `pytest tests/api/test_api.py` from `fast_api/`.

## 2. Web form validation

- [ ] 2.1 Derive the topic counter and submit guard from the selected duration in `web/components/studio.tsx`; update component tests to cover the displayed limit, changes from 10 to 20 seconds, over-limit blocking, and Unicode counting; verify with `npm test -- --run tests/studio.test.tsx` from `web/`.

## 3. Change validation

- [ ] 3.1 Validate the completed change artifacts and scenarios; verify with `openspec validate add-duration-based-topic-validation --strict`.
