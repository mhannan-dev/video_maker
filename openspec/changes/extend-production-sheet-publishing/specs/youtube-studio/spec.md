## ADDED Requirements

### Requirement: Production sheet publishing fields
`POST /api/projects` SHALL accept optional `publish_title` (1–100 characters), `platforms` (one or more of `youtube`, `facebook`, `instagram`, default `["youtube"]`), `video_type` (`reel`, `short` or `long`, default `short`), `voiceover_provider` (`elevenlabs`, `edge` or `own_recording`), `voiceover_script` (at most 8,000 characters) and `meta_tags`, and SHALL store them with the sheet. `description` SHALL remain optional. Invalid values SHALL return 422 field errors.

#### Scenario: Import a sheet with publishing fields
- **WHEN** a creator imports a sheet with a publishing title, platforms YouTube and Instagram, video type reel, ElevenLabs voiceover, a voiceover script and meta tags
- **THEN** the saved project returns those values

#### Scenario: Older sheet without publishing fields
- **WHEN** a creator imports a sheet with none of the publishing fields
- **THEN** the project is saved with platforms `["youtube"]`, video type `short`, no publishing title, no voiceover provider, an empty voiceover script and no meta tags

#### Scenario: Unknown platform
- **WHEN** a sheet lists the platform `tiktok`
- **THEN** the API returns 422 and creates no project

### Requirement: Friendly publishing input is normalized
The API SHALL ignore case and surrounding spaces, accept `platforms` and `meta_tags` as a comma-separated string, map `reels`, `shorts`, `long video` and `long-form` to video types, map `Eleven Labs`, `11labs`, `my voice` and `own voice` to providers, and drop duplicate platforms and tags.

#### Scenario: Words instead of codes
- **WHEN** a sheet has `"platforms": "YouTube, Instagram"`, `"video_type": "Reels"` and `"voiceover_provider": "Eleven Labs"`
- **THEN** the saved sheet has `["youtube", "instagram"]`, `reel` and `elevenlabs`

### Requirement: Meta tags fit the upload limit
Each meta tag SHALL be 1–100 characters, and all tags together, joined by commas, SHALL be at most 500 characters. A longer set SHALL return 422.

#### Scenario: Too many tag characters
- **WHEN** a sheet's meta tags add up to more than 500 characters
- **THEN** the API returns 422 for `meta_tags`

### Requirement: Dashboard shows publishing details
Each production project card SHALL show the publishing title (or the working title when none is set), the platforms, the video type with its canvas (Reel and Short: vertical 9:16; Long: landscape 16:9), the voiceover provider and the meta tags, and the teleprompter SHALL show the voiceover script when one is set. Projects saved before this change SHALL display with the defaults.

#### Scenario: Card for a reel
- **WHEN** a project has video type `reel` and platforms Facebook and Instagram
- **THEN** its card shows "Reel · Vertical 9:16" and "Facebook · Instagram"
