# Spec Delta

## ADDED Requirements

### Requirement: Caption job options
Creating a job SHALL accept the optional caption fields `subtitles_enabled`, `subtitle_style`, `subtitle_position`, `subtitle_size`, `subtitle_color`, `subtitle_highlight_color`, `subtitle_words` (1–8) and `burn_subtitles`, with the values defined in `caption-options`. Given fields SHALL be stored in the job options and passed to the pipeline on every attempt, including resume. Omitted fields SHALL NOT be passed, so install defaults apply.

#### Scenario: Options passed to the pipeline
- **WHEN** a job is created with `subtitle_style: "highlight"` and `subtitle_words: 3`
- **THEN** the pipeline command for that job includes the matching style and words options on the first run and on resume

#### Scenario: Omitted options
- **WHEN** a job is created without caption fields
- **THEN** the pipeline command contains no caption flags other than `--no-subtitles` when subtitles are disabled

### Requirement: Caption presets in studio options
`GET /api/options` SHALL include the allowed caption styles, positions, sizes, colours, highlight colours, the words-per-caption range, and the current defaults.

#### Scenario: Presets listed
- **WHEN** the studio loads options
- **THEN** the response lists the three styles, three positions, three sizes, the colour presets, the range 1–8, and the defaults
