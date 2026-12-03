# Spec Delta

## Purpose

Select stock footage using scene context and explainable cross-provider ranking while preserving job ownership and resumability.

## ADDED Requirements

### Requirement: Creator-selected search mode
Creators SHALL select standard or intelligent stock search per job. Omitted modes SHALL use the installation default; legacy jobs SHALL retain standard mode. Workers SHALL preserve the saved mode on resume.

#### Scenario: Intelligent job
- **WHEN** a creator selects intelligent search
- **THEN** the mode is saved and used by the worker, and the job details identify it

### Requirement: Bounded contextual retrieval
Intelligent search SHALL derive queries from scene narration and visual keywords using DeepSeek, search configured stock providers together, and retrieve candidates using real local multilingual text embeddings. Retrieval data SHALL be scoped to the job workspace.

#### Scenario: Provider comparison
- **WHEN** Pexels and Pixabay return candidates for a scene
- **THEN** both providers participate in the ranked pool rather than selecting the first provider's first result

#### Scenario: Planner unavailable
- **WHEN** DeepSeek query planning fails or returns invalid content
- **THEN** search logs a safe warning and uses the scene's original keyword and narration for retrieval

### Requirement: Explainable weighted ranking
All five ranking components SHALL be finite scores from zero to one. Total score SHALL equal semantic relevance times .45, metadata quality times .20, keyword relevance times .15, aspect fit times .10, and metadata continuity times .10. Equal scores SHALL resolve deterministically.

#### Scenario: Selection explanation
- **WHEN** an intelligent-search clip is selected
- **THEN** its sources record and studio display expose total score, components and selection reason

### Requirement: Honest media quality filtering
Intelligent search SHALL reject already-used clips, invalid dimensions and clips below the configured minimum short-side resolution. Failed downloads or invalid downloaded video SHALL advance to the next ranked candidate. Metadata quality/continuity SHALL not be described as frame-level visual analysis.

#### Scenario: Top-ranked download fails
- **WHEN** the highest-ranked result cannot be downloaded or decoded as video
- **THEN** the next eligible result is tried without repeating query planning or provider searches

### Requirement: Reusable and isolated retrieval state
Search plans and vectors SHALL be reusable for matching inputs and models within a workspace. Changed search settings or scene inputs SHALL invalidate stale B-roll/render completion. Signed download URLs and credentials SHALL not appear in persisted ranking/index records.

#### Scenario: Changed mode on resume
- **WHEN** a resumed workspace changes from standard to intelligent search
- **THEN** its footage is selected again and dependent video rebuilt

### Requirement: Explicit setup failures
Missing local embedding dependencies or prepared model files SHALL cause an actionable intelligent-mode setup error. Standard mode SHALL continue without loading or downloading an embedding model.

#### Scenario: Missing embedding model
- **WHEN** intelligent mode is selected before local setup
- **THEN** the studio reports missing readiness and execution fails clearly without substituting fake semantic scores
