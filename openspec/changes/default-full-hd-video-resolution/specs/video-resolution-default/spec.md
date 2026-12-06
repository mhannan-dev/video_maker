## ADDED Requirements

### Requirement: Full HD is the default resolution for Generate Videos
The system SHALL use 1080p when a Generate Video request does not specify a resolution. The options endpoint SHALL identify 1080p as the default shown by the web form. Explicit 720p and 1440p selections SHALL remain supported.

#### Scenario: Create a video without a resolution
- **WHEN** a client creates a video without the `resolution` field
- **THEN** the request SHALL use 1080p

#### Scenario: Load the Generate Video form
- **WHEN** the web form loads its options
- **THEN** its initial resolution SHALL be Full HD (1080p)

#### Scenario: Choose another resolution
- **WHEN** a client explicitly selects 720p or 1440p
- **THEN** the selected resolution SHALL be preserved
