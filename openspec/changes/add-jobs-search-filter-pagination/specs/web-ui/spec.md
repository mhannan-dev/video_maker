## ADDED Requirements

### Requirement: Project history search
The Jobs page SHALL offer a case-insensitive search that lists a project only when every word typed appears in its title, topic, language name, format ratio, status label or CLI-run label. When nothing matches, the page SHALL say so and offer to clear the search and filters.

#### Scenario: Search by topic words
- **WHEN** the user types `deep sea` and a project's topic is "Deep sea life"
- **THEN** that project is listed and projects without both words are hidden

#### Scenario: Nothing matches
- **WHEN** no project matches the search and filter
- **THEN** the page says "No projects match" and offers "Clear search and filters", which restores the full list

### Requirement: Project history quick filters
The Jobs page SHALL offer quick filters All, In progress (queued or running), Completed, Failed and Stopped (cancelled or interrupted). Each SHALL show how many projects match the current search.

#### Scenario: Stopped groups cancelled and interrupted jobs
- **WHEN** the user picks the Stopped quick filter
- **THEN** cancelled and interrupted projects are listed and the chip shows their count

### Requirement: Project history pages
The Jobs page SHALL show 10 projects per page with Previous and Next controls, the page number and the range shown. Changing the search or the filter SHALL return to the first page. The compact recent-projects list SHALL keep showing the 5 newest projects with no search, filters or pages.

#### Scenario: Paging through many projects
- **WHEN** 23 projects match and the user goes to the last page
- **THEN** the page shows projects 21–23, "Page 3 of 3", and Next is disabled

#### Scenario: Compact list stays simple
- **WHEN** the Generate Video page shows recent projects
- **THEN** it lists the 5 newest with no search box, filters or page controls
