# Spec Delta

## ADDED Requirements

### Requirement: Presets fill common settings
The new-video form SHALL offer presets: YouTube Short / Reel, Explainer, Square post and Calm documentary. Choosing one SHALL set canvas, length, effects and caption style, and mark that preset as chosen. Every value SHALL stay editable afterwards. A preset SHALL only select values the studio offers: the length SHALL be the closest offered duration, and an unoffered canvas or caption style SHALL be left unchanged.

#### Scenario: Short preset
- **WHEN** the creator chooses "YouTube Short / Reel"
- **THEN** the canvas is vertical, the length is 15 seconds, effects are subtle, subtitles stay off with the highlight style ready for when they are switched on, and the preset is marked as chosen

#### Scenario: Edited after preset
- **WHEN** the creator chooses a preset, changes the length to 10 seconds and creates the video
- **THEN** the job request carries the preset's other values and a duration of 10

#### Scenario: Nearest allowed length
- **WHEN** a preset wants 20 seconds and the studio offers only 10 and 15 seconds
- **THEN** 15 seconds is selected

### Requirement: Advanced settings are folded
Resolution, frame rate, stock video search and unmatched scene visuals SHALL be inside a folded "Advanced settings" section, closed by default. The section SHALL open by itself while intelligent search is selected but not ready, or while the server reports an error for stock search mode or frame rate. Folding SHALL NOT change the values sent with the job.

#### Scenario: Closed by default
- **WHEN** the creator opens the new-video form
- **THEN** the advanced section is closed and still holds the resolution, frame rate, stock search and unmatched visuals controls

#### Scenario: Opens for a problem
- **WHEN** intelligent search is the default but is not ready
- **THEN** the advanced section is open so the setup warning is visible

### Requirement: Presets leave subtitles off
Presets SHALL NOT switch subtitles on. The caption style a preset chooses SHALL be used when the creator switches subtitles on.

#### Scenario: Subtitles after a preset
- **WHEN** the creator chooses a preset and then switches subtitles on
- **THEN** subtitles were off after the preset, and the caption style is the one the preset chose
