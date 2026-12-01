# Spec Delta

## Purpose

Provides the command-line entry point that runs the pipeline end to end, loads configuration and secrets, manages each run's workspace, and reports progress and failures clearly.

## ADDED Requirements

### Requirement: Command-line entry point
The system SHALL provide a command `python main.py "<topic>"` that runs script generation, B-roll sourcing, voiceover, subtitles and rendering in that order and prints the path of the finished video on success.

#### Scenario: End-to-end run
- **WHEN** the user runs `python main.py "how volcanoes form"` with valid configuration
- **THEN** a video is written to `output/` and its path is printed

### Requirement: Command-line options
The system SHALL accept options for target duration in seconds, output format (`landscape` or `vertical`), voice, language, and a specific BGM file, each overriding the corresponding configuration value.

#### Scenario: Vertical short
- **WHEN** the user runs `python main.py "black holes" --format vertical --duration 45`
- **THEN** the output video is 1080×1920 and its narration targets 45 seconds

### Requirement: Configuration from environment
The system SHALL load API keys and defaults from a `.env` file and environment variables, with environment variables taking precedence, and SHALL never print secret values in logs or errors.

#### Scenario: Secret not leaked
- **WHEN** a request to an external API fails
- **THEN** the error output does not contain any configured API key

### Requirement: Preflight checks
The system SHALL check, before any paid or long-running step, that required API keys are set and FFmpeg is available, and SHALL report every missing prerequisite in one message.

#### Scenario: Multiple prerequisites missing
- **WHEN** `DEEPSEEK_API_KEY` is unset and FFmpeg is not installed
- **THEN** the run stops before calling any API and the message names both problems

### Requirement: Per-run workspace
The system SHALL create a separate workspace directory under `assets/temp/` for each run, holding all intermediate files, and SHALL keep it after the run unless cleanup is requested with `--cleanup`.

#### Scenario: Workspace kept
- **WHEN** a run finishes without `--cleanup`
- **THEN** its workspace with `script.json`, clips, audio, `subtitles.srt` and `sources.json` remains on disk

#### Scenario: Cleanup requested
- **WHEN** a run finishes successfully with `--cleanup`
- **THEN** its workspace directory is removed and the final video remains in `output/`

### Requirement: Resume a run
The system SHALL accept `--resume <workspace>` and SHALL skip any step whose outputs already exist in that workspace, re-running only the missing steps.

#### Scenario: Resume after render failure
- **WHEN** a run failed during rendering and the user re-runs with `--resume` on its workspace
- **THEN** the script, clips, voiceover and subtitles are reused and only rendering runs

### Requirement: Progress and failure reporting
The system SHALL log the start and finish of each step, and on failure SHALL exit with a non-zero status and a message naming the step that failed and the workspace path.

#### Scenario: Step failure
- **WHEN** B-roll sourcing fails
- **THEN** the process exits non-zero and prints the failed step name and the workspace path for resuming
