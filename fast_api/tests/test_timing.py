import json
from types import SimpleNamespace

import pytest

from pipeline.timing import write_non_narrated_durations
from pipeline.workspace import Workspace


def timing_workspace(path):
    return SimpleNamespace(durations=path, set_timing_mode=lambda mode: None)


def test_non_narrated_timings_use_configured_frames_and_even_allocation(tmp_path):
    durations_path = tmp_path / "durations.json"
    workspace = timing_workspace(durations_path)
    script = {"scenes": [{}, {}, {}, {}]}
    settings = SimpleNamespace(target_duration=31 / 30, frame_rate=30)

    durations = write_non_narrated_durations(script, settings, workspace)

    assert durations == [8 / 30, 8 / 30, 8 / 30, 7 / 30]
    assert all(duration > 0 for duration in durations)
    assert abs(sum(durations) - settings.target_duration) <= 1 / settings.frame_rate
    assert json.loads(durations_path.read_text(encoding="utf-8")) == durations


def test_non_narrated_timings_follow_non_default_output_frame_rate(tmp_path):
    workspace = timing_workspace(tmp_path / "durations.json")
    script = {"scenes": [{}, {}, {}]}

    durations = write_non_narrated_durations(
        script,
        SimpleNamespace(target_duration=1.1, frame_rate=24),
        workspace,
    )

    assert durations == [9 / 24, 9 / 24, 8 / 24]
    assert abs(sum(durations) - 1.1) <= 1 / 24


def test_impossible_non_narrated_timing_preserves_existing_file(tmp_path):
    durations_path = tmp_path / "durations.json"
    durations_path.write_text("[9]\n", encoding="utf-8")
    workspace = timing_workspace(durations_path)

    with pytest.raises(ValueError, match="at least one frame to each of 3 scenes"):
        write_non_narrated_durations(
            {"scenes": [{}, {}, {}]},
            SimpleNamespace(target_duration=0.1, frame_rate=24),
            workspace,
        )

    assert durations_path.read_text(encoding="utf-8") == "[9]\n"


@pytest.mark.parametrize(
    "script,settings",
    [
        ({"scenes": []}, SimpleNamespace(target_duration=1, frame_rate=30)),
        ({"scenes": [{}]}, SimpleNamespace(target_duration=float("nan"), frame_rate=30)),
        ({"scenes": [{}]}, SimpleNamespace(target_duration=1, frame_rate=0)),
    ],
)
def test_invalid_non_narrated_timing_inputs_are_rejected(tmp_path, script, settings):
    workspace = timing_workspace(tmp_path / "durations.json")

    with pytest.raises(ValueError):
        write_non_narrated_durations(script, settings, workspace)

    assert not workspace.durations.exists()


def test_non_narrated_timing_does_not_need_speech_artifacts(tmp_path):
    workspace = timing_workspace(tmp_path / "durations.json")

    durations = write_non_narrated_durations(
        {"scenes": [{}, {}]},
        SimpleNamespace(target_duration=1, frame_rate=30),
        workspace,
    )

    assert durations == [0.5, 0.5]


def test_generated_timings_record_their_mode(tmp_path):
    workspace = Workspace.create(tmp_path, "generated timing")

    write_non_narrated_durations(
        {"scenes": [{}]},
        SimpleNamespace(target_duration=1, frame_rate=30),
        workspace,
    )

    assert workspace.timing_mode_path.read_text(encoding="utf-8").strip() == "generated"
