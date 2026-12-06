"""CLI: --script-file, --voice-recording and --scene-clip (creator media without the web studio)."""
import json
from unittest.mock import Mock

import pytest

from pipeline import cli, custom_media
from pipeline.workspace import read_json

SCRIPT = {"title": "My review", "scenes": [{"narration": "First I open the box.", "visual_keyword": "box"},
                                           {"narration": "Then I try it out.", "visual_keyword": "gadget"}]}


@pytest.fixture
def files(tmp_path, monkeypatch):
    def probe(path):
        audio_only = str(path).endswith((".wav", ".mp3", ".m4a"))
        streams = [{"codec_type": "audio"}] if audio_only else [{"codec_type": "video", "width": 1280,
                                                                  "height": 720}, {"codec_type": "audio"}]
        return {"streams": streams, "format": {"duration": "12.5"}}
    monkeypatch.setattr(custom_media, "probe", probe)
    folder = tmp_path / "mine"
    folder.mkdir()
    (folder / "script.json").write_text(json.dumps(SCRIPT), encoding="utf-8")
    (folder / "voice.wav").write_bytes(b"voice")
    (folder / "unbox.mp4").write_bytes(b"clip")
    return folder


@pytest.fixture
def captured(monkeypatch):
    calls = {}

    def run_pipeline(topic, settings, workspace, root, resume=False, cleanup=False, stages=None):
        calls.update(topic=topic, settings=settings, workspace=workspace, resume=resume)
        return 0
    monkeypatch.setattr(cli, "run_pipeline", run_pipeline)
    return calls


def test_parser_accepts_creator_media_flags():
    args = cli.parser().parse_args(["--script-file", "s.json", "--voice-recording", "v.wav",
                                    "--scene-clip", "1=a.mp4", "--scene-clip", "2=b.mov:sound"])
    assert args.script_file.name == "s.json" and args.voice_recording.name == "v.wav"
    assert [custom_media.parse_scene_clip(value) for value in args.scene_clip] == [
        (1, custom_media.Path("a.mp4"), False), (2, custom_media.Path("b.mov"), True)]


@pytest.mark.parametrize("value", ["a.mp4", "x=a.mp4", "1=", "1=:sound"])
def test_bad_scene_clip_values_are_rejected(value):
    with pytest.raises(ValueError, match="N=PATH"):
        custom_media.parse_scene_clip(value)


@pytest.mark.parametrize("argv,message", [
    (["--voice-recording", "v.wav"], "need --script-file"),
    (["--scene-clip", "1=a.mp4", "topic"], "need --script-file"),
    (["--script-file", "s.json", "--resume", "ws"], "cannot be used with --resume"),
    (["--script-file", "s.json", "--scene-clip", "one=a.mp4"], "N=PATH"),
])
def test_cli_rejects_invalid_combinations(argv, message, capsys):
    with pytest.raises(SystemExit):
        cli.main(argv)
    assert message in capsys.readouterr().err


def test_script_file_writes_the_workspace_and_resumes_past_the_script(tmp_path, files, captured):
    assert cli.main(["--script-file", str(files / "script.json"), "--voice-recording", str(files / "voice.wav"),
                     "--scene-clip", f"2={files / 'unbox.mp4'}:sound", "--no-voiceover"],
                    project_root=tmp_path) == 0
    workspace = captured["workspace"]
    assert captured["resume"] is True and captured["topic"] == "My review"
    assert captured["settings"].voiceover_enabled is True   # a recording turns narration on
    assert read_json(workspace.script) == SCRIPT
    manifest = custom_media.load_manifest(workspace)
    assert manifest["voice"]["file"].endswith(".wav")
    assert [(clip["scene"], clip["keep_audio"]) for clip in manifest["clips"]] == [(2, True)]
    assert all((workspace.root / clip["file"]).read_bytes() == b"clip" for clip in manifest["clips"])
    assert workspace.done("script")


@pytest.mark.parametrize("change,message", [
    (lambda folder: ["--scene-clip", f"3={folder / 'unbox.mp4'}"], "Scene 3 is not in your script"),
    (lambda folder: ["--scene-clip", f"1={folder / 'unbox.mp4'}", "--scene-clip", f"1={folder / 'unbox.mp4'}"],
     "more than one clip"),
    (lambda folder: ["--scene-clip", f"1={folder / 'voice.wav'}"], "Choose a video clip file"),
    (lambda folder: ["--voice-recording", str(folder / "unbox.mp4")], "Choose a voice recording file"),
    (lambda folder: ["--voice-recording", str(folder / "missing.wav")], "File not found"),
])
def test_invalid_media_fails_and_leaves_no_workspace(tmp_path, files, captured, caplog, change, message):
    assert cli.main(["--script-file", str(files / "script.json"), *change(files)], project_root=tmp_path) == 1
    assert message in caplog.text
    assert not captured
    assert not list((tmp_path / "assets/temp").glob("*"))


def test_media_limits_match_the_api(tmp_path, files, monkeypatch, captured, caplog):
    from app import uploads
    assert uploads.LIMITS is custom_media.MEDIA_LIMITS
    monkeypatch.setattr(custom_media, "probe", lambda path: {"streams": [{"codec_type": "audio"}],
                                                              "format": {"duration": "901"}})
    assert cli.main(["--script-file", str(files / "script.json"), "--voice-recording", str(files / "voice.wav")],
                    project_root=tmp_path) == 1
    assert "no longer than 15 minutes" in caplog.text


@pytest.mark.parametrize("script,message", [
    ({"title": "", "scenes": SCRIPT["scenes"]}, "title"),
    ({"title": "T", "scenes": []}, "1 to 40 scenes"),
    ({"title": "T", "scenes": [{"narration": "x" * 2001, "visual_keyword": "k"}]}, "narration must be"),
    ({"title": "T", "scenes": [{"narration": "x", "visual_keyword": "k", "extra": 1}]}, "only narration"),
])
def test_script_file_uses_the_api_script_limits(tmp_path, script, message):
    path = tmp_path / "script.json"
    path.write_text(json.dumps(script), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        custom_media.load_script_file(path, None)


def test_text_script_is_split_without_changing_words(tmp_path):
    from pipeline.config import Settings
    path = tmp_path / "script.txt"
    text = "First I open the box. It is heavy.\n\nThen I try it out. It works well."
    path.write_text(text, encoding="utf-8")
    script = custom_media.load_script_file(path, Settings(deepseek_api_key=""))
    assert " ".join(scene["narration"] for scene in script["scenes"]).split() == text.split()


def test_mocked_stage_run_uses_the_manifest(tmp_path, files, monkeypatch):
    monkeypatch.setattr(cli, "preflight", lambda *a: None)
    seen = {}
    original = cli.run_pipeline

    def run_with_mocks(topic, settings, workspace, root, resume=False, cleanup=False, stages=None):
        stages = {name: Mock() for name in cli.STEPS}
        stages["broll"].side_effect = lambda: seen.update(manifest=custom_media.load_manifest(workspace))
        stages["render"].side_effect = lambda: (workspace.output_path(root / "output").parent.mkdir(parents=True),
                                                workspace.output_path(root / "output").touch())
        code = original(topic, settings, workspace, root, resume, cleanup, stages)
        seen["stages"] = stages
        return code
    monkeypatch.setattr(cli, "run_pipeline", run_with_mocks)
    assert cli.main(["--script-file", str(files / "script.json"), "--scene-clip", f"1={files / 'unbox.mp4'}",
                     "--no-subtitles", "--no-bgm"], project_root=tmp_path) == 0
    seen["stages"]["script"].assert_not_called()
    assert [clip["scene"] for clip in seen["manifest"]["clips"]] == [1]
