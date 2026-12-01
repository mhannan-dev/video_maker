# Spec Delta

## ADDED Requirements

### Requirement: Pause before rendering
The system SHALL accept `--stop-before render`. With it, the run SHALL complete every step before render, log `Paused before step render in workspace <path>`, print the workspace path, and exit with status 0 without producing a video. A later `--resume` of that workspace without the option SHALL render normally.

#### Scenario: Pause
- **WHEN** the user runs `python fast_api/main.py "black holes" --stop-before render`
- **THEN** script, B-roll, voiceover and subtitles complete, no video is written, the pause line is logged, and the exit status is 0

#### Scenario: Finish later
- **WHEN** the user then runs `--resume` on that workspace without `--stop-before`
- **THEN** only the render step runs and the video is written to `output/`

#### Scenario: Invalid step name
- **WHEN** the user passes `--stop-before upload`
- **THEN** the command exits with a usage error listing the allowed value `render`
