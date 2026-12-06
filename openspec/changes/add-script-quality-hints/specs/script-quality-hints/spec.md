## ADDED Requirements

### Requirement: Evaluate narration pacing and script duration
The system SHALL estimate speech with the selected language's words-per-minute rate from `pipeline/languages.py`. Scene narration under 2 seconds SHALL receive `narration/too_short`; narration over 8 seconds SHALL receive `narration/too_long`. Total speech more than 15% above or below selected video duration SHALL receive `script/duration_mismatch`. Bangla narration containing Bengali or Latin digits SHALL receive `narration/digits`.

#### Scenario: Identify pacing issues in Bangla and English
- **WHEN** a script contains narration estimated under 2 seconds or over 8 seconds at its selected language rate
- **THEN** the affected scene receives a `too_short` or `too_long` narration hint

#### Scenario: Identify total duration mismatch
- **WHEN** total estimated speech is more than 15% shorter or longer than selected video duration
- **THEN** the script receives a `duration_mismatch` hint

#### Scenario: Identify visual keyword issues
- **WHEN** a scene keyword is non-English, wholly abstract, one word, longer than five words, or repeats the previous keyword
- **THEN** the scene receives the corresponding visual-keyword hint

#### Scenario: Identify a local footage match
- **WHEN** existing local-library search finds footage for a scene keyword
- **THEN** the scene receives a positive `local_match` hint

#### Scenario: Suggest spelling Bangla numbers out
- **WHEN** Bangla narration contains Bengali or Latin digits
- **THEN** the scene receives a `digits` hint

### Requirement: Evaluate visual keywords
The system SHALL hint keywords with no Latin letters (`not_english`), keywords made only of documented abstract words (`abstract`), one-word phrases (`too_short`), phrases over five words (`too_long`), and a trimmed case-insensitive match to the previous scene (`repeated`). An existing local footage match SHALL produce a positive `local_match`. Abstract terms SHALL live in one documented, extensible list. Local matching SHALL use the existing local-library search without online requests.

#### Scenario: Identify a visual keyword issue
- **WHEN** a scene keyword meets one of the listed visual keyword conditions
- **THEN** the scene receives its corresponding hint

#### Scenario: Identify a local footage match
- **WHEN** existing local-library search finds footage for a scene keyword
- **THEN** the scene receives a positive `local_match` hint

### Requirement: Return hints from script draft and split APIs
`POST /api/scripts/draft` SHALL return `{title, scenes, hints}` and `POST /api/scripts/split` SHALL return `{title, scenes, fallback, hints}`. Existing fields and validation behavior SHALL remain. The split endpoint SHALL preserve creator narration unchanged.

#### Scenario: Draft returns quality hints
- **WHEN** a valid draft request succeeds
- **THEN** its response contains a script and a list of hints with the documented shape

#### Scenario: Split returns hints without rewriting narration
- **WHEN** a valid script is split into scenes
- **THEN** its response contains hints and the concatenated scene narration equals the creator's submitted script

### Requirement: Check edited scripts
The system SHALL provide `POST /api/scripts/check`, protected by the same authentication and CSRF requirements as the other mutating script routes. Its body SHALL contain `title`, `scenes`, `duration`, and `language`; its response SHALL be `{hints: [...]}`. Invalid fields SHALL return 422. The check SHALL be deterministic, require no AI key, and perform only local-library matching.

#### Scenario: Check a valid edited script
- **WHEN** an authenticated creator submits a valid script, duration, and language
- **THEN** the API returns 200 with the current advisory hints

#### Scenario: Reject an invalid edited script
- **WHEN** the submitted script, duration, or language is invalid
- **THEN** the API returns 422 field errors

#### Scenario: Protect the check route
- **WHEN** a request is unauthenticated or has invalid CSRF protection
- **THEN** the API returns 401 or 403 and does not evaluate the script

### Requirement: Display script hints in the Studio
The web app SHALL show warnings beside scene fields and positive local matches in a positive style. A warning-tip summary SHALL appear above the scenes. Editing SHALL call `/api/scripts/check` through `web/lib/api.ts` with debounce. Hints SHALL not disable video creation.

#### Scenario: Review an AI drafted script
- **WHEN** a creator reviews or edits a generated draft
- **THEN** scene hints and the warning-tip summary appear without blocking video creation

#### Scenario: Edit a pasted script
- **WHEN** a creator splits a pasted script and edits a scene keyword
- **THEN** a debounced check refreshes its hints while narration remains verbatim

### Requirement: Suggest creator media for weak visual keywords
For creator-script scenes with `abstract` or `not_english` keyword hints, the Studio SHALL explain that the creator can upload a clip for the scene.

#### Scenario: Suggest uploading a clip
- **WHEN** a creator-script scene has an `abstract` or `not_english` keyword hint
- **THEN** the Studio tells the creator they can upload their own clip

### Requirement: Teach script writing in the Bangla guide
The Bangla guide SHALL recommend one idea per scene, 10–15 Bangla words per scene, English camera-ready keywords of 2–4 words, no repeated keywords, and numbers written in words.

#### Scenario: Read the script-writing guidance
- **WHEN** a creator opens the Bangla guide
- **THEN** the guide presents the five script-writing recommendations

#### Scenario: Create while hints are visible
- **WHEN** a creator starts video creation while advisory hints remain
- **THEN** video creation proceeds normally
