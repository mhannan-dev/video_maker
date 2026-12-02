# Spec Delta

## ADDED Requirements

### Requirement: Graphics step
The pipeline SHALL run the steps `script`, `broll`, `voiceover`, `subtitles`, `graphics`, `render` in that order. The `graphics` step SHALL be complete when graphics are disabled, when no scene has a graphic, or when every graphic scene has a clip with a matching fingerprint. The step SHALL make no network call.

#### Scenario: Old workspace resumes
- **WHEN** a workspace created before this change is resumed
- **THEN** the `graphics` step is treated as complete and the run behaves as before

#### Scenario: Step logged
- **WHEN** a run with graphics renders them
- **THEN** the log contains `Starting step graphics` and `Finished step graphics`

### Requirement: Graphics option
The CLI SHALL accept `--graphics`, which enables data graphics for the run and overrides `DATA_GRAPHICS`. `DATA_GRAPHICS` SHALL accept `on` or `off` (default `off`), and any other value SHALL fail configuration with an error naming the setting.

#### Scenario: Flag enables graphics
- **WHEN** `DATA_GRAPHICS=off` and the CLI runs with `--graphics`
- **THEN** graphics are enabled for that run

#### Scenario: Invalid setting
- **WHEN** `DATA_GRAPHICS=yes`
- **THEN** configuration fails with an error naming `DATA_GRAPHICS`
