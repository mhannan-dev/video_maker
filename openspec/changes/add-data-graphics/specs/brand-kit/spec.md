# Spec Delta

## Purpose

Keeps every video's graphics and overlays in one consistent brand: colours, a font and an optional logo.

## ADDED Requirements

### Requirement: Brand settings
The system SHALL read optional `BRAND_PRIMARY`, `BRAND_ACCENT`, `BRAND_TEXT` (`#RRGGBB`), `BRAND_FONT` (font family), `BRAND_LOGO` (a file name in `assets/brand/`) and `BRAND_LOGO_POSITION` (`top-left`, `top-right`, `bottom-left` or `bottom-right`; default `top-right`). Unset colours and font SHALL use neutral defaults. An invalid value SHALL fail configuration with an error naming the setting.

#### Scenario: Defaults
- **WHEN** no brand setting is configured
- **THEN** graphics render with the default palette and font, and no logo is shown

#### Scenario: Invalid colour
- **WHEN** `BRAND_PRIMARY=blue`
- **THEN** configuration fails with an error naming `BRAND_PRIMARY` and the expected `#RRGGBB` form

#### Scenario: Logo path escape
- **WHEN** `BRAND_LOGO=../secret.png`
- **THEN** configuration fails, and no file outside `assets/brand/` is read

### Requirement: Brand applied to graphics and overlays
Graphic backgrounds, chart marks, kicker strips and source tags SHALL use the brand colours, and their text SHALL use `BRAND_FONT` when it is installed in `assets/fonts/`. If `BRAND_FONT` is set but not installed, preflight SHALL fail with a message naming the font and `assets/fonts/`.

#### Scenario: Brand colour on a chart
- **WHEN** `BRAND_PRIMARY=#C8102E` and a run renders a bar chart
- **THEN** the bars are drawn in `#C8102E`

#### Scenario: Missing brand font
- **WHEN** `BRAND_FONT=Inter` and no Inter font file exists in `assets/fonts/`
- **THEN** preflight fails before any external service is called

### Requirement: Logo watermark
When `BRAND_LOGO` names an existing PNG, JPEG or WebP file in `assets/brand/`, the final video SHALL show it in the configured corner for its whole duration, scaled to at most 12% of the frame width, with a margin. It SHALL NOT overlap the caption area. A configured logo that does not exist SHALL fail preflight.

#### Scenario: Logo shown
- **WHEN** `BRAND_LOGO=tbs.png` exists and the position is `top-right`
- **THEN** every frame of the final video shows the logo in the top-right corner, no wider than 12% of the frame width

#### Scenario: Missing logo file
- **WHEN** `BRAND_LOGO=missing.png` does not exist in `assets/brand/`
- **THEN** preflight fails with a message naming the file
