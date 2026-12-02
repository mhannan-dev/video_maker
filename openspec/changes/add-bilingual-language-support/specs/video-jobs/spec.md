# Spec Delta

## ADDED Requirements

### Requirement: Job language
The system SHALL store a language code (`bn` or `en`) with every job, taken from the request or, when omitted, from configuration, and SHALL run the job's pipeline in that language. Jobs created before this change, which have no stored language, SHALL be treated as the configured default when listed or resumed.

#### Scenario: Two languages in one studio
- **WHEN** one job is created with language `bn` and the next with `en`
- **THEN** the first produces Bangla narration and the second English, regardless of `LANGUAGE` in `.env`

#### Scenario: Old job resumed
- **WHEN** a job without a stored language is resumed
- **THEN** it runs in the configured default language
