# Spec Delta

## ADDED Requirements

### Requirement: Caption settings applied at render
The final render SHALL build the burned captions from the run's caption settings (style, position, size, colours and words per caption) on the narration timeline. With default settings, the render SHALL produce captions identical in text, timing and look to those before this change.

#### Scenario: Default render unchanged
- **WHEN** a run uses default caption settings
- **THEN** the caption text, timing and style match what the previous fixed configuration produced

#### Scenario: Top position
- **WHEN** a run uses `subtitle_position: "top"`
- **THEN** captions are drawn top-centre with a margin from the top edge

### Requirement: Render completion includes the SRT
When subtitles are enabled, the render step SHALL be complete only when both the MP4 and its `.srt` exist in `output/`.

#### Scenario: Missing SRT on resume
- **WHEN** a finished run with subtitles is resumed, and its `.srt` was deleted
- **THEN** the render step runs again and writes both files
