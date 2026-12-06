# Spec Delta

## Purpose

Lets the project search and download free Coverr stock videos and music by query, orientation and media type, from a command-line tool and inside the video pipeline. The Coverr key, rate limit and licence conditions are respected, and every downloaded item keeps its licence and credit metadata.

## ADDED Requirements

### Requirement: Coverr is enabled by an API key
Coverr SHALL be used only when `COVERR_API_KEY` is set to a non-empty value. The key SHALL be sent only in the `x-api-key` request header to `https://api.coverr.co`, never as the `api_key` query parameter or in any URL. It SHALL never be written to logs, records, credits, metadata files or error messages.

#### Scenario: No key configured
- **WHEN** `COVERR_API_KEY` is empty or unset
- **THEN** no request is sent to Coverr, the pipeline sources footage exactly as without this change, and the command-line tool exits with a message naming `COVERR_API_KEY`

#### Scenario: Key not in the URL
- **WHEN** any Coverr request is sent
- **THEN** its URL has no `api_key` parameter and the key appears only in the `x-api-key` header

#### Scenario: Key and tokens never logged
- **WHEN** a Coverr search or download fails and the error is logged or printed
- **THEN** the message contains neither the API key nor a signed media URL or its `token` query string

### Requirement: Video search by query and orientation
A Coverr video search SHALL send `GET /videos` with the query, at most 10 results, `urls=true` and a filter for free, non-AI-generated videos. Portrait SHALL request `is_vertical:true`, landscape SHALL drop vertical results, and `any` SHALL apply no orientation rule. Results SHALL be checked again on the client: premium, AI-generated or sponsored hits, hits without an id or with an empty `mp4_download`, and hits below the minimum short side SHALL be dropped.

#### Scenario: Premium or AI result dropped
- **WHEN** a response contains a hit with `is_premium: true` or `is_ai_generated: true`
- **THEN** that hit is not returned

#### Scenario: Empty download URL dropped
- **WHEN** a hit's `urls.mp4_download` is an empty string
- **THEN** that hit is not returned

#### Scenario: Portrait request
- **WHEN** a video search asks for portrait orientation
- **THEN** the request filter includes `is_vertical:true` and no horizontal hit is returned

### Requirement: Music search by query
A Coverr audio search SHALL send `GET /audios` with the query, at most 10 results and the filter `is_premium:false`. It SHALL optionally narrow results by genre. It SHALL return only free published tracks with an id and a non-empty download URL. The URL SHALL be `masterDownload`, or `previewDownload` when the master is empty. Each result SHALL carry its title, genres, moods, duration and creator if one is given.

#### Scenario: Free track found
- **WHEN** an audio search for "corporate" returns a free track with a `masterDownload` URL
- **THEN** the result has the track's id, title, genres, moods, duration and that download URL

#### Scenario: Premium track dropped
- **WHEN** a response contains a track with `isPremium: true`
- **THEN** that track is not returned

### Requirement: Images are not offered by Coverr
The Coverr tool SHALL reject the media type `image` with a message saying the Coverr API has no image endpoint and naming the existing photo providers. It SHALL make no request.

#### Scenario: Image type requested
- **WHEN** the tool is run with `--type image`
- **THEN** it exits with a non-zero status and that message, and no request is sent

### Requirement: Bounded, safe downloads
Downloads SHALL use the URL from the current search response; signed URLs SHALL never be stored. A download SHALL be written atomically and SHALL fail without leaving a partial file when it is empty, truncated, or larger than 500 MB. A downloaded video SHALL pass the existing ffprobe video check before it is used or kept.

#### Scenario: Oversized file
- **WHEN** a download declares or streams more than 500 MB
- **THEN** it fails, no partial file remains, and the next candidate or provider is tried

#### Scenario: No signed URL stored
- **WHEN** a Coverr item is downloaded by the tool or used in a job
- **THEN** no metadata file, source record, credit or log contains its media URL or token

### Requirement: Rate limits and failures are misses
All Coverr requests in one process SHALL share an hourly budget (default 45, under the Demo limit of 50). After HTTP 429 (honouring `Retry-After`), or once the budget is used up, no further Coverr request SHALL be sent until the window resets. A timeout, an HTTP error, a 429 or a malformed response SHALL yield no results, not an exception.

#### Scenario: Rate limited
- **WHEN** Coverr answers HTTP 429
- **THEN** the search returns no results and no further Coverr request is sent until the window has passed

#### Scenario: Malformed response
- **WHEN** Coverr returns JSON without a `hits` list
- **THEN** the search returns no results and nothing is raised to the caller

### Requirement: Command-line search and download
`python -m pipeline.coverr search` SHALL print matching items (id, title, size or duration). `python -m pipeline.coverr download` SHALL download at most 10 items per run, skipping items already saved. It SHALL accept `--type video|audio`, `--query`, `--orientation landscape|portrait|any` (videos), `--genre` (audio), `--limit` and `--dry-run`.

#### Scenario: Download videos
- **WHEN** `python -m pipeline.coverr download --type video --query "city night" --limit 3` runs with a valid key
- **THEN** up to three free videos are saved under `assets/free-stock-video/coverr/`, and the folder's `coverr-videos.json` gains one record per file

#### Scenario: Limit capped
- **WHEN** `--limit 50` is given
- **THEN** the command refuses with a message that at most 10 items can be downloaded per run

#### Scenario: Already saved
- **WHEN** an item with the same Coverr id is already recorded as downloaded
- **THEN** it is not downloaded again

### Requirement: Downloaded media keeps licence metadata
Each video saved by the tool SHALL get a record in `assets/free-stock-video/coverr/coverr-videos.json`, in the local footage library's record-list shape. The record SHALL include file name, title, query, provider `coverr`, id, Coverr licence name and URL, attribution and dimensions. Each music track SHALL get the music library's `assets/bgm/<file>.json` sidecar, with `source: coverr`, required attribution and the attribution text.

#### Scenario: Video found by the local library
- **WHEN** a video was saved by the tool for the query "city night"
- **THEN** a later job whose scene keyword is "city night" can select it from the local footage library, with Coverr credit

#### Scenario: Music credited
- **WHEN** a job uses a track saved by the tool from `assets/bgm`
- **THEN** the job's credits contain the track title and "Music by <creator> on Coverr" (or "Music on Coverr")

### Requirement: Coverr is a scene video provider
When the key is set, the pipeline SHALL search Coverr for scene videos after the local library, Pexels and Pixabay, and before Wikimedia Commons and Internet Archive. This SHALL apply in standard mode, in intelligent pooling (ranked by the existing scoring), for fill clips and for cutaways.

#### Scenario: Earlier provider wins
- **WHEN** Pexels returns a usable clip for a scene's keyword
- **THEN** Coverr is not searched for that tier

#### Scenario: Coverr fills a gap
- **WHEN** the library, Pexels and Pixabay have no usable clip and Coverr returns a free matching video
- **THEN** the scene uses the Coverr video and its source record has provider `coverr` and no URL

### Requirement: Coverr attribution in credits
Credits SHALL list every scene, fill clip or cutaway that uses a Coverr video as "Video by <creator> on Coverr", or "Video on Coverr" when no creator is given. The entry SHALL include a coverr.co link, the licence link `https://coverr.co/license` and "Attribution required".

#### Scenario: Credit line
- **WHEN** a scene uses a Coverr video with no creator listed
- **THEN** the credits contain "Video on Coverr", `https://coverr.co`, `https://coverr.co/license` and "Attribution required"

### Requirement: Coverr configuration in status and fingerprint
The B-roll fingerprint SHALL record whether Coverr is configured. The setup status "Stock footage" check SHALL count `COVERR_API_KEY` as an available stock provider.

#### Scenario: Key added before resume
- **WHEN** a job is resumed after `COVERR_API_KEY` was added
- **THEN** footage sourcing runs again instead of reusing old sources

#### Scenario: Status with only Coverr
- **WHEN** only `COVERR_API_KEY` is set among stock provider keys
- **THEN** the setup status reports stock footage as available
