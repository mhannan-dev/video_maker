# Spec Delta

## Purpose

Lets a creator start a new video render from an existing job's saved topic, script, and settings while preserving the original job and its rendered output.

## ADDED Requirements

### Requirement: Regeneration draft is scoped to the authenticated workspace
The API SHALL return a safe regeneration draft only for an inactive video job owned by the authenticated workspace.

#### Scenario: Read a regeneration draft
- **WHEN** an authenticated workspace requests `GET /api/jobs/{job_id}/regeneration` for its succeeded, failed, cancelled, or interrupted job
- **THEN** the API returns `200` with `source_job_id`, `topic`, a validated editable `options` object, a `script` object or null, a `script_mode` (`creator`, `review`, or `none`), and a `custom_media` summary containing whether a voice recording exists, creator-clip scene numbers when available, and a clip count
- **AND** the response contains no filesystem paths, upload bytes, credentials, or secrets

The editable `options` object SHALL contain the supported saved inputs: `duration`, `format`, `resolution`, `frame_rate`, `language`, `voice`, `voiceover_enabled`, `subtitles_enabled`, `subtitle_style`, `subtitle_position`, `subtitle_size`, `subtitle_color`, `subtitle_highlight_color`, `subtitle_words`, `burn_subtitles`, `bgm`, `tts_provider`, `stock_search_mode`, `visual_generation_mode`, `effects_mode`, and `frame_fit`.

#### Scenario: Job does not belong to the workspace
- **WHEN** the workspace requests a regeneration draft for an unknown or foreign job id
- **THEN** the API returns `404` without revealing whether another workspace owns that job

### Requirement: Active jobs cannot be used as regeneration sources
The API SHALL reject regeneration drafts for jobs that are queued or running because their final inputs and script may not yet be stable.

#### Scenario: Source job is active
- **WHEN** an authenticated workspace requests a regeneration draft for a queued or running job it owns
- **THEN** the API returns `409` with an action-safe message that the job must finish or stop before it can be edited and regenerated

### Requirement: Regeneration creates a new job and preserves the source
The Studio SHALL prefill the supported saved topic, script, and render options, and submit edits as a new video job without modifying the source job or its output.

#### Scenario: Edit a saved job and regenerate
- **WHEN** a creator opens Edit & Regenerate for an inactive job, changes any prefilled value, and creates the video
- **THEN** a distinct new job is created with the edited values and the source job and its files remain unchanged

#### Scenario: Preserve a saved script for review
- **WHEN** the source job has a saved script
- **THEN** the Studio preloads its title and scenes into the existing script editor so the creator can revise or keep it before rendering

#### Scenario: Reuse job that has creator media
- **WHEN** the source job used a creator voice recording or scene clips
- **THEN** the Studio explains that these files must be uploaded again for the new job and does not silently claim they were copied

#### Scenario: Source job cannot be loaded for editing
- **WHEN** the regeneration draft request fails validation, authorization, or availability checks
- **THEN** the Studio shows the safe API error and does not submit a new job until the creator has an editable draft

### Requirement: Jobs list offers Edit & Regenerate
The Jobs page list SHALL offer the same Edit & Regenerate action on each inactive job's row, opening `/generate/video?from=<id>`. Queued and running rows SHALL not offer it.

#### Scenario: Regenerate from the list
- **WHEN** the creator clicks Edit & Regenerate on a completed job's row in the Jobs list
- **THEN** Generate Video opens with that job's saved inputs prefilled

#### Scenario: Active row has no regenerate action
- **WHEN** a job in the Jobs list is queued or running
- **THEN** its row shows no Edit & Regenerate action
