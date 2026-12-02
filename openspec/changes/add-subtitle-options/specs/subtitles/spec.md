# Spec Delta

## ADDED Requirements

### Requirement: Keep word timestamps
The subtitles step SHALL save the transcribed words, with their start and end times, to `words.json` in the run workspace alongside `subtitles.srt`, so captions can be rebuilt with different settings without transcribing again.

#### Scenario: Words saved
- **WHEN** the subtitles step finishes
- **THEN** `words.json` lists every usable word with finite start < end, in time order

### Requirement: Fallback for workspaces without word timestamps
When a run needs word timestamps (the `highlight` style, or a words-per-caption value different from the one used for `subtitles.srt`) and `words.json` is missing, the render SHALL use the existing `subtitles.srt` with the `outline` style, log a warning naming the reason, and SHALL NOT re-run transcription.

#### Scenario: Old workspace with highlight
- **WHEN** a workspace created before this change is resumed with `subtitle_style: "highlight"`
- **THEN** the video renders with outline captions from `subtitles.srt`, and the log has a warning about missing word timestamps
