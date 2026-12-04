# Spec Delta

## Purpose

Records what each media source's licence allows, uses only sources that permit commercial use, and produces ready-to-paste credits with an honest notice of what still needs human review.

## ADDED Requirements

### Requirement: A versioned licence registry describes every media source
The system SHALL keep a registry with one entry per media source: Pexels, Pixabay, Unsplash, user-provided library clips and imported music. Each entry SHALL state an ID, a version, the licence name and URL, whether commercial use is allowed, whether attribution is `required`, `requested` or `none`, and any provider obligations.

#### Scenario: Registry content
- **WHEN** the registry is loaded
- **THEN** every footage provider the pipeline can search has an entry, and every entry has all the listed fields

#### Scenario: Registry version change
- **WHEN** an entry's terms are updated
- **THEN** its version changes, and records made earlier keep the version they were made under

### Requirement: Only registered commercial-use sources are selected
Footage SHALL be selected only from sources with a registry entry that allows commercial use. Other sources SHALL be skipped as if they had no results.

#### Scenario: Unregistered provider
- **WHEN** a provider without a registry entry returns candidates
- **THEN** none of them is selected, and the log says the provider has no licence entry

#### Scenario: Non-commercial licence
- **WHEN** a registry entry says commercial use is not allowed
- **THEN** that source's candidates are never selected

### Requirement: Source records carry licence details
Each footage source record (main, fill and cutaway) SHALL include the registry entry ID, its version, the licence name, the licence URL and the attribution level, and `/api/jobs/{job_id}/sources` SHALL return these fields.

#### Scenario: New job sources
- **WHEN** a job's sources are requested
- **THEN** each record has `license_id`, `license_version`, `license_name`, `license_url` and `attribution` (`required`, `requested` or `none`)

#### Scenario: Legacy sources
- **WHEN** sources recorded before this change are requested
- **THEN** they are returned as before, without the new fields, and nothing fails

### Requirement: Provider obligations are carried out
When a registry entry lists a provider obligation for using media, the system SHALL fulfil it when that media is selected, and a failure to do so SHALL be logged without failing the job.

#### Scenario: Unsplash download notification
- **WHEN** an Unsplash photo is selected for a scene
- **THEN** the provider's download-tracking endpoint is called once for that photo, without storing the signed link

### Requirement: A credits file is produced for every finished video
After the final video is written, the render step SHALL write a plain-text credits file next to it. The file SHALL list each scene's footage credit (creator, provider, page link, licence name), the music title and its attribution text, and a closing review notice.

#### Scenario: Credits content
- **WHEN** a video with four scenes and an imported music track with required attribution is rendered
- **THEN** the credits file lists the four footage credits and the music attribution text exactly as imported

#### Scenario: Review notice
- **WHEN** a credits file is written
- **THEN** it ends with a notice that recognisable people, logos, trademarks and possible Content ID claims were not checked automatically and need a human review before publishing

#### Scenario: No music
- **WHEN** a video has no music
- **THEN** the credits file contains footage credits and the notice, and no music section

### Requirement: Credits are available over HTTP and in the studio
`GET /api/jobs/{job_id}/credits` SHALL return the credits as UTF-8 plain text under the same access rules as the job's video. The job page SHALL offer a "Copy credits" action.

#### Scenario: Credits exist
- **WHEN** a signed-in member requests credits of a succeeded job in their workspace
- **THEN** the response is 200 with `Content-Type: text/plain; charset=utf-8` and the file's text

#### Scenario: Not available
- **WHEN** the job is not succeeded, belongs to another workspace, or has no credits file
- **THEN** the response is 404

#### Scenario: Copy in studio
- **WHEN** a user presses "Copy credits" on a succeeded job
- **THEN** the credits text is copied to the clipboard and the button confirms it, or the button is hidden when the credits request returns 404
