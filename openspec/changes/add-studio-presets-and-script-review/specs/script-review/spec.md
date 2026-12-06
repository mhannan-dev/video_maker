# Spec Delta

## ADDED Requirements

### Requirement: Draft a script for review
`POST /api/scripts/draft` SHALL take `topic`, `duration` and an optional `language`, with the same limits as job creation, and return `{title, scenes}` where each scene has only `narration` and `visual_keyword`. It SHALL NOT create a job or write files. It SHALL require a session and the CSRF header. Invalid fields SHALL return 422. A missing DeepSeek key or a failed draft SHALL return 409 with a message that contains no provider details.

#### Scenario: Draft returned
- **WHEN** a signed-in creator posts a valid topic and DeepSeek returns a valid script
- **THEN** the response is 200 with the title and each scene's narration and visual keyword, and no other scene fields

#### Scenario: No DeepSeek key
- **WHEN** `DEEPSEEK_API_KEY` is not set
- **THEN** the response is 409 and the message names `DEEPSEEK_API_KEY`

#### Scenario: Provider failure
- **WHEN** the provider call fails with an error that contains a URL
- **THEN** the response is 409 with a friendly message and the URL is not in the response

#### Scenario: Invalid request
- **WHEN** the topic is empty, longer than the duration allows, or the duration or language is not allowed, or an unknown field is sent
- **THEN** the response is 422

#### Scenario: Fake mode
- **WHEN** the API runs with `VIDEO_UI_FAKE_PIPELINE=1`
- **THEN** the same request returns the same draft every time without calling any provider

### Requirement: Review and edit before creating
The new-video form SHALL offer "Review script first" for a topic. The drafted title, narration and keywords SHALL be editable, and scenes SHALL be removable while at least one remains. While a draft is shown, the length SHALL be set by the script. Creating the video SHALL send the trimmed reviewed script as `script` and no `topic`. Empty narration, keyword or title SHALL block creation with a message naming the scene.

#### Scenario: Edited script is used
- **WHEN** the creator drafts a script, edits scene 1's narration and creates the video
- **THEN** the job request has no topic and its `script` holds the edited, trimmed narration

#### Scenario: Empty keyword blocks creation
- **WHEN** a reviewed scene's visual keyword is blank and the creator clicks Create video
- **THEN** no job is created and the form says "Give scene N a visual keyword."

### Requirement: Draft follows the topic
Editing the topic or choosing "Discard draft" SHALL remove the draft and return to the normal topic flow. A failed draft SHALL show its message and SHALL NOT block creating the video from the topic.

#### Scenario: Topic edited
- **WHEN** a draft is shown and the creator edits the topic
- **THEN** the draft disappears and "Review script first" is offered again

#### Scenario: Draft failure
- **WHEN** drafting fails
- **THEN** the message is shown and Create video still submits the topic
