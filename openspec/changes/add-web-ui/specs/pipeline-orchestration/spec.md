# Spec Delta

## ADDED Requirements

### Requirement: Disable background music
The system SHALL accept a `--no-bgm` option that renders the video with the voiceover only, even when tracks exist in `assets/bgm/`; combining `--no-bgm` with `--bgm` SHALL be rejected as a usage error.

#### Scenario: Music turned off
- **WHEN** the user runs `python main.py "black holes" --no-bgm` and `assets/bgm/` contains tracks
- **THEN** the output video contains the voiceover and no music

#### Scenario: Conflicting options
- **WHEN** the user runs `python main.py "black holes" --no-bgm --bgm assets/bgm/track.mp3`
- **THEN** the command exits with a usage error and no run starts
