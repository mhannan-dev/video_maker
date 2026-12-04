# Spec Delta

## Purpose

Defines how a scene is filled when its stock footage is shorter than the scene, and how footage whose shape differs from the canvas is framed, so finished videos never show a clip restarting mid-scene.

## ADDED Requirements

### Requirement: Scenes never loop their footage
A rendered scene SHALL NOT restart any clip from its beginning within the scene, in the plain and the effects render alike.

#### Scenario: Clip shorter than its scene
- **WHEN** a scene lasts 8 seconds and its clip lasts 5 seconds
- **THEN** no frame of the rendered scene repeats an earlier part of the clip after the clip's last frame was shown

#### Scenario: Clip long enough
- **WHEN** a scene's clip is at least as long as the scene
- **THEN** the scene shows the clip from its start at normal speed and stops at the scene's end, as today

### Requirement: Short clips are slowed within a limit
When a scene's main clip is shorter than the scene, the render SHALL first slow the clip down, to no less than 0.75× normal speed.

#### Scenario: Slowing covers the gap
- **WHEN** a scene lasts 6 seconds and its clip lasts 5 seconds
- **THEN** the clip plays at about 0.83× speed and fills the whole scene with no fill clip and no hold

#### Scenario: Slowing is not enough
- **WHEN** a scene lasts 10 seconds and its clip lasts 5 seconds
- **THEN** the clip plays at 0.75× speed and the remaining time is filled by the next fill rule

### Requirement: A fill clip covers the remaining time
B-roll sourcing SHALL download one extra unused clip for a scene whose main clip is shorter than the scene's estimated length. The render SHALL play it after the main clip.

#### Scenario: Fill clip available
- **WHEN** a scene's slowed main clip still leaves 2.5 seconds uncovered and the scene has a fill clip
- **THEN** the fill clip plays for the remaining 2.5 seconds, framed by the same rules as the main clip

#### Scenario: Fill clip provenance
- **WHEN** a fill clip is used
- **THEN** the job's source records list it for that scene with its provider, creator, page link and licence link, marked as a fill clip

#### Scenario: Fill clip not repeated
- **WHEN** fill clips are chosen
- **THEN** a fill clip is never a clip already used as a main, fill or cutaway clip by another scene of the same job

### Requirement: Last frame holds as the final resort
When slowing and the fill clip cannot cover the scene, the render SHALL hold the last shown frame for the remaining time and record that the scene was held.

#### Scenario: No fill clip found
- **WHEN** no unused fill clip exists for a scene that still has 1.5 seconds uncovered
- **THEN** the last frame is held for 1.5 seconds, the scene's total length is unchanged, and the hold is reported in the quality report

### Requirement: Scene length and sync are unchanged
Filling SHALL keep every scene exactly its planned length, so narration, subtitles and the total video length stay in sync.

#### Scenario: Total length preserved
- **WHEN** any scene is slowed, extended with a fill clip or held
- **THEN** the rendered video's length equals the sum of the planned scene lengths within one frame

### Requirement: Framing follows FRAME_FIT
The `FRAME_FIT` setting SHALL accept `auto`, `crop` or `blur` (default `auto`) and decide how footage that doesn't match the canvas shape is framed. Other values SHALL be rejected with an error naming the setting.

#### Scenario: Crop
- **WHEN** `FRAME_FIT=crop`
- **THEN** every clip is scaled to fill the canvas and cropped, as today

#### Scenario: Blur
- **WHEN** `FRAME_FIT=blur` and a clip's shape differs from the canvas
- **THEN** the whole clip is shown, scaled to fit and centred, over a blurred, darkened copy of itself that fills the canvas

#### Scenario: Auto with a large mismatch
- **WHEN** `FRAME_FIT=auto` and cropping a clip would discard more than 25% of its width or height (for example, a 16:9 clip in a 9:16 video)
- **THEN** the clip is framed with blur-fill

#### Scenario: Auto with a small mismatch
- **WHEN** `FRAME_FIT=auto` and cropping would discard 25% or less
- **THEN** the clip is cropped

#### Scenario: Invalid value
- **WHEN** `FRAME_FIT=stretch`
- **THEN** the run fails during configuration with an error that names `FRAME_FIT`

### Requirement: Framing can be chosen per job
`POST /api/jobs` SHALL accept an optional `frame_fit` of `auto`, `crop` or `blur`, store it with the job, and use the installation's `FRAME_FIT` when it is omitted. The CLI SHALL accept the same values with `--frame-fit`.

#### Scenario: Job stores its framing
- **WHEN** a job is created with `frame_fit: "blur"`
- **THEN** the job's options contain `frame_fit: "blur"` and its render uses blur-fill even if `FRAME_FIT` changes later

#### Scenario: Invalid framing
- **WHEN** a job is created with `frame_fit: "stretch"`
- **THEN** the response is 422 with a field error on `frame_fit`

### Requirement: Framing changes invalidate the render
The framing setting SHALL be part of the render's reuse check, so a resumed run re-renders when it changes and reuses the render when it does not.

#### Scenario: Changed framing
- **WHEN** a finished run is resumed with a different `FRAME_FIT`
- **THEN** the render step runs again and the earlier steps are reused

#### Scenario: Legacy runs
- **WHEN** a run rendered before this change is resumed with `FRAME_FIT=crop`
- **THEN** its render is treated as matching for framing purposes
