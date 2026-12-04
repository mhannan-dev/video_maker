"""Fill plans and framing choices; no FFmpeg needed."""
import pytest

from pipeline.scene_fill import (MIN_SPEED, choose_fit, crop_fraction, fit_graph, scene_fill_plan,
                                 scene_graph)


def total(plan):
    return plan["main_seconds"] + plan["fill_seconds"] + plan["hold_seconds"]


def test_long_clip_plays_at_normal_speed():
    plan = scene_fill_plan(6, 9)
    assert plan == {"duration": 6, "speed": 1, "main_seconds": 6, "fill_seconds": 0,
                    "hold_seconds": 0, "still": False}


def test_unknown_length_is_treated_as_long_enough():
    assert scene_fill_plan(4, None)["main_seconds"] == 4


def test_slowing_alone_covers_a_small_gap():
    plan = scene_fill_plan(6, 5)
    assert plan["speed"] == pytest.approx(5 / 6, abs=1e-6)
    assert plan["fill_seconds"] == 0 and plan["hold_seconds"] == 0
    assert total(plan) == pytest.approx(6)


def test_slow_then_fill():
    plan = scene_fill_plan(10, 5, fill_length=8)
    assert plan["speed"] == MIN_SPEED
    assert plan["main_seconds"] == pytest.approx(5 / 0.75, abs=1e-6)
    assert plan["fill_seconds"] == pytest.approx(10 - 5 / 0.75, abs=1e-6)
    assert plan["hold_seconds"] == 0


def test_slow_fill_and_hold():
    plan = scene_fill_plan(10, 3, fill_length=2)
    assert plan["main_seconds"] == pytest.approx(4)
    assert plan["fill_seconds"] == 2
    assert plan["hold_seconds"] == pytest.approx(4)
    assert total(plan) == pytest.approx(10)


def test_slow_then_hold_without_fill():
    plan = scene_fill_plan(8, 3)
    assert plan["main_seconds"] == pytest.approx(4)
    assert plan["fill_seconds"] == 0 and plan["hold_seconds"] == pytest.approx(4)


def test_very_short_clip_still_sums_to_the_scene():
    plan = scene_fill_plan(7, 0.1, fill_length=0.2)
    assert plan["speed"] == MIN_SPEED
    assert total(plan) == pytest.approx(7)


def test_photo_scene_holds_without_fill():
    plan = scene_fill_plan(6, 2, fill_length=5, still=True)
    assert plan["still"] and plan["speed"] == 1 and plan["fill_seconds"] == 0
    assert plan["hold_seconds"] == pytest.approx(4)


def test_invalid_duration():
    with pytest.raises(ValueError):
        scene_fill_plan(0, 3)


def test_crop_fraction_and_auto_threshold():
    assert crop_fraction(1920, 1080, 1080, 1920) == pytest.approx(1 - (9 / 16) ** 2)
    assert choose_fit("auto", 1920, 1080, 1080, 1920) == "blur"
    assert choose_fit("auto", 1920, 1080, 1920, 1080) == "crop"
    assert choose_fit("auto", 1440, 1080, 1920, 1080) == "crop"  # 4:3 → 16:9 loses 25% exactly
    assert choose_fit("blur", 1440, 1080, 1920, 1080) == "blur"
    assert choose_fit("blur", 1920, 1080, 1280, 720) == "crop"  # same shape: nothing to blur
    assert choose_fit("crop", 1920, 1080, 1080, 1920) == "crop"
    assert choose_fit("auto", None, None, 1080, 1920) == "crop"


def test_fit_graphs():
    crop = fit_graph("in", "out", "crop", (1080, 1920), 30)
    assert crop == ("[in]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                    "fps=30,setsar=1[out]")
    blur = fit_graph("in", "out", "blur", (1080, 1920), 30)
    assert "boxblur=20:2" in blur and "force_original_aspect_ratio=decrease" in blur
    assert "overlay=(W-w)/2:(H-h)/2" in blur and blur.endswith("[out]")


def test_scene_graph_order_and_no_loop():
    plan = scene_fill_plan(10, 3, fill_length=2)
    graph = scene_graph(plan, {"main": "blur", "fill": "crop"}, (1080, 1920), 30, fill_input=1)
    assert "setpts=(PTS-STARTPTS)/0.750000" in graph and "trim=end=3.000000" in graph
    assert graph.index("[main_fit]") < graph.index("concat=n=2") < graph.index("tpad=stop_mode=clone")
    assert "loop" not in graph
    plain = scene_graph(scene_fill_plan(4, 9), {}, (1920, 1080), 25)
    assert "concat" not in plain and "fps=25" in plain
