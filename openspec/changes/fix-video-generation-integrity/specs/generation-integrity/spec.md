# Spec Delta

## Purpose

Preserve each creator's video ownership and selected generation options through rendering, retry and cleanup.

## ADDED Requirements

### Requirement: Unique video ownership
New output files SHALL be unique per job. A video endpoint SHALL refuse a legacy filename claimed by multiple jobs.

#### Scenario: Matching generated titles
- **WHEN** different jobs created in one second receive identical generated titles
- **THEN** rendering one does not replace or expose the other's video

#### Scenario: Ambiguous legacy output
- **WHEN** multiple saved jobs reference the same legacy output filename
- **THEN** the video endpoint returns 404 rather than potentially serving another job's content

### Requirement: Safe managed retention
Cleanup SHALL delete managed intermediates only while the database job is succeeded and coordinated against job transitions. CLI cleanup SHALL skip managed workspaces without database coordination.

#### Scenario: Active retry with old output
- **WHEN** a queued, running, failed, cancelled or interrupted job retains an old final output
- **THEN** retention preserves its intermediates

### Requirement: Explicit saved media options
Worker execution SHALL preserve enabled and disabled subtitle choices and selected, random and disabled music choices despite installation default changes.

#### Scenario: Installation defaults conflict
- **WHEN** a saved job enables subtitles and selects music while installation settings disable both
- **THEN** the execution enables subtitles and uses the selected music

### Requirement: Dependency-aware resume
Resume SHALL regenerate speech when narration inputs change, regenerate captions when speech or caption inputs change, and rebuild dependent video. Unchanged verified artifacts SHALL be reusable.

#### Scenario: New narration with old captions
- **WHEN** narration is regenerated after a mode or voice change
- **THEN** old captions and rendered output are not reused as current

#### Scenario: Changed voice
- **WHEN** a CLI resume selects another voice or narration model/rate
- **THEN** narration and its dependent stages rebuild

### Requirement: Saved music and attribution
New jobs SHALL resolve random music to a concrete track and matching credits, or explicit no music if the library is empty.

#### Scenario: Track imported after submission
- **WHEN** a job is submitted with random music to an empty library and a credited track is later imported
- **THEN** the earlier job stays without music and does not acquire an uncredited soundtrack
