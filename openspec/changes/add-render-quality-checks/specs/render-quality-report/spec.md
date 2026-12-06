# Spec Delta

## Purpose

Automatically measures every finished video for common technical faults and reports them as warnings, so problems are found without watching each video and without failing jobs.

## ADDED Requirements

### Requirement: A quality report is written after each render
After the final MP4 is written, the render step SHALL measure it and save a quality report in the run workspace, before the step is reported as finished.

#### Scenario: Successful render
- **WHEN** the render step writes the final video
- **THEN** the run workspace contains a quality report with the check results, the report version and the time it was made

#### Scenario: Re-render
- **WHEN** a run is resumed and the render step runs again
- **THEN** the quality report is replaced with one for the Generate Video

### Requirement: Quality checks never fail a job
Every finding SHALL be a warning. A job's success SHALL NOT depend on its quality report.

#### Scenario: Faults found
- **WHEN** the report contains warnings
- **THEN** the job still succeeds and its video is available

#### Scenario: Measurement error
- **WHEN** a measurement cannot be made (for example, the analysis command fails)
- **THEN** the report status is `unavailable` with a short reason, the job still succeeds, and a warning is logged

### Requirement: Length is checked
The report SHALL warn when the video's length differs from the expected length (the narration length, or the sum of scene lengths without narration) by more than 0.25 seconds.

#### Scenario: Length mismatch
- **WHEN** the narration lasts 30.0 seconds and the video lasts 31.0 seconds
- **THEN** the report contains a length warning with both values

### Requirement: Black and frozen frames are checked
The report SHALL warn about any black stretch of 0.5 seconds or more, and any frozen stretch of 3 seconds or more that is not a planned last-frame hold, each with its start and end time.

#### Scenario: Black stretch
- **WHEN** the video is black from 12.0 to 13.2 seconds
- **THEN** the report contains a black-frames warning for 12.0–13.2 seconds

#### Scenario: Planned hold
- **WHEN** a frozen stretch matches a scene's planned last-frame hold
- **THEN** it is reported once as a held scene, not again as a frozen-frames warning

### Requirement: Silence during narration is checked
With narration enabled, the report SHALL warn about any silence of 2 seconds or more inside the narration span.

#### Scenario: Gap in narration
- **WHEN** the audio is silent from 20 to 23 seconds in a narrated video
- **THEN** the report contains a silence warning for 20–23 seconds

#### Scenario: Silent video by choice
- **WHEN** voiceover and music are both disabled
- **THEN** no silence or loudness warnings are produced

### Requirement: Loudness is checked
For a video with audio, the report SHALL include integrated loudness and true peak. It SHALL warn when loudness is outside −18 to −10 LUFS or true peak is above −1 dBTP.

#### Scenario: Too quiet
- **WHEN** a video measures −23 LUFS
- **THEN** the report contains a loudness warning stating the measured value and the target range

### Requirement: Caption timing is checked
With subtitles enabled, the report SHALL warn when a caption ends after the video ends or overlaps the next caption.

#### Scenario: Caption past the end
- **WHEN** the last caption ends at 31.0 seconds in a 30.0-second video
- **THEN** the report contains a caption-timing warning naming that caption's number

### Requirement: Held scenes are reported
The report SHALL list every scene that needed a last-frame hold, with the held duration.

#### Scenario: One held scene
- **WHEN** scene 4 was held for 1.5 seconds
- **THEN** the report contains a held-scene warning for scene 4 with 1.5 seconds

### Requirement: The quality report is available over HTTP
`GET /api/jobs/{job_id}/qa` SHALL return the job's report as JSON under the same access rules as the job's sources, and 404 when the job is not accessible or has no report.

#### Scenario: Report exists
- **WHEN** a signed-in member requests the report of a succeeded job in their workspace
- **THEN** the response is 200 with `status` (`passed`, `warnings` or `unavailable`), `checks` (each with `id`, `ok`, `message` and optional `details`), `version` and `created_at`

#### Scenario: No report yet
- **WHEN** the job has not finished rendering, or was rendered before this change
- **THEN** the response is 404 with detail "Quality report not available"

#### Scenario: Other workspace
- **WHEN** the job belongs to a different workspace
- **THEN** the response is 404, as for sources

#### Scenario: Internal data is not exposed
- **WHEN** the report is returned
- **THEN** it contains no file system paths, commands or raw tool output

### Requirement: The studio shows quality checks
The job page SHALL show a "Quality checks" panel for a succeeded job: a passed state, the list of warnings in plain language, or a note that checks were unavailable.

#### Scenario: Warnings shown
- **WHEN** a succeeded job's report has two warnings
- **THEN** the panel lists both, each with its time range or scene number where one applies, and the video can still be played and downloaded

#### Scenario: Legacy job
- **WHEN** the report request returns 404 for a succeeded job
- **THEN** the panel says no quality report exists for this video and nothing fails
