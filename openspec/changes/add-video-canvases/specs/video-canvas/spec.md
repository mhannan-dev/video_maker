# Spec Delta

## Purpose

Lets a creator pick the output shape of a video from several standard canvases and keep that shape consistent from option selection through stock sourcing and rendering.

## ADDED Requirements

### Requirement: Canvas format catalog

The system SHALL define exactly five canvas formats with stable identifiers: `landscape` (16:9), `vertical` (9:16), `square` (1:1), `portrait` (4:5) and `cinema` (21:9). Each entry SHALL have a display label, ratio text and a stock orientation. Any other identifier SHALL be rejected.

#### Scenario: All canvases are offered
- **WHEN** a client reads the available creation options or the CLI help
- **THEN** all five format identifiers and their labels are available

#### Scenario: Unknown canvas is rejected
- **WHEN** a job is created with a format outside the five identifiers, or the CLI or `VIDEO_FORMAT` supplies one
- **THEN** the request is rejected with `422` (or the CLI refuses to start) and no job is created

### Requirement: Output dimensions per canvas

The system SHALL treat the selected resolution preset (720p, 1080p, 1440p) as the short edge of the output and derive the long edge from the canvas ratio, rounding each dimension to an even number of pixels. Landscape and vertical SHALL keep their current dimensions.

#### Scenario: Existing shapes are unchanged
- **WHEN** a 1080p video is rendered as landscape or vertical
- **THEN** its dimensions are 1920×1080 or 1080×1920 respectively, as before

#### Scenario: Square dimensions
- **WHEN** a video is rendered as square at 720p, 1080p or 1440p
- **THEN** its dimensions are 720×720, 1080×1080 or 1440×1440

#### Scenario: Portrait dimensions
- **WHEN** a video is rendered as portrait at 720p, 1080p or 1440p
- **THEN** its dimensions are 720×900, 1080×1350 or 1440×1800

#### Scenario: Cinema dimensions
- **WHEN** a video is rendered as cinema at 720p, 1080p or 1440p
- **THEN** its dimensions are 1680×720, 2520×1080 or 3360×1440

### Requirement: Canvas acceptance across API and CLI

`POST /api/jobs` SHALL accept all five format identifiers and store the chosen one with the job. `GET /api/options` SHALL expose a `format_presets` list containing each canvas's value, label, ratio and hint, plus the configured default format. The CLI `--format` flag and the `VIDEO_FORMAT` setting SHALL accept the same five identifiers.

#### Scenario: Create a job per canvas
- **WHEN** a signed-in client creates a job with any of the five formats
- **THEN** the job is created and its public options report that format

#### Scenario: Options expose the catalog
- **WHEN** a signed-in client reads `/api/options`
- **THEN** the response contains the five format presets and a default format equal to the configured `VIDEO_FORMAT`

#### Scenario: Invalid API format
- **WHEN** a client sends a format outside the five identifiers to `POST /api/jobs`
- **THEN** the response is `422` and no job is created

### Requirement: Canvas-driven stock sourcing

While sourcing footage, the system SHALL request the provider orientation that matches the canvas and SHALL rank and choose clips using the canvas dimensions. Landscape and cinema SHALL use landscape orientation, vertical and portrait SHALL use portrait orientation, and square SHALL use square orientation where the provider supports it.

#### Scenario: Orientation follows the canvas
- **WHEN** B-roll is sourced for a cinema, square or portrait job
- **THEN** the provider request uses landscape, square or portrait orientation respectively

#### Scenario: Provider without a square orientation
- **WHEN** a square job sources from a provider that cannot request square clips
- **THEN** the search still completes and clips are ranked by closeness to square dimensions

### Requirement: Canvas render geometry

The render SHALL produce a video whose frame dimensions exactly match the computed canvas dimensions, scaling each source scene to cover the frame and centre-cropping overflow, while keeping the existing voiceover, background music and captions behaviour.

#### Scenario: Rendered frame matches the canvas
- **WHEN** a job finishes rendering for any of the five canvases
- **THEN** the finished video's width and height equal the dimensions for that canvas and resolution preset

#### Scenario: Other render behaviour is unchanged
- **WHEN** a video is rendered on a new canvas
- **THEN** narration, music ducking and subtitles behave as they do for the existing canvases

### Requirement: Web canvas selection and presentation

The studio SHALL display all five canvases with their label and ratio, submit the selected canvas when creating a job, and reflect it in the poster preview, finished-video player, history format column and job detail. Existing jobs SHALL display the ratio for their stored format.

#### Scenario: Select and submit a canvas
- **WHEN** the user chooses square, portrait or cinema and creates a video
- **THEN** the request carries that format and the job detail shows its ratio

#### Scenario: Preview and player match the canvas
- **WHEN** the user selects or opens a job on a given canvas
- **THEN** the poster preview and video player use that canvas's aspect ratio

#### Scenario: History shows the canvas ratio
- **WHEN** the history table lists jobs of different canvases
- **THEN** each row shows its own ratio text (16:9, 9:16, 1:1, 4:5 or 21:9)

#### Scenario: Existing jobs still display
- **WHEN** a previously stored landscape or vertical job is opened after this change
- **THEN** it keeps its format and displays and plays with its original shape
