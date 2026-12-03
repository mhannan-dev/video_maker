# Spec Delta

## Purpose

Decides what each scene shows when no suitable stock video exists for its keyword, so every scene gets a relevant visual and a missing keyword never shows unrelated footage or fails the job.

## ADDED Requirements

### Requirement: Per-scene visual search order
For each scene, the system SHALL use the first unused match from this order, trying Pexels before Pixabay at every step: a video for the full keyword, a photo for the full keyword, a video for the keyword's first word, a photo for the keyword's first word, and finally a text card. Photo steps SHALL be skipped when photo fallback is off.

#### Scenario: Video found
- **WHEN** a video matches the full keyword
- **THEN** the scene uses that video and no photo search is made

#### Scenario: Photo before broader video
- **WHEN** no video matches "chemical ripened mango" but a photo does
- **THEN** the scene uses that photo, and no search for "chemical" is made

#### Scenario: Text card as last resort
- **WHEN** no video or photo matches the full keyword or its first word
- **THEN** the scene becomes a text card and the job continues

### Requirement: Generic keyword only without cards
The configured `FALLBACK_KEYWORD` SHALL be searched (video, then photo) only when text cards are off. It SHALL be tried after the first-word step and before the scene fails.

#### Scenario: Cards on
- **WHEN** `.env` has `FALLBACK_KEYWORD=nature`, cards are on, and nothing matches the scene keyword
- **THEN** no search for "nature" is made and the scene becomes a text card

#### Scenario: Cards off
- **WHEN** cards are off and nothing matches the scene keyword or its first word
- **THEN** "nature" is searched, and the job fails with "No footage for scene N" only if that finds nothing as well

### Requirement: No repeated footage within a job
A video or photo already used by an earlier scene of the same job SHALL NOT be used again. When every match for a scene has already been used, the scene SHALL become a text card, or fail when cards are off.

#### Scenario: Only used clips left
- **WHEN** scene 4's keyword returns only the video already used by scene 2
- **THEN** scene 4 becomes a text card instead of repeating that video

### Requirement: Photo scenes move
A photo scene SHALL be shown for exactly the scene's duration at the job's format, resolution and frame rate, cropped to fill the frame, with a slow continuous zoom or pan. Consecutive photo scenes SHALL NOT use the same motion.

#### Scenario: Photo fills a vertical frame
- **WHEN** a landscape photo is used in a vertical 1080×1920 job for a 4.2 s scene
- **THEN** that scene's segment is 1080×1920, lasts 4.2 s, and its first and last frames differ

### Requirement: Text card content and look
A text card SHALL show the first sentence of the scene's narration, cut at a word boundary to at most 60 characters with "…" when cut, centred on a solid `CARD_BACKGROUND` colour in `CARD_TEXT_COLOR`, with the text fading in. Text SHALL use the font chosen for that job's subtitles and SHALL keep clear of the caption area.

#### Scenario: Long narration
- **WHEN** a scene's narration starts "কেমিক্যাল দেওয়া আম চেনার সবচেয়ে সহজ উপায় হলো রং আর গন্ধ খেয়াল করা।"
- **THEN** the card shows at most 60 characters of that sentence, ending with "…", in correctly shaped Bangla

#### Scenario: Invalid colour
- **WHEN** `.env` has `CARD_BACKGROUND=navy`
- **THEN** configuration fails with an error naming `CARD_BACKGROUND` and the expected `#RRGGBB` form

### Requirement: Fallback settings
`FALLBACK_PHOTOS` and `FALLBACK_CARDS` SHALL default to on. When text cards are on, preflight SHALL require FFmpeg's subtitles (libass) filter, whether or not subtitles are enabled. With both settings off, sourcing SHALL behave as before this change, except that used footage is never repeated.

#### Scenario: Both off
- **WHEN** `FALLBACK_PHOTOS=false` and `FALLBACK_CARDS=false` and nothing matches a scene
- **THEN** only videos are searched, including the generic keyword, and the job fails naming the scene and the keywords tried

#### Scenario: Cards need libass
- **WHEN** cards are on, subtitles are off, and FFmpeg lacks the subtitles filter
- **THEN** preflight fails with a message naming the libass requirement

### Requirement: Fallback provenance
Every scene's source record SHALL carry `kind` (`video`, `photo` or `card`). Photo records SHALL keep their provider, ID, author, page URL, keyword and licence URL. Card records SHALL use provider `generated`, with empty author and page URL and no licence URL. `GET /api/jobs/{id}/sources` SHALL return `kind` for every record, and records stored before this change SHALL report `video`. The job log SHALL name each scene that used a photo or card and the keywords that found no video.

#### Scenario: Mixed sources listed
- **WHEN** a finished job used a video for scene 1, a photo for scene 2 and a card for scene 3
- **THEN** its sources response lists kinds `video`, `photo` and `card`, and only the first two have licence URLs

#### Scenario: Older job
- **WHEN** sources are read for a job finished before this change
- **THEN** every record reports `kind` `video`

### Requirement: Fallbacks shown on the job page
The "Behind the footage" table SHALL label photo scenes "Photo" and card scenes "Text card · no footage found". Card rows SHALL have no external link or licence link.

#### Scenario: Card row
- **WHEN** the user opens a job whose scene 3 is a text card
- **THEN** scene 3's row reads "Text card · no footage found" and has no "View clip" link
