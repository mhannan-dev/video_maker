# Spec Delta

## Purpose
Help signed-in creators develop short-video ideas and scripts in a private,
streaming studio panel and move chosen text into the generation form.

## ADDED Requirements

### Requirement: Authenticated configuration and bounded chat
The assistant SHALL expose signed-in configuration and CSRF-protected workspace
chat. Only user/assistant roles SHALL be accepted, with 1–20 messages, at most
4,000 characters each and 24,000 total. The final message SHALL be a nonempty user
message. Invalid input SHALL return 422. An unset key SHALL return 503.

#### Scenario: Missing configuration
- **WHEN** a signed-in creator requests chat without a configured key
- **THEN** the response is 503 with detail Assistant is not configured

#### Scenario: Client system prompt
- **WHEN** a client includes a system role or exceeds a message limit
- **THEN** the server returns 422 before calling the provider

### Requirement: Controlled streaming and request limits
Chat SHALL stream text/event-stream delta {text}, done {} and error {message}
events. Provider failure before streaming SHALL return a generic 502; later
failure SHALL emit a generic error event. Each user SHALL be limited to 30 requests
per ten minutes, with 429 and Retry-After. Disconnect SHALL close the provider stream.

#### Scenario: Streaming reply
- **WHEN** a valid request succeeds
- **THEN** deltas arrive incrementally followed by done

#### Scenario: Throttled creator
- **WHEN** the same user exceeds 30 requests within ten minutes
- **THEN** the next request returns 429 with a retry interval

### Requirement: Studio-specific assistance and privacy
The server SHALL own prompts for 5–20 second videos, supported canvases, hooks,
captions and fenced script blocks. Bangla SHALL share the pipeline's standard
Bangladeshi Bangla rules. Server persistence SHALL exclude chat content; assistant
logs SHALL contain only user hash, counts, duration and outcome, without upstream details.

#### Scenario: Bangla script
- **WHEN** a creator requests a ready-to-use Bangla script
- **THEN** the prompt applies shared Bangla rules and requests a script fence

### Requirement: Accessible persistent assistant panel
A right-side panel SHALL open from the header or Ctrl+/, close with Esc/button,
remember visibility locally and retain scoped conversation in session storage.
It SHALL stream safely as text/pre blocks, support Stop/New chat/retry, and expose
status/alert states. Below 768 px it SHALL be a full-screen focus-trapped sheet;
desktop focus SHALL remain untrapped. Light/dark text SHALL meet WCAG AA.

#### Scenario: Mobile keyboard use
- **WHEN** the panel opens at 375 px
- **THEN** it fills the viewport, traps focus and closes with Esc

### Requirement: Transfer assistant content to video inputs
Replies SHALL offer Copy and Use as topic; script fences SHALL offer Use as my
script. Handoff SHALL navigate to /generate/video when needed, use shared client
state without query-string text, fill the appropriate form and report truncation.
Chat context SHALL include the page and current topic, duration and format.

#### Scenario: Use script
- **WHEN** a creator selects Use as my script
- **THEN** Your own media opens with the script filled, capped at 8,000 characters

#### Scenario: Long topic
- **WHEN** a reply exceeds the selected duration's topic limit
- **THEN** the form receives the bounded topic and displays a truncation notice
