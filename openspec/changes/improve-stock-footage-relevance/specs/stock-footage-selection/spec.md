## ADDED Requirements

### Requirement: Stock candidates compete on relevance
For each search step, standard search SHALL collect eligible candidates from the local library (video steps) and every configured keyed provider, and SHALL choose the one whose text (description, tags, page or file name) contains the largest share of the query's words. Ties SHALL go to a clip whose shape fits the canvas, then to provider order (local, Pexels, Pixabay, Coverr, Unsplash), then to the provider's result order.

#### Scenario: A better-matching later provider wins
- **WHEN** Pixabay returns a clip tagged only "office" and Coverr returns a clip tagged "office worker laptop" for the query "office worker"
- **THEN** the Coverr clip is chosen

### Requirement: Public archives are searched last
Wikimedia Commons and Internet Archive SHALL be searched for a step only when no keyed provider and no local clip gave an eligible candidate for that step.

#### Scenario: Public archives are only a fallback
- **WHEN** a keyed provider returns an eligible candidate for the step
- **THEN** Wikimedia Commons and Internet Archive are not searched for that step

### Requirement: Only a full local match skips online search
A local library clip SHALL be used without searching online providers only when its text contains every word of the query. A local clip that matches only part of the query SHALL compete with the online candidates for that step. In intelligent search, online candidates SHALL be retrieved and ranked together with local candidates unless a local candidate fully matches one of the planned queries.

#### Scenario: Partial local match competes
- **WHEN** a local clip matches "corporate" but not "layoffs" for the query "corporate layoffs" and Pexels returns a clip described as "corporate layoffs office"
- **THEN** the Pexels clip is chosen

#### Scenario: Full local match is used directly
- **WHEN** a local clip's text contains every word of the query
- **THEN** that clip is used and no online provider is searched for that step

### Requirement: Broader retry uses the keyword's main noun
When the full keyword gives no usable video or photo, the broader retry step SHALL use the keyword's last word after dropping trailing filler words (such as footage, video, clip, shot, close up, slow motion, background, 4k), instead of its first word. A keyword of one meaningful word SHALL not be searched twice.

#### Scenario: Head noun retry
- **WHEN** nothing is found for "chemical ripened mango"
- **THEN** the retry searches "mango"

#### Scenario: Filler words are skipped
- **WHEN** nothing is found for "rain street slow motion"
- **THEN** the retry searches "street"
