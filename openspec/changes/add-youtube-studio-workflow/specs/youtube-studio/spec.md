## ADDED Requirements

### Requirement: Start and complete YouTube OAuth
The system SHALL provide `GET /auth/youtube/login` and `GET /auth/youtube/callback` routes reached through the Next.js `/api` proxy. Login SHALL require an authenticated workspace session, offline access, and the `youtube.readonly`, `youtube.upload`, `youtube.force-ssl`, and `yt-analytics.readonly` scopes. Callback SHALL accept only an unexpired, one-use state transaction bound to the initiating session.

#### Scenario: Start a channel connection
- **WHEN** an authenticated creator starts YouTube connection
- **THEN** the browser is redirected through the API proxy to Google's consent flow with the requested scopes and a one-use state value

#### Scenario: Complete or reject OAuth callback
- **WHEN** Google returns an authorization code and valid state for the initiating session
- **THEN** the workspace's channel credentials are stored encrypted and the browser returns to the YouTube dashboard

#### Scenario: Reject a missing or replayed state
- **WHEN** callback state is absent, expired, mismatched, or already consumed
- **THEN** no credential is stored and the callback returns a safe error redirect

### Requirement: Secure and refresh channel credentials
The system SHALL encrypt YouTube credentials and refresh tokens at rest and associate one connected channel with the initiating workspace. It SHALL refresh access tokens when needed. Tokens and client secrets SHALL never be returned to the browser or logged.

#### Scenario: Refresh an expired access token
- **WHEN** an authorized YouTube API operation needs a refreshed access token
- **THEN** the backend refreshes it and persists the updated encrypted credential

### Requirement: Manage workspace production projects
`POST /api/projects` SHALL accept a validated production sheet with `title_options`, `hook`, `script_outline`, `visual_editing_notes`, `thumbnail_idea`, `description`, `hashtags`, and `cta`, and persist it for the authenticated workspace. `GET /api/projects` SHALL list only that workspace's projects. `PATCH /api/projects/{project_id}` SHALL persist checklist completion and the selected title. Invalid JSON fields SHALL return 422; unsafe operations SHALL require the session CSRF token.

#### Scenario: Import a production sheet
- **WHEN** an authenticated creator submits a valid production sheet
- **THEN** the API returns a saved project that the dashboard can display as a checklist and teleprompter

#### Scenario: Reject malformed project data
- **WHEN** a creator submits missing or invalid required production-sheet fields
- **THEN** the API returns 422 field errors and does not create a project

#### Scenario: Enforce workspace ownership
- **WHEN** a creator lists or updates production projects
- **THEN** only projects owned by the current workspace are returned or modified

### Requirement: Upload a rendered video to YouTube
`POST /api/youtube/upload` SHALL accept a rendered video and title, description, tags, and privacy status. It SHALL use YouTube Data API v3 `videos.insert` with resumable media upload and return the YouTube video id, URL, and status. Uploads SHALL require an authenticated workspace, a connected channel, and valid CSRF protection. Temporary upload files SHALL be removed after completion or failure.

#### Scenario: Upload a video for review
- **WHEN** a creator uploads a rendered video without specifying visibility
- **THEN** YouTube receives the video with private visibility and the UI shows its YouTube Studio link

### Requirement: Default uploads to private visibility
Accepted visibility values SHALL be `private`, `unlisted`, and `public`. The upload form and API SHALL default to `private`.

#### Scenario: Choose unlisted or public visibility
- **WHEN** a creator selects `unlisted` or `public`
- **THEN** the upload request uses the selected visibility

#### Scenario: Reject invalid upload metadata or missing connection
- **WHEN** metadata is invalid or the workspace has no connected YouTube channel
- **THEN** the API returns a validation or connection error without exposing stored credentials

### Requirement: Show channel analytics and recent videos
`GET /api/youtube/stats` SHALL return channel `views`, `estimatedMinutesWatched`, `watchTimeHours`, subscriber gains and losses, and net subscriber change over the previous 28 complete days. `GET /api/youtube/videos/recent` SHALL return the latest 10 uploaded videos with title, thumbnail, published time, URL, and view count. Both routes SHALL be workspace-scoped and require a connected channel.

#### Scenario: Load channel dashboard data
- **WHEN** a connected creator opens the dashboard
- **THEN** it displays 28-day metrics and the five most recent videos from the recent-video response

#### Scenario: Handle no connection or unavailable analytics
- **WHEN** no channel is connected or YouTube returns an unavailable report
- **THEN** the dashboard shows a recoverable connection or data-state message without failing the Studio
