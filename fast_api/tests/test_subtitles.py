import json
from pathlib import Path
import re
import sys
from unittest.mock import Mock
import pytest
from pipeline import subtitles
from pipeline.config import Settings
from pipeline.workspace import Workspace, read_json


def words():
    return json.loads((Path(__file__).parent / "fixtures/words.json").read_text())


def test_long_sentence_limits_and_order():
    cues = subtitles.chunk_words(words())
    assert len(cues) >= 3
    assert sum(len(c.text.split()) for c in cues) == 18
    assert all(len(c.text.split()) <= 6 and c.end - c.start <= 3 for c in cues)
    assert all(a.end <= b.start for a, b in zip(cues, cues[1:]))


def test_sentence_breaks_duration_limits_overlaps_and_audio_end():
    source = [{"word":"One.","start":0,"end":0.8}, {"word":"Two words","start":0.5,"end":2},
              {"word":"Long","start":2,"end":9}, {"word":"last","start":8,"end":12}]
    cues = subtitles.chunk_words(source, audio_duration=10)
    assert cues[0].text == "One."
    assert cues[-1].end <= 10
    assert all(c.end - c.start <= 3 and len(c.text.split()) <= 6 for c in cues)
    assert all(a.end <= b.start for a,b in zip(cues, cues[1:]))


def test_srt_round_trip(tmp_path):
    cues = subtitles.chunk_words(words())
    path = tmp_path / "subtitles.srt"
    subtitles.write_srt(path, cues)
    blocks = path.read_text(encoding="utf-8").strip().split("\n\n")
    def parse(value):
        h,m,s,ms = map(int, re.split(r"[:,]", value))
        return h*3600+m*60+s+ms/1000
    for index, (block, cue) in enumerate(zip(blocks, cues), 1):
        lines = block.splitlines()
        assert int(lines[0]) == index
        start,end = lines[1].split(" --> ")
        assert parse(start) == pytest.approx(cue.start, abs=0.001)
        assert parse(end) == pytest.approx(cue.end, abs=0.001)
        assert lines[2] == cue.text
    assert subtitles.timestamp(3661.123) == "01:01:01,123"
    with pytest.raises(ValueError, match="chronological"):
        subtitles.write_srt(path, [subtitles.Cue(1,2,"x"), subtitles.Cue(1.5,3,"y")])


def test_whisper_config_and_final_audio_clamp(monkeypatch, tmp_path):
    whisper = Mock()
    whisper.load_model.return_value.transcribe.return_value = {"segments":[{"words":words()}]}
    monkeypatch.setitem(sys.modules, "whisper", whisper)
    monkeypatch.setattr(subtitles, "probe_duration", lambda _: 7.0)
    ws = Workspace.create(tmp_path, "topic")
    cues = subtitles.transcribe(Settings(whisper_model="small", language="English"), ws)
    whisper.load_model.assert_called_once_with("small")
    whisper.load_model.return_value.transcribe.assert_called_once_with(str(ws.voiceover), language="en", word_timestamps=True)
    assert cues[-1].end == 7
    assert ws.subtitles.exists()
    saved = read_json(ws.words)
    assert saved["max_words"] == 6
    assert saved["words"] == subtitles.filtered_words(words())
    assert all(
        word["start"] < word["end"] for word in saved["words"]
    )


def test_word_filtering_matches_cue_building():
    source = [
        {"word": "One Two", "start": 0, "end": 1},
        {"word": "", "start": 1, "end": 2},
        {"word": "bad", "start": 2, "end": 2},
        {"word": "late", "start": 4, "end": 5},
    ]
    filtered = subtitles.filtered_words(source)
    assert [word["word"] for word in filtered] == ["One", "Two", "late"]
    cues = subtitles.chunk_words(filtered, max_words=2)
    assert " ".join(cue.text for cue in cues) == "One Two late"
    assert cues[0].tokens == [("One", 0.0, 0.5), ("Two", 0.5, 1.0)]
