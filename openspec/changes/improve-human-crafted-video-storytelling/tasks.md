# Tasks

## 1. Script direction

- [x] 1.1 Refine `fast_api/pipeline/script_gen.py` to prompt for an engaging opening, coherent progression, satisfying close, conversational narration, scene-specific visual keywords, and varied beat lengths within existing duration constraints; add prompt-focused tests and verify with `pytest tests/test_script_gen.py` from `fast_api/`.
- [x] 1.2 Verify the scene-specific keyword and distinct-clip behavior against existing B-roll tests, adding a focused case only if a requirement is uncovered; verify with `pytest tests/test_broll.py` from `fast_api/`.

## 2. Editorial review

- [ ] 2.1 Generate representative short and longer videos and review that each has a clear narrative arc, purposeful scene timing, relevant varied footage, and no claim of human authorship; record the review outcome and verify the outputs play through to completion.

## 3. Change validation

- [x] 3.1 Validate the completed change artifacts and scenarios; verify with `openspec validate improve-human-crafted-video-storytelling --strict`.
