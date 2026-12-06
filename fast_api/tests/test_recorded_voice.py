"""Creator voice recording: scene alignment, the recorded-voiceover stage and its resume rules."""
import os
import shutil
from pathlib import Path

import pytest

from pipeline import custom_media, tts
from pipeline.config import Settings
from pipeline.render import render_fingerprint, workspace_fingerprint
from pipeline.workspace import Workspace, read_json, write_json


def spoken(text, start=0.0, step=0.5):
    return [{"word": word, "start": start + index * step, "end": start + index * step + 0.4}
            for index, word in enumerate(text.split())]


# --- 5.1 alignment ------------------------------------------------------------------------------

def test_exact_match_splits_midway_between_scenes():
    scenes = [{"narration": "one two three"}, {"narration": "four five"}]
    words = spoken("one two three") + spoken("four five", start=3.0)
    durations, ratio = custom_media.align_scenes(scenes, words, 5.0)
    # Scene 1 last word ends at 1.4, scene 2 starts at 3.0: boundary at 2.2.
    assert durations == [2.2, 2.8]
    assert ratio == 1.0


def test_missing_words_still_align_on_the_words_that_were_said():
    scenes = [{"narration": "alpha beta gamma delta"}, {"narration": "epsilon zeta eta"}]
    words = spoken("alpha gamma delta") + spoken("zeta eta", start=4.0)   # "beta" and "epsilon" skipped
    durations, ratio = custom_media.align_scenes(scenes, words, 6.0)
    assert durations[0] == pytest.approx((1.4 + 4.0) / 2)
    assert sum(durations) == pytest.approx(6.0)
    assert ratio == pytest.approx(5 / 7)


def test_extra_spoken_words_are_skipped():
    scenes = [{"narration": "hello world"}, {"narration": "good night"}]
    words = spoken("um hello uh world so") + spoken("good er night", start=4.0)
    durations, ratio = custom_media.align_scenes(scenes, words, 6.0)
    assert durations[0] == pytest.approx((1.9 + 4.0) / 2)
    assert ratio == 1.0


def test_bangla_digits_and_danda_match():
    scenes = [{"narration": "আমার বয়স ২৫ বছর।"}, {"narration": "আমি ঢাকায় থাকি।"}]
    words = spoken("আমার বয়স 25 বছর") + spoken("আমি ঢাকায় থাকি", start=3.0)
    durations, ratio = custom_media.align_scenes(scenes, words, 5.0)
    assert ratio == 1.0
    # Scene 1's last word ("বছর।", danda stripped) ends at 1.9; scene 2 starts at 3.0.
    assert durations == [pytest.approx(2.45), pytest.approx(2.55)]


def test_unmatched_boundary_falls_back_to_character_share():
    scenes = [{"narration": "a" * 30}, {"narration": "b" * 10}]
    durations, ratio = custom_media.align_scenes(scenes, spoken("nothing matches here"), 8.0)
    assert durations == [6.0, 2.0]
    assert ratio == 0.0


def test_too_short_recording_is_rejected():
    with pytest.raises(ValueError):
        custom_media.align_scenes([{"narration": "x"}], [], 0.0)


# --- 5.1 / 5.2 the recorded-voiceover stage ----------------------------------------------------

SCRIPT = {"title": "Review", "scenes": [{"narration": "one two three", "visual_keyword": "a"},
                                        {"narration": "four five", "visual_keyword": "b"}]}


def recorded_workspace(tmp_path):
    workspace = Workspace.create(tmp_path, "rec")
    write_json(workspace.script, SCRIPT)
    uploads = workspace.path("uploads")
    uploads.mkdir()
    (uploads / ("f" * 32 + ".wav")).write_bytes(b"voice")
    write_json(workspace.path("custom_media.json"), {"version": 1, "clips": [],
               "voice": {"file": "uploads/" + "f" * 32 + ".wav", "upload_id": "f" * 32}})
    return workspace


@pytest.fixture
def fake_audio(monkeypatch):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        Path(args[-1]).parent.mkdir(parents=True, exist_ok=True)
        Path(args[-1]).write_bytes(b"audio")
    monkeypatch.setattr(custom_media, "run_ffmpeg", run)
    monkeypatch.setattr(custom_media, "probe_duration", lambda path: 5.0)
    return calls


def no_tts(*args, **kwargs):
    raise AssertionError("a text-to-speech provider was called")


def test_recording_replaces_tts(tmp_path, monkeypatch, fake_audio, caplog):
    workspace = recorded_workspace(tmp_path)
    for name in ("synthesize", "synthesize_elevenlabs", "verify_spoken_language"):
        if hasattr(tts, name):
            monkeypatch.setattr(tts, name, no_tts)
    words = spoken("one two three") + spoken("four five", start=3.0)
    original = custom_media.recorded_voiceover
    monkeypatch.setattr(custom_media, "recorded_voiceover",
                        lambda *args, **kwargs: original(*args, transcribe=lambda s, p: words))
    durations = tts.voiceover(SCRIPT, Settings(language="en"), workspace)
    assert durations == [2.2, 2.8]
    assert read_json(workspace.durations) == [2.2, 2.8]
    saved = read_json(workspace.words)
    assert saved["source"] == "recording" and len(saved["words"]) == 5
    assert workspace.has_measured_timing()
    assert all(workspace.audio(index).is_file() for index in (1, 2))
    trims = [call for call in fake_audio if any("atrim=start=" in str(part) for part in call)]
    assert "atrim=start=0.000:duration=2.200" in trims[0][4]
    assert "atrim=start=2.200:duration=2.800" in trims[1][4]
    assert "may not match" not in caplog.text


def test_mismatched_recording_warns(tmp_path, fake_audio, caplog):
    workspace = recorded_workspace(tmp_path)
    manifest = custom_media.load_manifest(workspace)
    custom_media.recorded_voiceover(SCRIPT, Settings(), workspace, manifest,
                                    transcribe=lambda s, p: spoken("something else entirely"))
    assert "may not match your script" in caplog.text


def test_recording_fingerprint_differs_from_every_tts_fingerprint(tmp_path):
    workspace = recorded_workspace(tmp_path)
    settings = Settings(language="en")
    recorded = workspace_fingerprint(settings, workspace)["narration"]
    assert recorded["source"] == "recording"
    for provider in ("elevenlabs", "edge"):
        try:
            tts_fingerprint = render_fingerprint(Settings(language="en", tts_provider=provider))["narration"]
        except (TypeError, ValueError):
            continue
        assert tts_fingerprint != recorded


def test_resume_skips_the_recorded_voiceover(tmp_path, fake_audio):
    from pipeline.fingerprints import speech_inputs
    workspace = recorded_workspace(tmp_path)
    settings = Settings(language="en")
    custom_media.recorded_voiceover(SCRIPT, settings, workspace, custom_media.load_manifest(workspace),
                                    transcribe=lambda s, p: spoken("one two three four five"))
    options = workspace_fingerprint(settings, workspace)
    write_json(workspace.path("speech_inputs.json"), speech_inputs(workspace, options["narration"]))
    assert workspace.done("voiceover", render_options=options)
    changed = dict(options, narration=dict(options["narration"], upload_id="e" * 32))
    assert not workspace.done("voiceover", render_options=changed)


def test_subtitles_reuse_recording_words_only_when_fresh(tmp_path):
    from pipeline.subtitles import _recording_words
    workspace = recorded_workspace(tmp_path)
    workspace.voiceover.parent.mkdir(parents=True, exist_ok=True)
    workspace.voiceover.write_bytes(b"audio")
    write_json(workspace.words, {"max_words": 4, "words": spoken("one two"), "source": "recording"})
    assert len(_recording_words(workspace)) == 2
    write_json(workspace.words, {"max_words": 4, "words": spoken("one two")})
    assert _recording_words(workspace) is None
    write_json(workspace.words, {"max_words": 4, "words": spoken("one two"), "source": "recording"})
    later = workspace.words.stat().st_mtime + 10
    os.utime(workspace.voiceover, (later, later))
    assert _recording_words(workspace) is None


# --- 5.3 integration: a real recording through Whisper and FFmpeg -------------------------------

def _whisper_available():
    try:
        import whisper  # noqa: F401
    except ImportError:
        return False
    return True


@pytest.mark.integration
@pytest.mark.parametrize("language", ["en", "bn"])
def test_real_recording_aligns_scenes(tmp_path, language):
    from pipeline.media import ffmpeg_available, probe_duration, run_ffmpeg
    if not (ffmpeg_available() and _whisper_available()):
        pytest.skip("FFmpeg and Whisper are required")
    import asyncio
    try:
        import edge_tts
    except ImportError:
        pytest.skip("edge-tts is needed to synthesise the test recording")
    voices = {"en": "en-US-GuyNeural", "bn": "bn-BD-PradeepNeural"}
    texts = {"en": ["The river runs past the old mill every morning.",
                    "At night the village lights glow over the water."],
             "bn": ["নদীটা প্রতিদিন সকালে পুরনো কলের পাশ দিয়ে বয়ে যায়।",
                    "রাতে গ্রামের আলো পানির উপর জ্বলে ওঠে।"]}
    parts = []
    for index, text in enumerate(texts[language], 1):
        part = tmp_path / f"part{index}.mp3"
        try:
            asyncio.run(edge_tts.Communicate(text, voices[language]).save(str(part)))
        except Exception as error:  # Network or voice unavailable.
            pytest.skip(f"{language} voice unavailable for synthesis: {error}")
        parts.append(part)
    gap = 2.0
    recording = tmp_path / "recording.wav"
    run_ffmpeg(["-y", "-i", str(parts[0]), "-i", str(parts[1]), "-filter_complex",
                f"[0:a]aresample=48000,apad=pad_dur={gap}[a];[1:a]aresample=48000[b];[a][b]concat=n=2:v=0:a=1",
                "-ac", "1", str(recording)])
    first = probe_duration(parts[0])
    workspace = Workspace.create(tmp_path / "temp", f"rec-{language}")
    script = {"title": "River", "scenes": [{"narration": text, "visual_keyword": "river"}
                                           for text in texts[language]]}
    write_json(workspace.script, script)
    uploads = workspace.path("uploads")
    uploads.mkdir()
    shutil.copy(recording, uploads / ("a" * 32 + ".wav"))
    write_json(workspace.path("custom_media.json"), {"version": 1, "clips": [],
               "voice": {"file": "uploads/" + "a" * 32 + ".wav", "upload_id": "a" * 32}})
    settings = Settings(language=language)
    durations = tts.voiceover(script, settings, workspace)
    total = probe_duration(workspace.voiceover)
    assert sum(durations) == pytest.approx(total, abs=0.05)
    # The true boundary lies inside the gap; the aligner puts it midway between the scenes' words.
    assert abs(durations[0] - (first + gap / 2)) < 0.75 + gap / 2
    assert first - 0.25 < durations[0] < first + gap + 0.25
    from pipeline.subtitles import transcribe
    transcribe(settings, workspace)
    assert workspace.subtitles.is_file() and workspace.subtitles.read_text(encoding="utf-8").strip()
    # Render with the creator's own clips: the video is as long as the recording.
    from pipeline import broll
    from pipeline.render import render_video
    clips = []
    for index in (1, 2):
        name = f"{index:032x}.mp4"
        run_ffmpeg(["-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25", "-t", "3",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(uploads / name)])
        clips.append({"scene": index, "file": f"uploads/{name}", "keep_audio": False, "upload_id": f"{index:032x}"})
    manifest = read_json(workspace.path("custom_media.json"))
    write_json(workspace.path("custom_media.json"), dict(manifest, clips=clips))
    render_settings = Settings(language=language, output_resolution="720p", frame_rate=25,
                               bgm_disabled=True, burn_subtitles=False)
    broll.source_broll(script, render_settings, workspace)
    output = render_video(script, render_settings, workspace, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")
    assert probe_duration(output) == pytest.approx(total, abs=0.15)
