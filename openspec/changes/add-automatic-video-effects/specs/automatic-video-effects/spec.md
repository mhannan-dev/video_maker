# Spec Delta

## Purpose
Apply restrained editorial effects and related supporting footage automatically
while preserving the generated video's narration, captions and delivery settings.

## ADDED Requirements

### Requirement: Creator-selected effects
Creators SHALL choose Off or Subtle effects per job. The studio SHALL initially
choose Subtle. API/CLI defaults SHALL use EFFECTS_MODE, initially off. Saved jobs
without this field SHALL use off. Invalid modes SHALL return a field error.

#### Scenario: Studio selection
- **WHEN** a creator submits Subtle effects
- **THEN** the saved job and worker use subtle and job details identify the mode

#### Scenario: Legacy job
- **WHEN** an older job without effects is resumed
- **THEN** it runs with effects off regardless of the current installation default

### Requirement: Subtle framing and fades
Subtle effects SHALL apply deterministic zoom or pan of at most six percent and
brief fades through black at scene boundaries. Effects SHALL retain the requested
canvas and constant frame rate and preserve narration duration within one frame.

#### Scenario: Mixed scene lengths
- **WHEN** scenes of different lengths render with subtle effects
- **THEN** framing moves smoothly and fades do not shorten the narration timeline

### Requirement: Animated key text
Subtle effects SHALL show a short animated key phrase in the narration language.
Generated phrases SHALL be bounded to 60 characters. Retained scripts without a
phrase SHALL use bounded narration text. Key text SHALL avoid the caption zone,
render Bangla shaping, and treat text as content rather than executable markup.

#### Scenario: Bangla captions
- **WHEN** a Bangla video has captions and subtle effects
- **THEN** animated Bangla key text is readable in a separate layout zone

### Requirement: Related supporting shots
Subtle effects SHALL attempt one related cutaway for every other eligible scene,
at most four per video, using the scene context and existing providers. Selected
cutaways SHALL be distinct videos and retain their source and licence information.
Scenes shorter than four seconds SHALL keep their main shot.

#### Scenario: Available cutaway
- **WHEN** a related second clip is available for an eligible scene
- **THEN** it briefly replaces the main visual while the same narration continues

#### Scenario: Missing cutaway
- **WHEN** no usable second clip can be obtained within the bounded search
- **THEN** the scene retains its main shot, logs the omission and finishes normally

### Requirement: Resume and provenance
Effects and cutaway inputs SHALL participate in completion checks. Missing saved
cutaway media or changed effects SHALL invalidate stale footage/render completion.
Owned source responses SHALL include public cutaway credits without private URLs.

#### Scenario: Resume after mode change
- **WHEN** a workspace switches from off to subtle
- **THEN** footage requirements and final rendering are evaluated again

#### Scenario: Private download URL
- **WHEN** cutaway source details are returned to the creator
- **THEN** public source and licence links are included and download tokens are omitted
