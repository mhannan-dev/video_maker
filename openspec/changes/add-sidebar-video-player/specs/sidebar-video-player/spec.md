# Spec Delta

## Purpose

Surface the newest finished video directly in the creation sidebar so creators can replay context and download their latest story without leaving the workspace.

## ADDED Requirements

### Requirement: Latest successful video selection

The creation page SHALL show the most recently created successful job that has a playable output in the creation sidebar. Jobs that are queued, running, failed, cancelled or interrupted MUST NOT replace the sidebar preview. When no successful job exists, the page SHALL keep the existing inspiration poster.

#### Scenario: Latest finished video appears

- **WHEN** the creator opens `/new/video` and at least one job has status `succeeded` with a playable output
- **THEN** the creation sidebar shows the most recently created successful job

#### Scenario: No finished video yet

- **WHEN** the creator opens `/new/video` and no job has succeeded
- **THEN** the creation sidebar keeps the inspiration poster and workflow guide

#### Scenario: A newer video finishes

- **WHEN** a newer job succeeds and the creation page refreshes its job list
- **THEN** the sidebar player switches to that newer video

### Requirement: Sidebar player content and controls

The sidebar player SHALL include an accessible video element with native playback controls, a descriptive accessible name, `playsInline`, metadata preloading and no autoplay. It SHALL display the project title, canvas ratio, resolution and duration, plus links to open the project and download the MP4.

#### Scenario: Playback and metadata are available

- **WHEN** the sidebar shows a successful video
- **THEN** the video has controls, an accessible name, metadata preloading and no autoplay
- **AND** the project title, canvas ratio, resolution and duration are visible

#### Scenario: Open and download actions

- **WHEN** the creator uses the sidebar player actions
- **THEN** the open-project link goes to that job's project page
- **AND** the download link requests the MP4 with the existing download behavior

### Requirement: Canvas-aware sidebar presentation

The sidebar player SHALL size its frame from the job's canvas format and SHALL keep the frame within the sidebar without cropping the video content. An unknown or unavailable canvas value SHALL fall back to a 16:9 frame.

#### Scenario: Vertical video stays vertical

- **WHEN** the latest successful job uses the `vertical` canvas
- **THEN** the sidebar player uses a 9:16 frame and fits inside the sidebar width

#### Scenario: Unknown canvas falls back

- **WHEN** the latest successful job has a canvas value the interface does not recognize
- **THEN** the sidebar player uses a 16:9 frame and still plays the video

### Requirement: Responsive and accessible behavior

The creation sidebar SHALL keep the player readable and keyboard operable at supported widths and MUST NOT introduce horizontal scrolling. Link and control focus states MUST remain visible. A playback failure MUST NOT hide the project and download links.

#### Scenario: Narrow layout remains usable

- **WHEN** the creation page is viewed at the existing narrow breakpoint where the creation sidebar is hidden
- **THEN** the main form remains usable and no horizontal scrollbar appears

#### Scenario: Playback fails gracefully

- **WHEN** the browser cannot play the sidebar video
- **THEN** the open-project and download links remain available
