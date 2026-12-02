# Spec Delta

## ADDED Requirements

### Requirement: Use graphic clips for graphic scenes
When graphics are enabled, the render SHALL use `graphics/scene_NN.mp4` for each graphic scene and the B-roll clip for every other scene, in scene order, with the same per-scene durations, concatenation, music ducking and captions as before.

#### Scenario: Mixed render
- **WHEN** scenes 1 and 3 use footage and scene 2 has a graphic
- **THEN** the final video shows footage, the graphic, then footage, with the voiceover aligned to each scene

### Requirement: Overlays never cover captions
Kicker strips, source tags and the logo SHALL be placed in layout zones computed from the caption position and video format, so that no overlay overlaps the caption area in either landscape or vertical format. Overlays SHALL be burned in the final mix pass. A run without kickers, graphics or a logo SHALL NOT add an overlay pass.

#### Scenario: Vertical source tag
- **WHEN** a vertical run shows a graphic with a source tag and captions at the bottom
- **THEN** the source tag is placed outside the caption zone and both are fully readable

#### Scenario: No overlays
- **WHEN** graphics are disabled and no logo is configured
- **THEN** the mix command is the same as before this change

### Requirement: Kicker label timing
A scene's kicker SHALL appear 0.3 s after the scene starts, slide in, and stay until 0.5 s before the scene ends, or until the scene ends if it is shorter than 1.5 s.

#### Scenario: Kicker on a six-second scene
- **WHEN** scene 3 starts at 12.0 s, lasts 6.0 s, and has a kicker
- **THEN** the kicker is visible from 12.3 s to 17.5 s
