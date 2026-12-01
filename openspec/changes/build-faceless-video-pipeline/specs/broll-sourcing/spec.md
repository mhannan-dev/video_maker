# Spec Delta

## Purpose

Finds and downloads royalty-free, commercial-use stock video for each scene of a script, and records where every clip came from so its licence can be audited.

## ADDED Requirements

### Requirement: Download one clip per scene
The system SHALL search for footage using each scene's visual keyword and SHALL download one video file per scene into the run workspace, preferring clips whose orientation matches the output format and whose resolution is at least the output resolution when available.

#### Scenario: Clips downloaded for every scene
- **WHEN** a script with 5 scenes is processed
- **THEN** 5 video files exist in the run workspace, one mapped to each scene

### Requirement: Provider fallback
The system SHALL search Pexels first and SHALL fall back to Pixabay when Pexels returns no usable result, errors, or is not configured.

#### Scenario: Pexels has no result
- **WHEN** Pexels returns zero videos for the keyword "quantum foam"
- **THEN** the system searches Pixabay for the same keyword and uses its result

### Requirement: Keyword fallback when nothing is found
The system SHALL, when no provider returns a result for a scene's keyword, retry with a simplified keyword (the first word of the keyword, then a configurable generic keyword) before failing the step.

#### Scenario: Specific keyword has no footage
- **WHEN** neither provider returns footage for "ancient roman aqueduct engineering"
- **THEN** the system retries with broader keywords and downloads the first clip found

#### Scenario: Nothing found at all
- **WHEN** every keyword attempt on every provider returns no footage
- **THEN** the step fails with an error naming the scene and keywords tried

### Requirement: Avoid duplicate clips
The system SHALL NOT use the same source video for two scenes in one run when another search result is available.

#### Scenario: Two scenes share a keyword
- **WHEN** two scenes both have the keyword "ocean waves"
- **THEN** each scene receives a different source video

### Requirement: Record source and licence
The system SHALL write a `sources.json` file in the run workspace listing, for every downloaded clip, the scene index, provider, provider video ID, page URL, author name and keyword used.

#### Scenario: Source log written
- **WHEN** B-roll sourcing completes
- **THEN** `sources.json` contains one entry per scene with provider and page URL

### Requirement: Require at least one provider key
The system SHALL fail before searching when neither `PEXELS_API_KEY` nor `PIXABAY_API_KEY` is configured.

#### Scenario: No provider keys
- **WHEN** both keys are unset
- **THEN** the step fails with a message naming both settings
