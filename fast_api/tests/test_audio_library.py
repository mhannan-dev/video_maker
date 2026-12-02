import base64
import pytest
from app.audio_library import ImportTrack, import_track, track_info


def payload(**overrides):
    return ImportTrack(filename="Calm music.mp3", audio_base64=base64.b64encode(b"ID3test audio").decode(), **overrides)


def test_import_keeps_attribution_and_does_not_overwrite(tmp_path):
    first = import_track(tmp_path, payload(title="Calm", artist="Artist", attribution_required=True, attribution="Credits from YouTube"))
    second = import_track(tmp_path, payload())
    assert first["filename"] != second["filename"]
    assert (tmp_path / "assets/bgm" / first["filename"]).read_bytes() == b"ID3test audio"
    assert track_info(tmp_path, first["filename"])["attribution"] == "Credits from YouTube"
    assert first["source"] == "youtube_audio_library"


def test_required_credit_must_be_supplied(tmp_path):
    with pytest.raises(ValueError, match="attribution"):
        import_track(tmp_path, payload(attribution_required=True))
    assert not (tmp_path / "assets/bgm").exists()


@pytest.mark.parametrize("name", ["../track.mp3", "track.wav", "C:/track.mp3"])
def test_invalid_import_names_are_rejected(tmp_path, name):
    body = payload()
    body.filename = name
    with pytest.raises(ValueError):
        import_track(tmp_path, body)


def test_invalid_audio_and_traversal_metadata(tmp_path):
    body = payload()
    body.audio_base64 = "not base64!"
    with pytest.raises(ValueError):
        import_track(tmp_path, body)
    assert track_info(tmp_path, "../secret") is None
