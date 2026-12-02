# Design

## Context

The web form currently counts trimmed topics as Unicode code points but uses a fixed 5000-character maximum. FastAPI independently enforces the same fixed maximum in the request schema. See [proposal.md](./proposal.md) and [specs/topic-validation/spec.md](./specs/topic-validation/spec.md).

## Goals / Non-Goals

**Goals:**
- Keep the client counter, client submission guard, and API validation aligned for the selected duration.
- Preserve the existing absolute 5000-code-point cap and the API's field-specific `422` response.

**Non-Goals:**
- Change duration presets, job payload fields, or pipeline script generation.
- Change CLI validation or limits for stored jobs.

## Decisions

- Calculate the maximum as `min(5000, floor(duration * 40))`. This gives the stated 400-character limit at 10 seconds, behaves predictably for fractional API durations, and retains the prior upper bound.
- Count Unicode code points after trimming in both layers. The web form already uses `Array.from`; FastAPI's string length uses Python code points. Keep the formula in each language and cover matching boundary cases in focused tests rather than introducing a cross-language dependency.
- Validate the topic in FastAPI with a field-level validator that can read the already-validated duration, so clients receive the existing `422` format with `topic` in the error location. Keep the existing request shape unchanged.
- Derive the displayed limit from the selected duration in the form. Recalculate both the counter's maximum and submission guard when duration changes.

## Risks / Trade-offs

- [The two implementations could drift] → Keep the same formula and Unicode boundary cases in API and component tests.
- [Existing clients may submit topics that exceed the new limit for short durations] → Return the standard field validation error; the request shape and accepted maximum for longer durations remain compatible.

## Migration Plan

No persisted data or database migration is involved. Deploy the backend and web form together. Rollback consists of reverting the validation changes; no stored job data needs conversion.
