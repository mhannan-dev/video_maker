# Spec Delta

## ADDED Requirements

### Requirement: Data graphics toggle
The Generate Video form SHALL offer a "Data graphics (beta)" toggle, off by default. Turning it on SHALL show the note "Charts and figures are written by AI. Check them before publishing." and SHALL send `graphics: true` with the job.

#### Scenario: Toggle on
- **WHEN** the user turns on Data graphics and creates a video
- **THEN** the create request includes `"graphics": true` and the warning note was visible

### Requirement: Figures and sources panel
The job detail page SHALL show a "Figures & sources" panel when the job has graphics, listing each graphic's scene, title, displayed value or values, and source, with the same review note. It SHALL show the Graphics step in the progress list only for jobs created with graphics.

#### Scenario: Review figures
- **WHEN** a finished job has graphics
- **THEN** the panel lists every figure and its source next to the video player

#### Scenario: Job without graphics
- **WHEN** a job was created without graphics
- **THEN** neither the panel nor the Graphics step is shown
