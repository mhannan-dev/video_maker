# Spec Delta

## MODIFIED Requirements

### Requirement: Honour target duration and language
The system SHALL size the script to a configurable target duration (default 60 seconds) using the words-per-minute rate of the job language (150 for `en`; a calibrated rate for `bn`, initially 110), and SHALL write narration in the job language. For `bn` it SHALL ask for standard Bangladeshi Bangla with numbers written as spoken. Visual keywords SHALL remain in English for every language.

#### Scenario: Target duration requested
- **WHEN** the target duration is set to 120 seconds for an `en` job
- **THEN** the generated narration totals approximately 300 words (within ±30%)

#### Scenario: Bangla sizing
- **WHEN** the target duration is 60 seconds for a `bn` job with a rate of 110 words per minute
- **THEN** the generated narration totals approximately 110 words (within ±30%)

#### Scenario: Bangla script keeps English keywords
- **WHEN** a `bn` script is generated
- **THEN** every scene's narration is in Bangla and every `visual_keyword` is in English
