import json
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from pipeline.config import Settings
from pipeline.script_gen import generate_script, scene_count_range, validate_script
from pipeline.workspace import Workspace, read_json


def script(words=150, scenes=10):
    per_scene = [words // scenes + (1 if i < words % scenes else 0) for i in range(scenes)]
    return {"title": "How Volcanoes Form", "scenes": [
        {"narration": " ".join(["lava"] * n), "visual_keyword": "volcano lava"} for n in per_scene]}


def client_for(*contents):
    client = Mock()
    client.chat.completions.create.side_effect = [SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=c))]) for c in contents]
    return client


@pytest.mark.parametrize("value,field", [(None, "object"), ({}, "title"), ({"title":"x"}, "scenes"),
    ({"title":"x", "scenes":[]}, "scenes"), ({"title":42,"scenes":[{}]}, "title"),
    ({"title":"x","scenes":[1]}, "scenes[0]"),
    ({"title":"x","scenes":[{"narration":[],"visual_keyword":" "}]}, "narration")])
def test_validation_errors(value, field):
    assert any(field in error for error in validate_script(value))


def test_valid_script():
    assert validate_script(script()) == []


def test_success_and_atomic_save(tmp_path):
    ws = Workspace.create(tmp_path, "volcano")
    client = client_for(json.dumps(script(37, scenes=3)))
    result = generate_script("volcano", Settings(deepseek_api_key="fake", target_duration=20, language="Bangla"), ws, client)
    assert read_json(ws.script) == result
    kwargs = client.chat.completions.create.call_args.kwargs
    assert kwargs["response_format"] == {"type": "json_object"}
    assert "37 words" in kwargs["messages"][0]["content"]
    assert "standard Bangladeshi Bangla" in kwargs["messages"][0]["content"]
    assert "110 spoken words per minute" in kwargs["messages"][0]["content"]
    assert not list(ws.root.glob("*.tmp*"))


def test_retry_then_success(tmp_path):
    expected = script(38, scenes=2)
    client = client_for("bad json", json.dumps(expected))
    ws = Workspace.create(tmp_path, "x")
    assert generate_script("x", Settings(deepseek_api_key="fake", language="en"), ws, client) == expected
    assert client.chat.completions.create.call_count == 2


@pytest.mark.parametrize("bad,expected", [(json.dumps({"title":"x"}), "scenes"),
    (json.dumps(script(10, scenes=2)), "words"), ("oops", "JSON")])
def test_all_attempts_fail(tmp_path, bad, expected):
    client = client_for(bad, bad, bad)
    ws = Workspace.create(tmp_path, "x")
    with pytest.raises(ValueError, match=expected):
        generate_script("x", Settings(deepseek_api_key="fake"), ws, client)
    assert client.chat.completions.create.call_count == 3
    assert not ws.script.exists()


@pytest.mark.parametrize("duration,expected", [(5, (1, 1)), (10, (2, 2)), (15, (2, 3)),
    (20, (2, 4)), (30, (3, 6)), (60, (7, 12)), (120, (15, 24))])
def test_scene_count_range(duration, expected):
    assert scene_count_range(duration) == expected


def test_scene_count_outside_range_is_invalid():
    assert any("expected 2" in e for e in validate_script(script(25, scenes=5), scene_range=(2, 2)))
    assert validate_script(script(25, scenes=2), scene_range=(2, 2)) == []


@pytest.mark.parametrize("duration,phrase", [(10, "exactly 2 scenes"), (20, "between 2 and 4 scenes"),
    (5, "exactly 1 scene")])
def test_prompt_states_scene_count(tmp_path, duration, phrase):
    low, _ = scene_count_range(duration)
    words = max(1, round(duration * 150 / 60))
    client = client_for(json.dumps(script(words, scenes=low)))
    generate_script("x", Settings(deepseek_api_key="fake", target_duration=duration, language="en"), Workspace.create(tmp_path, "x"), client)
    assert phrase in client.chat.completions.create.call_args.kwargs["messages"][0]["content"]


def test_prompt_requests_editorial_storytelling_and_scene_specific_visuals(tmp_path):
    client = client_for(json.dumps(script(25, scenes=2)))
    generate_script("x", Settings(deepseek_api_key="fake", target_duration=10, language="en"), Workspace.create(tmp_path, "x"), client)
    prompt = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert "curiosity-driving but accurate hook" in prompt
    assert "each scene adds a distinct beat" in prompt
    assert "concise payoff or takeaway" in prompt
    assert "Vary narration length to fit each beat rather than splitting it evenly" in prompt
    assert "depicts its narration beat" in prompt
    assert "avoid generic or repeated keywords" in prompt


@pytest.mark.parametrize(
    "language,expected_words,expected_rate,phrase",
    [("bn", 37, "110 spoken words per minute", "standard Bangladeshi Bangla"),
     ("en", 50, "150 spoken words per minute", "Write narration in English")],
)
def test_language_specific_word_targets_and_prompt_rules(
    tmp_path, language, expected_words, expected_rate, phrase
):
    duration = 20
    low, _ = scene_count_range(duration)
    client = client_for(json.dumps(script(expected_words, scenes=low)))
    generate_script(
        "topic",
        Settings(deepseek_api_key="fake", target_duration=duration, language=language),
        Workspace.create(tmp_path, language),
        client,
    )
    prompt = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert f"{expected_words} words" in prompt
    assert expected_rate in prompt
    assert phrase in prompt


def test_wrong_scene_count_is_retried(tmp_path):
    client = client_for(json.dumps(script(25, scenes=5)), json.dumps(script(25, scenes=2)))
    result = generate_script("x", Settings(deepseek_api_key="fake", target_duration=10, language="en"), Workspace.create(tmp_path, "x"), client)
    assert len(result["scenes"]) == 2
    assert "expected 2" in client.chat.completions.create.call_args_list[1].kwargs["messages"][-1]["content"]


def test_missing_key_makes_no_call(tmp_path):
    client = Mock()
    with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
        generate_script("x", Settings(), Workspace.create(tmp_path, "x"), client)
    client.chat.completions.create.assert_not_called()
