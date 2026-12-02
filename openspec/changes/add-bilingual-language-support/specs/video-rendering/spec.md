# Spec Delta

## MODIFIED Requirements

### Requirement: Burn styled subtitles
The system SHALL burn the subtitle cues into the video using the job language's default font (a bundled Bengali-capable font for `bn`), unless a font is configured (`SUB_FONT`, or `SUB_FONT_BN` for Bangla only), together with a configurable font size, colour and outline, positioned in the lower part of the frame. For a `bn` job with subtitles, the system SHALL fail before rendering when no font in `assets/fonts/` contains Bengali glyphs.

#### Scenario: Subtitles visible
- **WHEN** the video is rendered
- **THEN** each subtitle cue appears on screen during its time range

#### Scenario: Bangla conjuncts shaped
- **WHEN** a `bn` video with the cue `ক্ষমতা ও স্বাস্থ্য` is rendered
- **THEN** the conjuncts are drawn joined and the vowel signs sit in their correct positions, matching the reference frame

#### Scenario: No Bangla font
- **WHEN** a `bn` job with subtitles runs and `assets/fonts/` has no font with Bengali glyphs
- **THEN** the run fails in preflight with a message naming `assets/fonts/`

### Requirement: Output format
The system SHALL write an H.264/AAC MP4 at 30 fps to `output/`, at 1920×1080 by default or 1080×1920 when the vertical format is selected, named from the run timestamp and a filesystem-safe ASCII slug of the script title. Bangla titles SHALL be transliterated into the slug; when a slug would be empty, the name SHALL use the run's unique identifier instead of a shared constant.

#### Scenario: Default landscape output
- **WHEN** a run for "How Volcanoes Form" completes with default settings
- **THEN** `output/` contains an MP4 named like `20261201-153000_how-volcanoes-form.mp4` at 1920×1080, H.264 video and AAC audio

#### Scenario: Bangla title
- **WHEN** a run's script title is `ঢাকার যানজট`
- **THEN** the output file name contains an ASCII transliteration such as `dhakar-janjot`, not `video`
