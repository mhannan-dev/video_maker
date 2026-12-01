# Spec Delta

## Purpose

Lets the user check every scene's B-roll clip before the final render and swap it for an alternative stock result, a new keyword search result, or their own clip from a local library, then approve the job to render.

## ADDED Requirements

### Requirement: Review data for a paused job
For a job in `awaiting_review`, the system SHALL provide per scene: index, narration text, narration duration, the current clip (playable, with provider, author, keyword and size) and its candidate alternatives (provider, ID, author, page URL, thumbnail URL, preview URL, duration, size). It SHALL reject review requests for jobs in any other status with a conflict error.

#### Scenario: Open review
- **WHEN** a 3-scene job reaches `awaiting_review` and the user opens its job page
- **THEN** the page lists 3 scenes, each with narration, a playable current clip and its candidates

#### Scenario: Review not available
- **WHEN** review data is requested for a `running` job
- **THEN** the request is rejected with a conflict error and nothing changes

### Requirement: Search new candidates by keyword
The system SHALL let the user search stock footage for one scene with a new keyword (1–60 characters), using the same providers, orientation and resolution rules as B-roll sourcing, and SHALL add the results to that scene's candidates.

#### Scenario: Better keyword
- **WHEN** the user searches "lava flow night" for scene 2
- **THEN** scene 2 shows the new results as candidates, and the current clip is unchanged until one is chosen

#### Scenario: No results
- **WHEN** a keyword search returns no footage from any provider
- **THEN** the user sees "no results" and the scene's candidates and clip are unchanged

### Requirement: Use clips from the local library
The system SHALL list video files (`.mp4`, `.mov`, `.webm`, `.mkv`) found under `assets/library/`, including sub-folders, as choices for any scene, with file name, folder, duration and size. It SHALL NOT read files outside `assets/library/`.

#### Scenario: Library clip offered
- **WHEN** `assets/library/nature/waterfall.mp4` exists and the user opens a scene's library picker
- **THEN** `nature/waterfall.mp4` is listed with its duration and size

#### Scenario: Path outside library rejected
- **WHEN** a request asks to use `../output/other.mp4` as a library clip
- **THEN** the request is rejected and no file is copied

### Requirement: Swap a scene's clip
The system SHALL replace a scene's clip only with one of that scene's listed candidates or a listed library file. Stock candidates are downloaded, library files are copied, and the existing clip SHALL stay in place until the new file is complete. The scene's source record SHALL be updated: provider, ID, page URL, author and keyword for stock clips, or `provider: "library"` with the relative file path and licence note `user-provided` for library clips.

#### Scenario: Swap to a candidate
- **WHEN** the user chooses candidate `pexels:123` for scene 2
- **THEN** scene 2's clip file is replaced with that video and its source record shows Pexels ID 123 and its page URL

#### Scenario: Swap to a library clip
- **WHEN** the user chooses `nature/waterfall.mp4` for scene 1
- **THEN** scene 1's clip is a copy of that file and its source record shows provider `library` and licence `user-provided`

#### Scenario: Download fails
- **WHEN** the chosen candidate's download fails
- **THEN** the scene keeps its previous clip and record, and the user sees an error

#### Scenario: Arbitrary URL refused
- **WHEN** a swap request names a provider ID that is not among that scene's candidates
- **THEN** the request is rejected and nothing is downloaded

### Requirement: No duplicate clips across scenes
The system SHALL reject choosing a stock clip or library file that is already the current clip of another scene in the same job.

#### Scenario: Duplicate refused
- **WHEN** scene 1 uses `pixabay:55` and the user chooses `pixabay:55` for scene 3
- **THEN** the swap is rejected with a message naming scene 1

### Requirement: Approve and render
The system SHALL let the user approve a job in `awaiting_review`, which re-queues it to run without pausing. The finished steps SHALL be skipped and the video rendered with the current clips. A job that is approved, or no longer in `awaiting_review`, SHALL NOT accept swaps.

#### Scenario: Approve
- **WHEN** the user clicks Approve & render after swapping scene 2
- **THEN** the job is queued, runs only the render step, and the finished video uses the swapped clip for scene 2

#### Scenario: Swap after approval
- **WHEN** a swap is requested for a job that is `queued` after approval
- **THEN** the request is rejected and the clip is unchanged

### Requirement: Clip length hint
The review screen SHALL show, for each scene, whether the current clip is shorter than the scene's narration, which means it will loop in the final video.

#### Scenario: Short clip flagged
- **WHEN** scene 2's narration is 9 seconds and its clip is 4 seconds
- **THEN** scene 2 shows a "will loop" hint
