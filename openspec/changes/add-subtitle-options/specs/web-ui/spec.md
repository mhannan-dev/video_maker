# Spec Delta

## ADDED Requirements

### Requirement: Subtitles section on the Generate Video form
The Generate Video form SHALL have a Subtitles section whose on/off control initially selects "No subtitles". When subtitles are on, it SHALL also show style, position, size, text colour, highlight colour (only for the highlight style), words per caption, and "Burn into video". Remaining caption defaults SHALL come from the studio options. Controls other than on/off SHALL be hidden when subtitles are off.

#### Scenario: No subtitles by default
- **WHEN** the user opens the Generate Video form and creates a video without changing Subtitles
- **THEN** "No subtitles" is selected and the request sends `subtitles_enabled: false`

#### Scenario: Choose caption look
- **WHEN** the user selects Box style, Top position and Large size, then creates a video
- **THEN** the create request includes `subtitle_style: "box"`, `subtitle_position: "top"` and `subtitle_size: "large"`

#### Scenario: Subtitles off hides options
- **WHEN** the user turns subtitles off
- **THEN** the other caption controls are hidden, and the request sends `subtitles_enabled: false` with no other caption fields

### Requirement: Caption preview
The form's preview poster SHALL show a sample caption reflecting the chosen style, position, size and colours, for the chosen format.

#### Scenario: Preview updates
- **WHEN** the user changes the position from Bottom to Middle
- **THEN** the sample caption on the poster moves to the middle

### Requirement: Subtitle download and settings on job detail
The job detail page SHALL show the job's caption settings and, for a finished job that has an SRT, a "Download SRT" link next to "Download MP4".

#### Scenario: Download link
- **WHEN** a finished job has subtitles enabled
- **THEN** the page shows Download SRT, linking to the job's subtitle file

#### Scenario: No subtitles
- **WHEN** a job was created with subtitles off
- **THEN** the page shows "Subtitles: off" and no Download SRT link
