import json
from types import SimpleNamespace

import pytest

from pipeline.config import Settings
from pipeline.script_gen import MAX_SCENES, fallback_keyword, script_sentences, split_script

BANGLA = ("সুন্দরবন পৃথিবীর সবচেয়ে বড় ম্যানগ্রোভ বন। এখানে রয়েল বেঙ্গল টাইগার থাকে। "
          "জোয়ার-ভাটায় বনের চেহারা বদলে যায়! নদী আর খাল মিলে এক বিশাল জাল তৈরি করেছে। "
          "মৌয়ালরা মধু সংগ্রহ করতে গভীর বনে যান। কিন্তু বাঘের ভয় সবসময় থাকে।") * 3
ENGLISH = ("This phone has a bright display.  The battery lasts two full days! "
           "Is the camera good? It is excellent in daylight.\n\nLow light photos are softer. "
           "Overall, it is the best value this year.") * 4


def normalised(text):
    return " ".join(text.split())


class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls += 1
        content = self.payload if isinstance(self.payload, str) else json.dumps(self.payload)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.mark.parametrize("text,language", [(BANGLA, "bn"), (ENGLISH, "en")])
def test_fallback_keeps_every_word_in_order(text, language):
    result = split_script(text, Settings(), language=language)
    assert result["fallback"] is True
    assert normalised(" ".join(scene["narration"] for scene in result["scenes"])) == normalised(text)
    assert 1 < len(result["scenes"]) <= MAX_SCENES
    assert all(scene["visual_keyword"] for scene in result["scenes"])
    assert result["title"]


def test_sentence_split_handles_danda_and_marks():
    assert script_sentences("এক। দুই! Three? Four.\n\nFive") == ["এক।", "দুই!", "Three?", "Four.", "Five"]


def test_ai_boundaries_are_used_and_text_is_never_rewritten():
    sentences = script_sentences(ENGLISH)
    payload = {"title": "Phone review", "scenes": [
        {"start": 0, "end": 3, "visual_keyword": "phone display"},
        {"start": 4, "end": len(sentences) - 1, "visual_keyword": "camera photos"}]}
    client = FakeClient(payload)
    result = split_script(ENGLISH, Settings(deepseek_api_key="k"), language="en", client=client)
    assert client.calls == 1 and result["fallback"] is False and result["title"] == "Phone review"
    assert [scene["visual_keyword"] for scene in result["scenes"]] == ["phone display", "camera photos"]
    assert result["scenes"][0]["narration"] == " ".join(sentences[:4])
    assert normalised(" ".join(scene["narration"] for scene in result["scenes"])) == normalised(ENGLISH)


@pytest.mark.parametrize("payload", [
    "not json",
    {"scenes": []},
    {"scenes": [{"start": 1, "end": 2, "visual_keyword": "gap"}]},
    {"scenes": [{"start": 0, "end": 0, "visual_keyword": "too short"}]},
    {"scenes": [{"start": 0, "end": 999, "visual_keyword": "past end"}]},
    {"scenes": [{"start": 0, "end": 23, "visual_keyword": ""}]},
    {"scenes": [{"start": 0, "end": 23, "narration": "rewritten", "visual_keyword": "x" * 61}]},
])
def test_invalid_model_output_falls_back(payload):
    result = split_script(ENGLISH, Settings(deepseek_api_key="k"), language="en", client=FakeClient(payload))
    assert result["fallback"] is True
    assert normalised(" ".join(scene["narration"] for scene in result["scenes"])) == normalised(ENGLISH)


def test_no_key_or_fake_mode_never_calls_the_provider():
    client = FakeClient({"scenes": []})
    assert split_script(ENGLISH, Settings(), language="en", client=client)["fallback"] is True
    assert split_script(ENGLISH, Settings(deepseek_api_key="k"), language="en", client=client,
                        use_ai=False)["fallback"] is True
    assert client.calls == 0


def test_scene_count_is_capped_for_long_scripts():
    text = " ".join(f"Sentence number {index} is short." for index in range(600))[:8000]
    result = split_script(text, Settings(), language="en")
    assert 1 <= len(result["scenes"]) <= MAX_SCENES


@pytest.mark.parametrize("text,message", [("   ", "Write or paste"), ("x" * 8001, "within 8000")])
def test_empty_or_long_text_is_rejected(text, message):
    with pytest.raises(ValueError, match=message):
        split_script(text, Settings())


def test_fallback_keyword_uses_latin_words_or_a_neutral_default():
    assert fallback_keyword("The battery lasts two full days") == "battery lasts"
    assert fallback_keyword("নতুন iPhone camera দারুণ") == "iphone camera"
    assert fallback_keyword("শুধু বাংলা লেখা।") == "abstract background"
