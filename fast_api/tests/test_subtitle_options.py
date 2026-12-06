from pathlib import Path
from unittest.mock import Mock

import pytest

from pipeline.config import Settings
from pipeline import cli, render, subtitles
from pipeline.workspace import Workspace, read_json, write_json
from app.schemas import CreateJob
from app.runner import JobRunner


def test_new_jobs_default_to_no_subtitles_and_allow_explicit_enable():
    assert CreateJob(topic="Ocean").subtitles_enabled is False
    assert CreateJob(topic="Ocean", subtitles_enabled=True).subtitles_enabled is True
    assert CreateJob(topic="Ocean", subtitles_enabled=False).subtitles_enabled is False


def test_cli_subtitle_override():
    args = cli.parser().parse_args(["Ocean", "--no-subtitles"])
    assert cli.settings_overrides(args)["subtitles_enabled"] is False
    assert Settings.load(None, environ={"SUBTITLES_ENABLED":"false"}).subtitles_enabled is False


def test_disabled_render_graph_does_not_burn_captions():
    args = render.mix_command("video.mp4", "audio.wav", None, "out.mp4", 10, Settings(subtitles_enabled=False))
    graph = args[args.index("-filter_complex") + 1]
    assert "subtitles=" not in graph
    assert "[0:v]null[video]" in graph


def test_default_caption_filter_is_unchanged():
    assert render.subtitle_filter(Settings(language="en")) == (
        "subtitles=render/subs.srt:force_style='FontName=Arial,FontSize=24,"
        "PrimaryColour=&H00FFFFFF,Outline=2,Alignment=2,MarginV=20':"
        "fontsdir=render/fonts"
    )


def test_box_position_size_and_text_colour_are_applied():
    settings = Settings(
        sub_style="box",
        sub_position="top",
        sub_size="large",
        sub_text_color="yellow",
    )
    style = render.caption_force_style(settings)
    assert "FontSize=32" in style
    assert "PrimaryColour=&H0000FFFF" in style
    assert "BorderStyle=3" in style and "BackColour=&H80000000" in style
    assert "Alignment=8" in style


@pytest.mark.parametrize("position,alignment,margin", [
    ("bottom", "Alignment=2", "MarginV=20"),
    ("middle", "Alignment=5", "MarginV=0"),
    ("top", "Alignment=8", "MarginV=20"),
])
def test_caption_positions(position, alignment, margin):
    style = render.caption_force_style(Settings(sub_position=position))
    assert alignment in style and margin in style


@pytest.mark.parametrize("size,font_size", [("small", 18), ("medium", 24), ("large", 32)])
def test_caption_sizes(size, font_size):
    assert f"FontSize={font_size}" in render.caption_force_style(Settings(sub_size=size))


@pytest.mark.parametrize("colour,value", [
    ("white", "&H00FFFFFF"), ("yellow", "&H0000FFFF"),
])
def test_caption_text_colours(colour, value):
    style = render.caption_force_style(Settings(sub_text_color=colour))
    assert f"PrimaryColour={value}" in style


def test_box_style_uses_box_border():
    style = render.caption_force_style(Settings(sub_style="box"))
    assert "BorderStyle=3" in style and "Outline=6" in style
    assert "BackColour=&H80000000" in style


def test_highlight_ass_uses_saved_words_and_canvas_aspect(tmp_path):
    ws = Workspace.create(tmp_path, "topic")
    ws.path("render").mkdir(exist_ok=True)
    ws.subtitles.write_text("1\n00:00:00,000 --> 00:00:02,000\none two\n")
    write_json(ws.words, {
        "max_words": 6,
        "words": [
            {"word": "one", "start": 0, "end": 1},
            {"word": "two", "start": 1, "end": 2},
        ],
    })
    settings = Settings(
        sub_style="highlight",
        sub_highlight_color="cyan",
        sub_max_words=2,
        video_format="vertical",
    )

    assert render.prepare_captions(ws, settings, 2) == "highlight"
    ass = ws.path("render/subs.ass").read_text(encoding="utf-8")
    assert "PlayResX: 162" in ass and "PlayResY: 288" in ass
    assert "{\\c&H00FFFF00&}one{\\c}" in ass
    assert "{\\c&H00FFFF00&}two{\\c}" in ass
    assert "0:00:00.00,0:00:01.00" in ass
    assert "0:00:01.00,0:00:02.00" in ass
    assert "one two" in ws.path("render/subs.srt").read_text(encoding="utf-8")


def test_highlight_events_escape_and_keep_bangla_text(tmp_path):
    path = tmp_path / "highlight.ass"
    cue = subtitles.Cue(
        0,
        2,
        "শুরু {নাম}",
        [("শুরু", 0, 1), ("{নাম}", 1, 2)],
    )
    render.write_highlight_ass(
        path,
        [cue],
        Settings(language="bn", sub_highlight_color="green"),
    )

    ass = path.read_text(encoding="utf-8")
    dialogues = [line for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert len(dialogues) == 2
    assert "0:00:00.00,0:00:01.00" in dialogues[0]
    assert "0:00:01.00,0:00:02.00" in dialogues[1]
    assert "\\{নাম\\}" in dialogues[1]
    assert "&H0000FF00&" in dialogues[1]
    assert "শুরু" in ass


@pytest.mark.parametrize("style,expected", [
    ("outline", "subtitles=render/subs.srt"),
    ("box", "subtitles=render/subs.srt"),
    ("highlight", "ass=render/subs.ass"),
])
def test_mix_uses_expected_caption_filter(style, expected):
    args = render.mix_command(
        "video.mp4", "voice.wav", None, "out.mp4", 4, Settings(sub_style=style)
    )
    graph = args[args.index("-filter_complex") + 1]
    assert expected in graph


def test_mix_omits_captions_when_burning_is_off():
    settings = Settings(burn_subtitles=False)
    args = render.mix_command("video.mp4", "voice.wav", None, "out.mp4", 4, settings)
    graph = args[args.index("-filter_complex") + 1]
    assert "[0:v]null[video]" in graph
    assert "subtitles=" not in graph and "ass=" not in graph


def test_changed_word_density_rechunks_from_saved_words(tmp_path):
    ws = Workspace.create(tmp_path, "topic")
    ws.path("render").mkdir(exist_ok=True)
    ws.subtitles.write_text("1\n00:00:00,000 --> 00:00:03,000\none two three\n")
    write_json(ws.words, {
        "max_words": 6,
        "words": [
            {"word": "one", "start": 0, "end": 1},
            {"word": "two", "start": 1, "end": 2},
            {"word": "three", "start": 2, "end": 3},
        ],
    })
    settings = Settings(sub_max_words=2)

    assert render.prepare_captions(ws, settings, 3) == "outline"
    srt = ws.path("render/subs.srt").read_text(encoding="utf-8")
    assert srt.count(" --> ") == 2
    assert "one two" in srt and "three" in srt


def test_highlight_without_saved_words_falls_back_to_outline(tmp_path, caplog):
    ws = Workspace.create(tmp_path, "topic")
    ws.path("render").mkdir(exist_ok=True)
    ws.subtitles.write_text("existing captions")

    settings = Settings(sub_style="highlight")
    assert render.prepare_captions(ws, settings, 2) == "outline"
    assert ws.path("render/subs.srt").read_text(encoding="utf-8") == "existing captions"
    assert not ws.path("render/subs.ass").exists()
    assert "Word timestamps are missing" in caplog.text


def test_burn_disabled_keeps_captions_out_of_video_and_writes_srt(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path / "temp", "topic")
    script = {"title": "My Video", "scenes": [{}]}
    write_json(ws.script, script)
    write_json(ws.sources, [{"scene_index": i} for i in range(1, len(script["scenes"]) + 1)])
    write_json(ws.durations, [2])
    ws.voiceover.write_bytes(b"voice")
    ws.clip(1).parent.mkdir(parents=True, exist_ok=True)
    ws.clip(1).write_bytes(b"clip")  # the timeline hashes every scene source
    ws.subtitles.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n")
    monkeypatch.setattr(render, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(render, "probe_duration", lambda _: 2)
    calls = []

    def run(args, cwd):
        calls.append(args)
        Path(args[-1]).touch()

    monkeypatch.setattr(render, "run_ffmpeg", run)
    settings = Settings(burn_subtitles=False, bgm_disabled=True)
    output = render.render_video(
        script, settings, ws, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts"
    )

    assert output.exists()
    assert ws.output_srt(tmp_path / "out").read_text(encoding="utf-8").startswith("1\n")
    assert "subtitles=" not in calls[-1][calls[-1].index("-filter_complex") + 1]
    assert read_json(ws.render_fingerprint_path)["subtitle_style"]["burn"] is False


def _runner_for_test():
    runner = object.__new__(JobRunner)
    runner.command = ["python", "main.py"]
    runner.store = Mock()
    runner.store.workspace.return_value.root = Path("workspace")
    return runner


def test_runner_forwards_present_caption_options():
    runner = _runner_for_test()
    job = Mock(topic="Ocean", id="id", options={
        "duration":10, "format":"vertical", "voice":"aria", "bgm":"none",
        "subtitles_enabled":True, "subtitle_style":"highlight",
        "subtitle_position":"middle", "subtitle_size":"large",
        "subtitle_color":"yellow", "subtitle_highlight_color":"cyan",
        "subtitle_words":3, "burn_subtitles":False,
    })
    command = runner.command_for(job)
    for flag, value in (
        ("--subtitle-style", "highlight"), ("--subtitle-position", "middle"),
        ("--subtitle-size", "large"), ("--subtitle-color", "yellow"),
        ("--subtitle-highlight-color", "cyan"), ("--subtitle-words", "3"),
        ("--no-burn-subtitles", None),
    ):
        assert flag in command
        if value is not None:
            assert command[command.index(flag) + 1] == value


def test_runner_omits_absent_caption_options():
    runner = _runner_for_test()
    options = {"duration":10, "format":"vertical", "voice":"aria", "bgm":"none",
               "subtitles_enabled":True}
    command = runner.command_for(Mock(topic="Ocean", id="id", options=options))
    assert not any(flag.startswith("--subtitle-") for flag in command)
    assert "--no-burn-subtitles" not in command and "--subtitles" in command


def test_runner_preserves_disabled_subtitles_in_command():
    runner = object.__new__(JobRunner)
    runner.command = ["python", "main.py"]
    runner.store = Mock()
    runner.store.workspace.return_value.root = Path("workspace")
    job = Mock(topic="Ocean", id="id", options={"duration":10,"format":"vertical","voice":"aria","bgm":"none","subtitles_enabled":False})
    assert "--no-subtitles" in runner.command_for(job)
    job.options.pop("subtitles_enabled")
    assert "--no-subtitles" not in runner.command_for(job)


def test_disabled_subtitle_stage_is_not_called(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path / "assets/temp", "topic")
    write_json(ws.script, {"title":"Ocean", "scenes":[{}]})
    output = ws.output_path(tmp_path / "output")
    output.parent.mkdir()
    stages = {step:Mock() for step in cli.STEPS}
    stages["render"].side_effect = output.touch
    monkeypatch.setattr(cli, "preflight", lambda *args:None)
    assert cli.run_pipeline("Ocean", Settings(subtitles_enabled=False), ws, tmp_path, stages=stages) == 0
    stages["subtitles"].assert_not_called()
    stages["render"].assert_called_once()
