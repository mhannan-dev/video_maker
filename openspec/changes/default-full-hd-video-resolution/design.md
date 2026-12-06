# Design: Default Generate Videos to Full HD

## Current behavior

`pipeline.config.Settings.output_resolution` and the CLI already default to 1080p. However, `app.options.OptionsResponse` reports `defaults.resolution` as 720p, and `app.schemas.CreateJob.resolution` also defaults to 720p. The web studio initializes its picker from `options.defaults.resolution`, so new web-created jobs currently request 720p.

## Changes

- Set the options response's default resolution to `1080p`.
- Set the create-job schema default to `1080p`, covering API clients that omit the field.
- Keep the preset catalog and rendering pipeline unchanged. The web form already reads the selected default from `/api/options`, and the runner already passes the chosen resolution through to the CLI.

## Compatibility

Explicit resolution values and already-created jobs are unchanged. Only new requests that omit resolution, and the web form's initial selection, change from 720p to 1080p.

## Verification

Inspect the API options default and request schema default to confirm both are `1080p`; inspect the web form initialization to confirm it still uses the API-provided default.
