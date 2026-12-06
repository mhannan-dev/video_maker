# Spec Delta

## Purpose

Lets video jobs use stock footage the creator has already put anywhere under the project's `assets/` folder. The library is searched by scene keywords before the online stock providers; online search covers any scene the library cannot. Licence and source are carried into credits.

## ADDED Requirements

### Requirement: Library location setting
The pipeline SHALL read the local footage library from the folder named by `LOCAL_FOOTAGE_DIR`, default `assets`, resolved against the project root. An empty value SHALL disable the library. The setting SHALL be rejected with a validation error when the folder resolves outside the project's `assets/` directory.

#### Scenario: Default folder is used
- **WHEN** `LOCAL_FOOTAGE_DIR` is not set
- **THEN** the pipeline searches the whole `assets` folder tree for local footage

#### Scenario: Library disabled
- **WHEN** `LOCAL_FOOTAGE_DIR` is set to an empty value
- **THEN** no local footage is searched and online sourcing behaves exactly as before this change

#### Scenario: Folder outside assets rejected
- **WHEN** `LOCAL_FOOTAGE_DIR` resolves outside the project's `assets/` directory, including through `..` or a symbolic link
- **THEN** settings validation fails with a message naming `LOCAL_FOOTAGE_DIR` and no video job starts

#### Scenario: Missing folder
- **WHEN** the configured folder does not exist
- **THEN** the library is treated as empty, a warning is logged, and online sourcing continues

### Requirement: Whole folder tree is scanned
The library SHALL include video files in the configured folder and all its subfolders. It SHALL exclude the pipeline's own working folders: `assets/temp`, `assets/uploads`, `assets/bgm`, `assets/fonts` and any folder whose name starts with `.`. Symbolic links SHALL NOT be followed.

#### Scenario: Video in a subfolder found
- **WHEN** a video file is at `assets/free-stock-video/city/skyline.mp4`
- **THEN** it is part of the library

#### Scenario: Job workspaces excluded
- **WHEN** rendered or downloaded clips exist under `assets/temp/` or creator uploads exist under `assets/uploads/`
- **THEN** none of them are offered as library footage

### Requirement: Metadata files describe library entries
JSON metadata files anywhere in the scanned tree SHALL be read. Each SHALL be either a top-level list of records or an object with a `videos` list. A record's file name (`filename` or `file`) SHALL refer to a file in the same folder as the JSON file. An entry SHALL take its title, category, search query, provider, item id, page URL, author and licence from its record. The licence SHALL fall back to the object's top-level `license`/`license_url`.

#### Scenario: Download-record list is read
- **WHEN** a JSON file is a list of records with `filename`, `title`, `category`, `provider`, `source_url`, `license` and `license_url`
- **THEN** each record whose file exists next to the JSON file supplies that entry's metadata

#### Scenario: Plan object is read
- **WHEN** a JSON file is an object with top-level `license` and a `videos` list of records with `file`, `title`, `query` and `status`
- **THEN** each downloaded record supplies that entry's metadata using the top-level licence

#### Scenario: Unreadable metadata file
- **WHEN** a JSON file cannot be parsed or has neither shape
- **THEN** that file is skipped with a warning naming it, and other metadata files and video files are still used

### Requirement: Every usable video file is eligible
A video file SHALL be eligible when it is a regular file in the scanned tree and its shorter side meets `STOCK_MIN_SHORT_SIDE`. If a metadata record names the file, the record's status SHALL be missing or `downloaded`. A file with no metadata record SHALL still be eligible; its title SHALL be its file name.

#### Scenario: File without metadata used
- **WHEN** `assets/free-stock-video/100923-video-720.mp4` has no metadata record and is 1280×720
- **THEN** it is eligible and matched using the words in its file name

#### Scenario: Pending record ignored
- **WHEN** a record's status is `pending`, `downloading`, `failed` or `skipped`
- **THEN** that file is not selected for any scene

#### Scenario: Unsafe record path ignored
- **WHEN** a record's file name contains a directory part, is absolute, or names a symbolic link
- **THEN** that record supplies no metadata, and a symbolic link is never selected

#### Scenario: Low resolution ignored
- **WHEN** an entry's video is smaller than `STOCK_MIN_SHORT_SIDE` on its shorter side
- **THEN** that entry is not selected

### Requirement: Unknown licence is flagged
An entry with no recorded licence, or with a licence the pipeline does not recognise, SHALL be usable. Its source record SHALL mark the licence as unknown, using the recorded licence name if one exists. Credits SHALL say the licence must be checked before publishing. The run log SHALL report how many unknown-licence entries were used.

#### Scenario: Credits warn about unknown licence
- **WHEN** a scene uses a library file that has no licence metadata
- **THEN** that scene's credits line says "Licence unknown — check before publishing" and names the file

#### Scenario: Known licence preferred on ties
- **WHEN** a known-licence entry and an unknown-licence entry match a query with the same score
- **THEN** the known-licence entry is offered first

### Requirement: Keyword matching
An entry SHALL match a query by the share of the query's words found in its title, category, search query and file name. Matching SHALL ignore case and punctuation. An entry SHALL count as a match only when its score is at least `LOCAL_FOOTAGE_MIN_MATCH` (default `0.5`, range 0.1 to 1.0). Matches SHALL be ordered by score, then known licence first, then file path.

#### Scenario: Matching clip found
- **WHEN** the scene keyword is "cargo ship port" and an eligible entry is titled "Aerial view of busy shipping port" with search query "cargo ship"
- **THEN** that entry matches with a score of at least 0.5

#### Scenario: Weak match rejected
- **WHEN** only one of four query words appears in an entry's metadata and file name and the minimum match is 0.5
- **THEN** that entry is not offered for the query

#### Scenario: Invalid minimum rejected
- **WHEN** `LOCAL_FOOTAGE_MIN_MATCH` is outside 0.1 to 1.0 or is not a number
- **THEN** settings validation fails with a message naming `LOCAL_FOOTAGE_MIN_MATCH`

### Requirement: Library first, internet for the rest
In standard stock search, for every video query tier, the pipeline SHALL try unused library matches before online video providers. It SHALL use the best usable match. When no library entry matches, the scene SHALL be sourced from the online providers and fallbacks unchanged, so one video can combine library and internet footage.

#### Scenario: Local match preferred
- **WHEN** a scene keyword matches an eligible library entry and Pexels would also return results
- **THEN** the scene uses the library entry and no online search is needed for that scene

#### Scenario: Internet used when library has no match
- **WHEN** no library entry matches a scene's keyword
- **THEN** the scene is sourced from the online providers, photos, text cards or AI generation exactly as before this change

#### Scenario: Mixed video
- **WHEN** a three-scene script has library matches for scenes 1 and 3 only
- **THEN** scenes 1 and 3 use library files and scene 2 uses online footage in the same video

#### Scenario: Same clip not repeated
- **WHEN** two scenes in one video match the same library entry best
- **THEN** the second scene uses its next unused match or falls through to online search

### Requirement: Intelligent search prioritizes local footage
In intelligent stock search, the pipeline SHALL search the local library first and rank matching local entries among themselves using the existing scoring and candidate limit. It SHALL NOT query online video providers while a usable local match remains. If the local library has no match, or every local candidate fails download or quality validation, it SHALL continue to online video providers and rank those results as before. Every selected candidate SHALL retain its ranking record.

#### Scenario: Local match outranks online results
- **WHEN** intelligent mode is on and both a library entry and online clips match a scene
- **THEN** the pipeline ranks and selects a usable local entry without querying online video providers

#### Scenario: Online search follows a local miss
- **WHEN** intelligent mode is on and no library entry reaches the local match threshold
- **THEN** the pipeline queries and ranks online providers as before

#### Scenario: Online search follows unusable local candidates
- **WHEN** every matching local candidate fails download or quality validation
- **THEN** those entries are excluded for the current job and the pipeline queries online providers

### Requirement: Fill clips and cutaways use the library
When the pipeline searches extra footage to fill a scene or to add a subtle-effect cutaway, it SHALL first offer unused matching library entries, then online providers as before.

#### Scenario: Cutaway from the library
- **WHEN** subtle effects are on and a scene's cutaway keyword matches an unused library entry
- **THEN** that entry is used as the cutaway without an online search

### Requirement: Library files are copied and credited
A selected library file SHALL be copied into the job's workspace and validated like a downloaded clip. The library file SHALL never be moved, modified or deleted. The source record and credits SHALL carry the entry's provider, item id, page URL, author and licence when known. The record SHALL also carry the file's path relative to the library folder as `library_file`.

#### Scenario: Provenance kept
- **WHEN** a scene uses `free-stock-video/pexels-cargo-ship-on-tranquil-ocean-horizon-40462420-1080p.mp4`, recorded with provider pexels and the Pexels licence
- **THEN** the scene's source record has provider `pexels`, item id `40462420`, its Pexels page URL, licence `Pexels License` and that `library_file`, and the credits list the item

#### Scenario: Library unchanged after job
- **WHEN** a job that used library footage finishes, fails or has its workspace cleaned up
- **THEN** every file in the library is still present with the same content

#### Scenario: Copy fails validation
- **WHEN** a selected library file is unreadable or fails video validation
- **THEN** it is treated as unusable for that job and the next match or online provider is tried

### Requirement: Library counts as a footage source
The pipeline SHALL accept the library as an available footage source in preflight and B-roll checks. A job with no stock API key SHALL be allowed to run when the library is enabled and has at least one eligible entry.

#### Scenario: Run without API keys
- **WHEN** no Pexels, Pixabay or Unsplash key is configured and the library has eligible entries
- **THEN** preflight does not fail for missing stock provider keys

### Requirement: Library is part of the footage fingerprint
The B-roll inputs fingerprint SHALL include whether the library is enabled, its folder, the minimum match and an identity of the eligible entry set. Any change to those SHALL make previously sourced footage stale on resume.

#### Scenario: New footage added
- **WHEN** a job is resumed after an eligible file was added to or removed from the library
- **THEN** footage sourcing runs again instead of reusing the old sources

#### Scenario: Library unchanged
- **WHEN** a job is resumed with the same library contents and settings
- **THEN** existing sourced footage is reused
