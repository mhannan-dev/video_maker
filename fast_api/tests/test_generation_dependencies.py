"""Offline checks for explicit media choices and dependency-aware resume."""
from dataclasses import replace
from unittest.mock import Mock

import pytest

from pipeline import cli
from pipeline.config import Settings
from pipeline.fingerprints import narration_options, caption_options, speech_inputs, caption_inputs
from pipeline.render import render_fingerprint, workspace_fingerprint
from pipeline.workspace import Workspace, write_json, atomic_write


@pytest.mark.parametrize("music", [["--bgm","selected.mp3"],["--random-bgm"],["--no-bgm"]])
@pytest.mark.parametrize("captions", ["--subtitles","--no-subtitles"])
def test_explicit_media_options_override_environment(music, captions):
    args = cli.parser().parse_args(["topic", *music, captions])
    settings = Settings.load(None, cli.settings_overrides(args), {
        "BGM_DISABLED":"true","BGM_FILE":"installation.mp3","SUBTITLES_ENABLED":"false"})
    assert settings.subtitles_enabled == (captions == "--subtitles")
    assert settings.bgm_disabled == (music == ["--no-bgm"])
    if music == ["--random-bgm"]:
        assert settings.bgm_file == ""
    elif music[0] == "--bgm":
        assert settings.bgm_file.endswith("selected.mp3")


def prepared(tmp_path, settings):
    ws = Workspace.create(tmp_path/"assets/temp", "dependency")
    write_json(ws.script, {"title":"Dependency","scenes":[{"narration":"Hello","visual_keyword":"ocean"}]})
    write_json(ws.sources, [{"scene_index": 1}])
    write_json(ws.durations, [2])
    for path in (ws.clip(1), ws.audio(1), ws.voiceover):
        atomic_write(path, b"previous media")
    ws.subtitles.write_text("old captions")
    ws.set_timing_mode("measured")
    write_json(ws.path("speech_inputs.json"), speech_inputs(ws, narration_options(settings)))
    write_json(ws.path("caption_inputs.json"), caption_inputs(ws, caption_options(settings)))
    atomic_write(ws.output_path(tmp_path/"output"), b"previous video")
    if settings.subtitles_enabled:
        atomic_write(ws.output_srt(tmp_path/"output"), "previous captions")
    ws.set_render_fingerprint(render_fingerprint(settings))
    return ws


def stages_for(ws, tmp_path, settings):
    stages = {step: Mock() for step in cli.STEPS}
    def speech():
        assert not ws.subtitles.exists()
        ws.set_timing_mode("measured")
        write_json(ws.durations, [3])
        atomic_write(ws.voiceover, b"new narration")
    stages["voiceover"].side_effect = speech
    stages["subtitles"].side_effect = lambda: ws.subtitles.write_text("new captions")
    def render():
        atomic_write(ws.output_path(tmp_path/"output"), b"Generate Video")
        if settings.subtitles_enabled:
            # The real render writes the sidecar SRT next to the video.
            atomic_write(ws.output_srt(tmp_path/"output"), "new captions")
        # Like render_video: the stored fingerprint includes the timeline state.
        ws.set_render_fingerprint(workspace_fingerprint(settings, ws))
    stages["render"].side_effect = render
    return stages


@pytest.mark.parametrize("changes", [
    {"tts_voice":"en-GB-RyanNeural"},{"tts_rate":"+10%"},{"tts_pitch":"+2Hz"},
    {"scene_gap":0.5},{"tts_provider":"elevenlabs","elevenlabs_voice_id":"new-voice"},
    {"tts_provider":"elevenlabs","elevenlabs_model_id":"other-model"},
])
def test_narration_changes_rebuild_dependents_and_then_reuse(tmp_path, monkeypatch, changes):
    before = Settings()
    ws = prepared(tmp_path, before)
    after = replace(before, **changes)
    stages = stages_for(ws, tmp_path, after)
    monkeypatch.setattr(cli, "preflight", lambda *args: None)
    assert cli.run_pipeline(None, after, ws, tmp_path, resume=True, stages=stages) == 0
    for name in ("voiceover","subtitles","render"):
        stages[name].assert_called_once()
    stages["script"].assert_not_called()
    stages["broll"].assert_not_called()
    assert ws.subtitles.read_text() == "new captions"
    reuse = {step: Mock() for step in cli.STEPS}
    assert cli.run_pipeline(None, after, ws, tmp_path, resume=True, stages=reuse) == 0
    assert not any(stage.called for stage in reuse.values())


def test_mode_transition_replaces_stale_captions(tmp_path, monkeypatch):
    settings = Settings()
    ws = prepared(tmp_path, settings)
    ws.set_timing_mode("generated")
    ws.set_render_fingerprint(render_fingerprint(replace(settings, voiceover_enabled=False)))
    stages = stages_for(ws, tmp_path, settings)
    monkeypatch.setattr(cli, "preflight", lambda *args: None)
    assert cli.run_pipeline(None, settings, ws, tmp_path, resume=True, stages=stages) == 0
    stages["voiceover"].assert_called_once()
    stages["subtitles"].assert_called_once()


@pytest.mark.parametrize("change_audio", [True, False])
def test_caption_dependency_changes_retranscribe_without_tts(tmp_path, monkeypatch, change_audio):
    settings = Settings()
    ws = prepared(tmp_path, settings)
    if change_audio:
        atomic_write(ws.voiceover, b"changed audio")
    else:
        settings = replace(settings, sub_max_words=3)
    stages = stages_for(ws, tmp_path, settings)
    monkeypatch.setattr(cli, "preflight", lambda *args: None)
    assert cli.run_pipeline(None, settings, ws, tmp_path, resume=True, stages=stages) == 0
    stages["voiceover"].assert_not_called()
    stages["subtitles"].assert_called_once()
    stages["render"].assert_called_once()


def test_failed_speech_cannot_reuse_previous_completion(tmp_path, monkeypatch):
    settings = Settings()
    ws = prepared(tmp_path, settings)
    settings = replace(settings, tts_voice="en-GB-RyanNeural")
    stages = stages_for(ws, tmp_path, settings)
    stages["voiceover"].side_effect = RuntimeError("interrupted speech")
    monkeypatch.setattr(cli, "preflight", lambda *args: None)
    assert cli.run_pipeline(None, settings, ws, tmp_path, resume=True, stages=stages) == 1
    assert not ws.done("voiceover", tmp_path/"output", render_fingerprint(settings))
    assert not ws.done("render", tmp_path/"output", render_fingerprint(settings))


def test_pruned_matching_output_reuses_but_changed_voice_rebuilds(tmp_path, monkeypatch):
    import shutil
    settings = Settings()
    ws = prepared(tmp_path, settings)
    for folder in ("clips","audio","render"):
        shutil.rmtree(ws.path(folder))
    write_json(ws.path("pruned.json"), {"bytes_freed":123})
    monkeypatch.setattr(cli, "preflight", lambda *args: None)
    unchanged = {step: Mock() for step in cli.STEPS}
    assert cli.run_pipeline(None, settings, ws, tmp_path, resume=True, stages=unchanged) == 0
    assert not any(stage.called for stage in unchanged.values())
    changed = replace(settings, tts_voice="en-GB-RyanNeural")
    stages = stages_for(ws, tmp_path, changed)
    assert cli.run_pipeline(None, changed, ws, tmp_path, resume=True, stages=stages) == 0
    stages["script"].assert_not_called()
    assert all(stages[name].called for name in ("broll","voiceover","subtitles","render"))
    assert not ws.path("pruned.json").exists()
    assert ws.path("audio").is_dir()


def test_frame_fit_changes_rerender_only(tmp_path, monkeypatch):
    settings = Settings(frame_fit="crop")
    ws = prepared(tmp_path, settings)
    crop = render_fingerprint(settings)
    assert "frame_fit" not in crop and "fill_version" not in crop
    after = replace(settings, frame_fit="blur")
    stages = stages_for(ws, tmp_path, after)
    monkeypatch.setattr(cli, "preflight", lambda *args: None)
    assert cli.run_pipeline(None, after, ws, tmp_path, resume=True, stages=stages) == 0
    stages["render"].assert_called_once()
    for name in ("script", "broll", "voiceover", "subtitles"):
        stages[name].assert_not_called()
