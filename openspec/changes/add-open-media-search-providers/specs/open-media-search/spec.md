# Spec Delta

## Purpose

Adds keyless discovery of Wikimedia Commons and Internet Archive media for video scenes while ensuring each selected item has sufficient technical quality and an explicitly reusable license.

## ADDED Requirements

### Requirement: Search open media providers
The pipeline SHALL search Wikimedia Commons and Internet Archive for video or photo candidates using bounded keyword queries in standard and intelligent stock-search flows.

#### Scenario: Search video candidates
- **WHEN** an enabled stock search requests video for a scene keyword
- **THEN** Commons and Internet Archive may return eligible video candidates after existing configured stock providers are considered

#### Scenario: Search photo candidates
- **WHEN** photo fallback is enabled and video search has no eligible candidates
- **THEN** Commons and Internet Archive may return eligible still-image candidates for the existing photo rendering path

#### Scenario: Provider unavailable
- **WHEN** either public API times out, rejects a request, or returns malformed data
- **THEN** that provider is treated as having no candidates and the other search providers continue

### Requirement: Keep candidate media usable
The pipeline SHALL select only candidates with a valid source page, a downloadable supported media file, positive dimensions, and the configured minimum short-side resolution.

#### Scenario: Unsupported or undersized item
- **WHEN** search metadata describes an unsupported format, missing file URL, invalid dimensions, or below-minimum resolution
- **THEN** the item is excluded from ranking and download

#### Scenario: HD result preference
- **WHEN** multiple supported files are available for one item
- **THEN** the pipeline chooses the closest adequate rendition to the requested output resolution, or the largest available rendition when none is adequate

### Requirement: Require known commercial-use rights
The pipeline SHALL select an open-provider candidate only when its item-level metadata identifies a known license permitting commercial reuse and all required attribution details can be recorded.

#### Scenario: Reusable license
- **WHEN** an item declares a recognized commercial-use license
- **THEN** it may enter the candidate ranking with the license name, license URL, creator, and source page preserved

#### Scenario: Unclear or restrictive rights
- **WHEN** an item's license is missing, unrecognized, non-commercial, or otherwise fails the commercial-use policy
- **THEN** it is skipped as if the provider returned no result

#### Scenario: Internet Archive accepts public-domain items only
- **WHEN** an Internet Archive item declares CC BY, CC BY-SA or any licence other than CC0 or Public Domain
- **THEN** it is not selected, because Archive does not verify uploader declarations; Wikimedia Commons items with those licences remain eligible
- **AND** credits for a selected Archive item tell the creator to verify its public-domain status before publishing

### Requirement: Preserve provenance and provider ordering
Selected media SHALL retain its originating provider and item identity, and provider failures or omissions SHALL NOT change the current Pexels/Pixabay/Unsplash precedence or fail a job while another eligible candidate exists.

#### Scenario: Credits for open media
- **WHEN** an open-provider candidate is selected and a video finishes rendering
- **THEN** its creator, source page, license name, license URL, and attribution are included in the media source record and credits

#### Scenario: Fallback continues
- **WHEN** an open provider has no eligible candidate
- **THEN** remaining configured providers and existing fallback behavior continue
