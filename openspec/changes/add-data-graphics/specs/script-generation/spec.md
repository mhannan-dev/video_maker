# Spec Delta

## ADDED Requirements

### Requirement: Optional kicker label per scene
When data graphics are enabled, a scene MAY carry a `kicker` string of at most 40 characters, shown as a lower-third label during that scene. At most one scene in three MAY have a kicker. A longer kicker, or too many kickers, SHALL fail validation and trigger the existing retry.

#### Scenario: Valid kicker
- **WHEN** a scene has `"kicker":"Trade deficit"`
- **THEN** the script passes validation

#### Scenario: Kicker too long
- **WHEN** a kicker has 41 characters
- **THEN** validation fails with an error naming that scene's `kicker`

### Requirement: Graphic scenes keep narration and keyword
A scene with a graphic SHALL still have non-empty `narration` and `visual_keyword`, so the run can fall back to stock footage if graphics are later turned off for a resume.

#### Scenario: Graphic scene without keyword
- **WHEN** a scene has a graphic but an empty `visual_keyword`
- **THEN** validation fails as it does for any scene without a keyword
