# Verification — 2026-12-04

Retained real footage, speech and captions for `How Volcanoes Form` were copied from
`assets/temp/20261201-191550_how-volcanoes-form` to isolated review workspaces.
The production `render_video` renderer produced the same 720p video at each rate,
with captions enabled and music disabled. No provider requests or credential reads
were needed. Originals were left unchanged.

| FPS | Render time (seconds) | Video duration (seconds) | Narration duration (seconds) |
| --- | --- | --- | --- |
| 24 | 29.95 | 19.750000 | 19.782 |
| 30 | 26.87 | 19.800000 | 19.782 |
| 60 | 47.25 | 19.783333 | 19.782 |

Both ffprobe `r_frame_rate` and `avg_frame_rate` match each requested rate.
All durations differ from narration by less than one output frame. A sampled frame
was inspected: footage and readable burned captions are present. These checks do
not establish perceptual smoothness or speech/caption synchronization.
Full FFmpeg decoding passed for all three outputs. Every adjacent frame timestamp
has the expected constant interval (within two microseconds), including scene joins:
474 frames at 24 fps, 594 at 30 fps, and 1,187 at 60 fps.

Local review artifacts (ignored, not committed):

- `.tools/stock-fps-review/output/fps-24_how-volcanoes-form.mp4`
- `.tools/stock-fps-review/output/fps-30_how-volcanoes-form.mp4`
- `.tools/stock-fps-review/output/fps-60_how-volcanoes-form.mp4`
- `.tools/stock-fps-review/results.json`
- Reproduction helper: `.tools/review_stock_fps.py`

Task 5.2 remains unchecked until a person watches all three videos, checks scene
joins and caption synchronization, and records the outcome.
The user requested the agent audit now and deferred their own review until later.

The full isolated Playwright suite passed (seven tests), including selecting
25 fps, checking the saved job option and job detail, playback and range download.
The visual-baseline screenshots were regenerated, including the form's FPS and
stock search controls; they are ignored local artifacts in `web/test-results/`.
