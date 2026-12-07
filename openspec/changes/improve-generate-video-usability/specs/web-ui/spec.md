# Spec Delta

## ADDED Requirements

### Requirement: Three-step Generate Video form

The Generate Video form SHALL group its controls into three visible steps on one page: **Idea** (topic or own script, preset, language), **Look and sound** (canvas, length, effects, voice, music, subtitles) and **Extras** (Your own media, Advanced settings). It SHALL show a small progress indicator naming the steps, and SHALL keep earlier answers visible and editable rather than hiding them behind a wizard.

#### Scenario: All steps stay on one page
- **WHEN** the creator edits something in Extras after filling Idea
- **THEN** the Idea answers and the progress indicator are still visible on the same page

#### Scenario: Progress reflects the required idea
- **WHEN** the form loads with no topic and no own script
- **THEN** the progress indicator shows that an idea is still needed
- **WHEN** the creator enters a topic or writes an own script
- **THEN** the progress indicator shows that the required steps are ready

### Requirement: Explain why Create is disabled

When the Create button is disabled, the form SHALL show a short list of the reasons, using only the conditions that already disable the button: an upload still running, intelligent stock search not set up, a voice provider missing a configuration, or an unsupported ElevenLabs model. Each reason SHALL scroll to the field that fixes it, or link to Setup where the fix is a server setting.

#### Scenario: Upload still running
- **WHEN** an own-media upload is in progress and Create is disabled
- **THEN** the list shows that the upload is still running and activates Your own media

#### Scenario: Voice provider not configured
- **WHEN** the selected voice provider is not configured and no fallback is ready
- **THEN** the list shows that the voice provider needs configuration and links to Setup

#### Scenario: No reasons means enabled
- **WHEN** none of the disabling conditions apply
- **THEN** the reason list is absent and Create is enabled

### Requirement: Summary before submit

The form SHALL show a one-line recap above the Create button with the chosen duration, canvas ratio, language, voice, music and subtitle state. Each part SHALL jump to the field that controls it.

#### Scenario: Recap reflects the choices
- **WHEN** the creator picks 20 seconds, vertical, Bangla, a voice, random music and leaves subtitles off
- **THEN** the recap reads like "20 s · 9:16 · Bangla · Voice: … · Music: Random · Subtitles off"

#### Scenario: Recap jumps to its field
- **WHEN** the creator activates the duration part of the recap
- **THEN** focus moves to the duration control

### Requirement: Sensible defaults and less noise

Subtitle detail controls SHALL stay hidden until Subtitles is switched on. Advanced settings SHALL start collapsed and SHALL show, in its summary line, which of its values differ from the studio defaults.

#### Scenario: Subtitle details hidden
- **WHEN** Subtitles is off
- **THEN** style, position, size, colours, words per caption and burn-in are not shown
- **WHEN** Subtitles is switched on
- **THEN** those controls become available

#### Scenario: Advanced summary names the changes
- **WHEN** the creator changes resolution and frame rate away from the defaults
- **THEN** the collapsed Advanced settings summary names those changed values

### Requirement: Helpful field hints and errors

Each field SHALL carry one short, plain-language hint about what it does and when to change it. Your own media SHALL explain that anything left empty is generated automatically. Field errors SHALL appear next to the field, and submitting an invalid form SHALL move focus to the first error. The topic SHALL keep the server's limit of 40 characters per second of duration (at most 5000) with a live counter.

#### Scenario: Focus moves to the first error
- **WHEN** the creator submits with an empty topic
- **THEN** the topic error is shown and focus moves to the topic field

#### Scenario: Live topic counter
- **WHEN** the creator types a topic
- **THEN** the counter shows the entered length against the current duration's limit

### Requirement: Keep an unsent draft

The form SHALL save an unsent draft of the topic and chosen options in `localStorage` and restore it after a reload. Every storage call SHALL be wrapped so a blocked or full storage never breaks the form. The draft SHALL never include uploads or secrets. A "Start over" control SHALL clear the form and the saved draft, and a successful creation SHALL clear the saved draft.

#### Scenario: Reload restores the draft
- **WHEN** the creator enters a topic and choices, reloads the page, and the form loads again
- **THEN** the topic and choices are restored

#### Scenario: Start over clears everything
- **WHEN** the creator activates Start over
- **THEN** the form returns to the studio defaults and the saved draft is removed

#### Scenario: Storage failure is harmless
- **WHEN** `localStorage` throws on read or write
- **THEN** the form still works and shows no error about storage

### Requirement: Accessible and mobile Generate Video form

Every control SHALL have a visible label, a keyboard path, visible focus, and colours from the theme tokens that meet WCAG AA in both light and dark themes. Hints and errors SHALL be connected with `aria-describedby`, and error or status regions SHALL use `role="alert"` or `role="status"`. At 375 px width the page SHALL not scroll horizontally, the aside SHALL move below the form, and the submit bar SHALL stick to the bottom.

#### Scenario: Keyboard-only completion
- **WHEN** the creator navigates the whole form with the keyboard
- **THEN** every control is reachable and shows a visible focus indicator

#### Scenario: Narrow viewport
- **WHEN** the page is 375 px wide
- **THEN** the document has no horizontal overflow, the aside follows the form, and the submit bar stays at the bottom while the form scrolls
