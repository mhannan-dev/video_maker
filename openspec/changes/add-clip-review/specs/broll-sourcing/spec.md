# Spec Delta

## ADDED Requirements

### Requirement: Record alternative candidates
While sourcing B-roll, the system SHALL save, for each scene, up to 6 ranked candidate videos from the searches it already performs (including the chosen one) to `candidates.json` in the run workspace. Each candidate SHALL have provider, ID, page URL, author, keyword, download width and height, duration, a thumbnail URL and a small preview video URL when the provider supplies them. It SHALL NOT make extra provider calls only to fill candidates.

#### Scenario: Candidates saved
- **WHEN** B-roll sourcing finishes for a 3-scene script and Pexels returned 10 results per keyword
- **THEN** `candidates.json` has 3 entries with up to 6 candidates each, the first being the clip that was used

#### Scenario: Provider without previews
- **WHEN** a provider result has no thumbnail or preview URL
- **THEN** that candidate is still saved with those fields empty
