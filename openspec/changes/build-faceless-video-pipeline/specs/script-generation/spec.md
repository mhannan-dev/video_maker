# Spec Delta

## Purpose

Turns a user-supplied topic into an original, structured video script: a title and an ordered list of scenes, each pairing narration text with a stock-footage search keyword.

## ADDED Requirements

### Requirement: Generate structured script from topic
The system SHALL generate a script for a given topic as JSON containing a non-empty `title` and a non-empty ordered `scenes` list, where each scene has non-empty `narration` text and a non-empty `visual_keyword` suitable for a stock-footage search.

#### Scenario: Successful generation
- **WHEN** the pipeline requests a script for the topic "how volcanoes form"
- **THEN** the system returns a script with a title and at least one scene
- **AND** every scene contains narration text and a visual keyword

### Requirement: Honour target duration and language
The system SHALL size the script to a configurable target duration (default 60 seconds) by asking for roughly 150 spoken words per minute, and SHALL write narration in the configured language (default English).

#### Scenario: Target duration requested
- **WHEN** the target duration is set to 120 seconds
- **THEN** the generated narration totals approximately 300 words (within ±30%)

### Requirement: Scale scene count to duration
The system SHALL ask for, and accept only, a scene count that gives each scene roughly 5 to 8 seconds of narration: at least `floor(duration / 8)` and at most `ceil(duration / 5)` scenes, with a minimum of 2 scenes for durations of 8 seconds or more and 1 scene below that. A response outside this range SHALL be treated as invalid and retried.

#### Scenario: Short video
- **WHEN** the target duration is 10 seconds
- **THEN** the script contains exactly 2 scenes

#### Scenario: Medium short video
- **WHEN** the target duration is 20 seconds
- **THEN** the script contains between 2 and 4 scenes

#### Scenario: Too many scenes returned
- **WHEN** the target duration is 10 seconds and the model returns 5 scenes
- **THEN** the system retries, telling the model 2 scenes are expected

### Requirement: Validate and retry malformed responses
The system SHALL validate the model response against the script structure and SHALL retry up to a configured number of times (default 3) when the response is not valid JSON or is missing required fields; after the last failed attempt it SHALL fail the step with an error describing what was invalid.

#### Scenario: First response is malformed
- **WHEN** the first response is not parseable JSON and the second is valid
- **THEN** the system uses the second response and the run continues

#### Scenario: All attempts malformed
- **WHEN** every attempt returns a response missing the `scenes` field
- **THEN** the step fails with an error naming the missing field

### Requirement: Persist the script
The system SHALL save the validated script as `script.json` in the run workspace so later steps and re-runs can reuse it without calling the model again.

#### Scenario: Script saved
- **WHEN** script generation succeeds
- **THEN** `script.json` exists in the run workspace and contains the validated script

### Requirement: Fail clearly without credentials
The system SHALL fail before making any request when the DeepSeek API key is not configured, with a message naming the missing setting.

#### Scenario: Missing API key
- **WHEN** `DEEPSEEK_API_KEY` is unset
- **THEN** the step fails with a message stating that `DEEPSEEK_API_KEY` is required
