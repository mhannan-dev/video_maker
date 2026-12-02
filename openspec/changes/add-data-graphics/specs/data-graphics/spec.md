# Spec Delta

## Purpose

Lets a video show its key figures on screen: animated number counters and bar or line charts generated from the script. Every figure carries a visible source, and a person can review the figures before the video is published.

## ADDED Requirements

### Requirement: Graphic specification in the script
When data graphics are enabled, a scene MAY carry one `graphic` object with `type` (`counter`, `bar` or `line`), `title`, `unit`, values, and `source` with non-empty `name` and a four-digit `year`. A `counter` SHALL have one finite `value`; a `bar` chart 2–8 items and a `line` chart 2–24 points, each with a non-empty `label` and a finite `value`.

#### Scenario: Valid counter
- **WHEN** a scene has `{"type":"counter","title":"Exports in 2024","unit":"USD","value":55000000000,"source":{"name":"Export Promotion Bureau","year":2024}}`
- **THEN** the script passes validation

#### Scenario: Missing source
- **WHEN** a graphic has no `source` or an empty source name
- **THEN** validation fails with an error naming that scene's `graphic.source`, and the generator retries with the error

#### Scenario: Non-finite value
- **WHEN** a chart value is `NaN`, infinite or not a number
- **THEN** validation fails with an error naming the item

### Requirement: Graphic count limit
A video SHALL have at most one graphic per three scenes, rounded up, and never more than four.

#### Scenario: Too many graphics
- **WHEN** a six-scene script has three graphics
- **THEN** validation fails, because at most two are allowed

### Requirement: Graphics are opt-in
Data graphics SHALL be off unless the run enables them through `--graphics`, `DATA_GRAPHICS=on`, or the web job option. With graphics off, the script prompt SHALL NOT mention graphics, any `graphic` field in the script SHALL be ignored, and the rendered video SHALL be the same as before this change.

#### Scenario: Default run
- **WHEN** a run starts without enabling graphics
- **THEN** no graphic is requested, rendered or overlaid

#### Scenario: Enabled run
- **WHEN** a run starts with `--graphics`
- **THEN** the script prompt asks for graphics within the allowed count, each with a source

### Requirement: User-supplied figures take priority
When graphics are enabled, the script prompt SHALL tell the model to use any figures stated in the topic in preference to its own, and to cite the source the topic names when one is given.

#### Scenario: Figure in the topic
- **WHEN** the topic is "Bangladesh RMG exports reached $38.5B in FY2024 (source: EPB)"
- **THEN** the prompt sent to the model includes the instruction to prefer figures from the topic

### Requirement: Render a graphic clip per graphic scene
For every scene with a graphic, the graphics step SHALL render an H.264 clip at the run's format, resolution and 30 fps, whose duration equals that scene's narration duration. The lower 20% of the frame SHALL stay free of chart elements so captions remain readable.

#### Scenario: Counter clip
- **WHEN** a 6.2-second scene has a counter graphic at 1080p landscape
- **THEN** `graphics/scene_NN.mp4` is 1920×1080, 30 fps, about 6.2 s long, and its last frame shows the final formatted value

#### Scenario: Vertical bar chart
- **WHEN** a vertical-format run has a five-item bar graphic
- **THEN** the clip is 9:16 at the run resolution, all five labels are visible, and no bar or label enters the lower 20% of the frame

### Requirement: Graphic animation
Over the first 60% of a graphic clip, with an ease-out curve, a counter SHALL count from zero to its value, bars SHALL grow from the baseline in sequence, and a line SHALL draw from left to right. The clip SHALL then hold the final state until it ends.

#### Scenario: Hold after animation
- **WHEN** a bar graphic clip is 5 s long
- **THEN** every bar reaches its final height by 3 s and the frames from 3 s to 5 s are identical

### Requirement: Text shaping for all languages
All text in a graphic (title, labels, values and counter digits) SHALL be rendered with the same text engine as the captions, using the brand font, so complex scripts such as Bangla are shaped correctly.

#### Scenario: Bangla title
- **WHEN** a Bangla run has a graphic titled "রপ্তানি আয়" and a Bengali-capable font is installed in `assets/fonts/`
- **THEN** the title is rendered with conjuncts and vowel signs correctly joined

#### Scenario: No Bengali font
- **WHEN** a Bangla run enables graphics and no font in `assets/fonts/` covers Bengali
- **THEN** preflight fails before any external service is called, with a message naming `assets/fonts/` and an example font

### Requirement: Language-aware number formatting
Displayed numbers SHALL be formatted by run language. English SHALL use Western digits and short-scale suffixes (`K`, `M`, `B`, `T`) with at most three significant digits. Bangla SHALL use Bengali digits and the words হাজার, লাখ and কোটি. Values below 1,000 SHALL be shown in full. The unit SHALL appear as given (for example `USD`, `%`, `টাকা`).

#### Scenario: English billions
- **WHEN** an English counter has value 55000000000 and unit `USD`
- **THEN** its final text is `55B USD`

#### Scenario: Bangla crore
- **WHEN** a Bangla counter has value 250000000 and unit `টাকা`
- **THEN** its final text is `২৫ কোটি টাকা`

#### Scenario: Percentage
- **WHEN** an English bar has value 6.25 and unit `%`
- **THEN** its label is `6.25%`

### Requirement: Re-render only changed graphics
Each graphic clip SHALL be saved with a fingerprint of its graphic spec, scene duration, resolution, format, language and brand kit. On resume, the graphics step SHALL be done for a scene only when its clip exists and its fingerprint matches. Otherwise only that scene's clip SHALL be rendered again.

#### Scenario: Edited figure
- **WHEN** a user changes one graphic's value in `script.json` and resumes a finished run
- **THEN** only that graphic and the final video are rendered again, and no external service is called

#### Scenario: Unchanged resume
- **WHEN** a run with graphics is resumed with nothing changed
- **THEN** the graphics step is skipped

### Requirement: Source tag on every graphic
The final video SHALL show `Source: <name>, <year>` for the whole duration of every graphic scene. In Bangla runs, the label SHALL be `সূত্র: <name>, <year>` with the year in Bengali digits.

#### Scenario: Source shown
- **WHEN** a scene's graphic source is `{"name":"World Bank","year":2024}`
- **THEN** that scene shows `Source: World Bank, 2024` and no other scene shows it

### Requirement: Figures available for review
The pipeline SHALL keep every graphic spec and its source in `script.json`, so the run's figures can be listed and reviewed without decoding the video.

#### Scenario: Review list
- **WHEN** a finished run had three graphics
- **THEN** all three titles, values, units and sources can be read from `script.json`
