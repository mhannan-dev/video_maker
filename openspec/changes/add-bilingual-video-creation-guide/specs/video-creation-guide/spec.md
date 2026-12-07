# Spec Delta

## Purpose

Gives creators clear, in-product instructions for making and finding a video, using natural
English-Bangla code-switching while preserving the English names of controls in the interface.

## ADDED Requirements

### Requirement: Sidebar access to the video guide
The signed-in studio SHALL provide a `Video guide` sidebar link that opens `/guide` and shows an active navigation state while the guide is open.

#### Scenario: Open the guide from the sidebar
- **WHEN** a signed-in creator selects `Video guide`
- **THEN** the studio opens `/guide` and identifies the link as the current page

#### Scenario: Open the guide on a narrow screen
- **WHEN** a signed-in creator uses the sidebar at a narrow viewport
- **THEN** the guide link remains keyboard and screen-reader accessible and opens the same page

### Requirement: Mixed English-Bangla creation instructions
The guide SHALL explain the video creation workflow in mixed English and Bangla wording, retaining the exact English names of interface controls and covering creation through finding the finished video.

#### Scenario: Read the creation steps
- **WHEN** a creator opens `/guide`
- **THEN** the guide presents mixed English-Bangla instructions for entering a topic, choosing video settings and audio options, creating the video, following progress, and opening or downloading the result

#### Scenario: Follow named controls
- **WHEN** the guide refers to a control such as `Voiceover`, `Subtitles`, or `Background music`
- **THEN** it uses the same English label shown in the studio and explains the action in mixed English-Bangla wording

### Requirement: Explain generated and optional creator media
The guide SHALL explain that the topic is used to generate the story/voiceover script, narration, and stock B-roll, and that the optional `Your own media` section lets creators write their own script, upload a voice recording, and give any scene its own clip with a keep-sound choice. Scenes without creator media SHALL be described as using generated media.

#### Scenario: Understand generated content
- **WHEN** a creator reads the guide's script and footage steps
- **THEN** the guide explains that these are generated from the topic by default and that `Your own media` can replace the script, the narration or a scene's footage

#### Scenario: Choose own media
- **WHEN** a creator follows the guide to use their own media
- **THEN** it names `Write your own script`, `Split into scenes`, `Use my voice recording`, `Add your clip` and `Keep clip sound`, and explains that the topic is hidden when a script is supplied

### Requirement: Explain supported background-music import
The guide SHALL explain that creators can import an MP3 from YouTube Audio Library as background music and provide attribution details when the track requires them.

#### Scenario: Import a music track
- **WHEN** a creator follows the guide to add background music
- **THEN** it names `Use YouTube Audio Library music` and `Import and select track`, and explains the attribution fields

### Requirement: Guide remains independent of video generation
Reading the guide SHALL NOT create or modify a video job, change the selected video language, or alter any creation-form values.

#### Scenario: Browse the guide without creating a job
- **WHEN** a creator opens and reads the guide
- **THEN** no video job is submitted and the guide does not change the creator's video settings

### Requirement: Worked script and ElevenLabs example
The guide SHALL provide a selectable Bangla zinc-video sample, exact settings and scene keyword
examples. It SHALL distinguish generating narration with ElevenLabs from uploading an existing
MP3, explain narration-based duration, optional creator clips and configured stock-first AI
fallback. The example SHALL remain readable without horizontal page overflow at 375 px.

#### Scenario: Follow the worked example
- **WHEN** a creator reads the zinc example
- **THEN** they can find where to paste their script, split scenes, choose English visual keywords,
  select ElevenLabs or upload their existing recording, and create the combined video
