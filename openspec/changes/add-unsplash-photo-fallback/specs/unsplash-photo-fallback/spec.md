# Spec Delta

## Purpose

Provide a last-resort stock photo source so a scene without a Pexels or Pixabay video can still be rendered from an Unsplash photo instead of failing the job.

## ADDED Requirements

### Requirement: Optional Unsplash credentials

Settings SHALL accept `UNSPLASH_ACCESS_KEY` and `UNSPLASH_SECRET_KEY` from defaults, `.env`, environment or CLI overrides, as they do for other credentials. Both values SHALL be treated as secrets and redacted from logs and persisted records. Unsplash SHALL be enabled only when an access key is configured.

#### Scenario: Access key configured

- **WHEN** `UNSPLASH_ACCESS_KEY` is set and the other stock keys are absent
- **THEN** Unsplash is available as the stock source and neither key appears in logs or provenance records

#### Scenario: No access key

- **WHEN** `UNSPLASH_ACCESS_KEY` is blank
- **THEN** Unsplash is skipped and the remaining configured providers behave as before

### Requirement: Last-resort provider order

For each scene query the system SHALL try Pexels video, then Pixabay video, then Unsplash photo. A provider without a key, a provider error, or an empty result SHALL advance to the next provider. Unsplash SHALL be used only when no unused Pexels or Pixabay video is available for that query.

#### Scenario: Pixabay yields no unused video

- **WHEN** Pexels and Pixabay return no unused video for a scene keyword and an Unsplash access key is configured
- **THEN** the scene is sourced from an Unsplash photo

#### Scenario: Video remains available

- **WHEN** Pexels or Pixabay returns an unused video for the scene
- **THEN** Unsplash is not searched for that query

### Requirement: Bounded Unsplash search

The system SHALL search `GET https://api.unsplash.com/search/photos` with the scene keyword, the job's orientation, safe content filtering and a bounded result count, authenticating with the access key. Malformed results SHALL be skipped. The chosen photo SHALL be eligible for the output resolution and aspect and SHALL prefer a photo not already used by an earlier scene.

#### Scenario: Orientation and eligibility

- **WHEN** a landscape or vertical job searches Unsplash
- **THEN** the request uses the matching orientation and the selected photo is the best eligible unused result

#### Scenario: No usable photo

- **WHEN** Unsplash returns no eligible photo or the request fails
- **THEN** the failure is logged without secrets and the scene continues to its existing no-footage failure

### Requirement: Still-clip preparation

A chosen Unsplash photo SHALL be downloaded, verified as an image, and converted into a silent scene clip at the job's resolution and frame rate that the existing render can loop for the scene duration. A non-image download or conversion failure SHALL mark that photo unusable and advance to the next candidate or provider.

#### Scenario: Photo becomes a scene clip

- **WHEN** an Unsplash photo is selected for a scene
- **THEN** the scene has a valid silent video clip at the configured resolution and frame rate before B-roll is marked complete

#### Scenario: Invalid download

- **WHEN** the downloaded response is not an image or conversion fails
- **THEN** that photo is not used and sourcing advances without failing the job immediately

### Requirement: Unsplash provenance

Each Unsplash scene SHALL record its provider as `unsplash`, the photo identifier, page URL, photographer, keyword, dimensions and the Unsplash licence URL. The download URL and both credentials SHALL be excluded from persisted provenance.

#### Scenario: Studio shows the source

- **WHEN** an Unsplash scene is recorded
- **THEN** the job's sources expose the Unsplash provenance fields without the download URL or credentials

### Requirement: Readiness and setup guidance

Stock-footage readiness SHALL be true when Pexels, Pixabay or Unsplash is configured. Preflight SHALL require at least one of the three credentials and name the Unsplash access key in its error, without making Unsplash mandatory.

#### Scenario: Only Unsplash configured

- **WHEN** only `UNSPLASH_ACCESS_KEY` is configured
- **THEN** readiness is true and preflight passes the stock-footage check

#### Scenario: No stock credentials

- **WHEN** none of the three credentials is configured
- **THEN** preflight reports an actionable error naming the accepted keys

### Requirement: Intelligent mode stays last-resort

In intelligent search mode, Unsplash SHALL be searched only when the video providers yield no eligible candidate. When video candidates exist, the ranked pool SHALL not gain Unsplash results.

#### Scenario: Video candidates present

- **WHEN** intelligent search finds Pexels or Pixabay video candidates for a scene
- **THEN** Unsplash photos are not added to that scene's ranked pool

#### Scenario: No video candidates

- **WHEN** intelligent search finds no video candidate for a scene and Unsplash is configured
- **THEN** Unsplash photos are retrieved and ranked as the fallback
