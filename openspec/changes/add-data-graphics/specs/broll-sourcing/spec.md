# Spec Delta

## ADDED Requirements

### Requirement: Skip footage for graphic scenes
When graphics are enabled for the run, B-roll sourcing SHALL NOT search or download footage for scenes that have a graphic, and SHALL NOT record a source for them. The step SHALL be complete when every scene without a graphic has a clip. When graphics are disabled, every scene SHALL be sourced as before, including scenes whose script carries a graphic.

#### Scenario: Mixed script
- **WHEN** a five-scene run with graphics enabled has graphics on scenes 2 and 4
- **THEN** footage is downloaded only for scenes 1, 3 and 5, and `sources.json` lists only those scenes

#### Scenario: Graphics turned off on resume
- **WHEN** a run created with graphics is resumed with graphics disabled
- **THEN** footage is sourced for the graphic scenes that have no clip, and the video renders with stock footage only
