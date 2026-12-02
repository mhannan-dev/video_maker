# Spec Delta

## Purpose

Creates original, editorially intentional videos with natural storytelling and visuals that fit each narrative beat across common video platforms.

## ADDED Requirements

### Requirement: Use an intentional narrative arc
Generated scripts SHALL use original, conversational narration with an opening that draws the viewer in, a coherent progression of ideas or events, and a closing that resolves or meaningfully concludes the topic.

#### Scenario: Script has a beginning, progression, and close
- **WHEN** the system generates a script for a video topic
- **THEN** its opening scene introduces a compelling hook, its middle scenes advance the topic, and its final scene provides a relevant conclusion

### Requirement: Match visual direction to each scene
Each scene's visual direction SHALL describe a concrete subject or action that supports that scene's narration, and the footage sequence SHALL prefer distinct, relevant clips when suitable footage is available.

#### Scenario: Scene visuals support the narration
- **WHEN** the system sources footage for a generated script
- **THEN** each search is based on its scene's narration rather than a generic video-wide keyword, and suitable distinct clips are preferred across scenes

### Requirement: Pace edits around narrative beats
The generated scene sequence SHALL give each narrative beat purposeful screen time, with scene changes aligned to changes in the narration rather than an arbitrary uniform split.

#### Scenario: Scene duration follows narration
- **WHEN** a scene introduces a new narrative beat
- **THEN** its visual remains aligned with that beat for the corresponding narration duration before the next scene begins

### Requirement: Keep the editorial style original and platform-agnostic
The system SHALL use broadly recognizable storytelling conventions suitable for common platforms, including YouTube and Facebook, without imitating a specific creator or claiming the generated video was human-authored.

#### Scenario: Original style across platforms
- **WHEN** the system generates a video without a platform-specific style request
- **THEN** it uses the same original, broadly applicable storytelling approach and makes no claim that a person created the video
