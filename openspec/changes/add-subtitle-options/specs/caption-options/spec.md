# Spec Delta

## Purpose

Lets the creator decide, for each video, whether captions are made, how they look, where they sit, how much text shows at once, and whether they are burned into the video or delivered as a file.

## ADDED Requirements

### Requirement: Subtitles on or off
New web/API jobs SHALL default to subtitles off when `subtitles_enabled` is omitted. Users SHALL be able to enable subtitles explicitly with `subtitles_enabled: true`. CLI runs SHALL retain their configured subtitle setting, with `--no-subtitles` disabling captions. When subtitles are off, transcription SHALL NOT run, no captions SHALL be burned, and no SRT file SHALL be produced.

#### Scenario: New job without a subtitle choice
- **WHEN** a new web/API job is created without a subtitle option
- **THEN** subtitles are off and the job skips transcription

#### Scenario: Subtitles off
- **WHEN** a job is created with `subtitles_enabled: false`
- **THEN** the subtitles step is skipped, the video has no captions, and no `.srt` is written to `output/`

### Requirement: Caption style
The caption style SHALL be one of `outline` (default), `box` or `highlight`. `outline` SHALL render text with an outline and no background. `box` SHALL render text on a semi-opaque dark box. `highlight` SHALL show the whole caption and change the colour of each word while it is spoken.

#### Scenario: Box style
- **WHEN** a job uses `subtitle_style: "box"`
- **THEN** every caption is drawn on a semi-opaque box behind the text

#### Scenario: Highlight style
- **WHEN** a job uses `subtitle_style: "highlight"` and a caption contains the words "trade grew fast"
- **THEN** while "grew" is spoken it is shown in the highlight colour, and the other two words in the text colour

### Requirement: Caption position
The caption position SHALL be `bottom` (default), `middle` or `top`, and SHALL apply in both landscape and vertical formats with a margin from the frame edge.

#### Scenario: Middle captions on vertical video
- **WHEN** a vertical job uses `subtitle_position: "middle"`
- **THEN** captions are centred vertically and horizontally

### Requirement: Caption size and colour
The caption size SHALL be `small`, `medium` (default) or `large`. The text colour SHALL be `white` (default) or `yellow`, and the highlight colour SHALL be `yellow` (default), `green` or `cyan`. Sizes SHALL scale with the output resolution. When no job option is given, the install defaults (`SUB_FONT_SIZE`, `SUB_COLOR`) SHALL apply.

#### Scenario: Large yellow captions
- **WHEN** a job uses `subtitle_size: "large"` and `subtitle_color: "yellow"`
- **THEN** captions are larger than the medium size and drawn in yellow

#### Scenario: Install defaults
- **WHEN** a job sets no size or colour, and `.env` has `SUB_FONT_SIZE=28`
- **THEN** captions use font size 28 and the `SUB_COLOR` colour

### Requirement: Words per caption
A run SHALL accept 1–8 words per caption (default `SUB_MAX_WORDS`). Captions SHALL still break at sentence ends and SHALL stay on screen for at most three seconds.

#### Scenario: Two words per caption
- **WHEN** a job uses `subtitle_words: 2`
- **THEN** no caption contains more than two words

#### Scenario: Out of range
- **WHEN** a job is created with `subtitle_words: 9`
- **THEN** the request is rejected with `422` naming `subtitle_words`

### Requirement: Burn-in or file only
With `burn_subtitles` true (default), captions SHALL be burned into the video. With it false, the video SHALL be rendered without captions, and the SRT file SHALL still be produced.

#### Scenario: File only
- **WHEN** a job uses `burn_subtitles: false` with subtitles enabled
- **THEN** the MP4 has no burned captions and `output/<video name>.srt` exists

### Requirement: SRT deliverable
When subtitles are enabled, the run SHALL write `output/<video name>.srt`, with the same base name as the MP4, using the job's words-per-caption setting. The web API SHALL serve it from `GET /api/jobs/{id}/subtitles` as a download, and SHALL return `404` when the job has no SRT.

#### Scenario: Download SRT
- **WHEN** a finished job with subtitles requests its SRT
- **THEN** the response is a `text/plain` UTF-8 attachment named like the video with a `.srt` extension

#### Scenario: No subtitles
- **WHEN** a job created with subtitles off requests its SRT
- **THEN** the response is `404`

### Requirement: Option validation and defaults
Every caption option SHALL be optional, both in the API and in the CLI. Unknown values SHALL be rejected (`422` in the API, a CLI usage error, or a configuration error naming the setting for `.env`). The defaults SHALL reproduce the current caption look.

#### Scenario: Default job unchanged
- **WHEN** a job is created with no caption options
- **THEN** captions are white, outlined, bottom-centre, medium size, with `SUB_MAX_WORDS` words per caption, as before this change

#### Scenario: Unknown style
- **WHEN** `.env` has `SUB_STYLE=neon`
- **THEN** configuration fails with an error naming `SUB_STYLE` and the allowed values
