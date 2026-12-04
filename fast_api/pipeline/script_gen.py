"""Generate and validate the JSON script returned by DeepSeek."""
import json
import math
from openai import OpenAI

from .languages import resolve
from .workspace import write_json

# Each scene should carry roughly this much narration, so clips are neither
# flashing past nor lingering. Drives the allowed scene count per duration.
MIN_SECONDS_PER_SCENE = 5
MAX_SECONDS_PER_SCENE = 8


def scene_count_range(duration):
    """Allowed (min, max) scene count for a target duration in seconds."""
    floor_scenes = 1 if duration < MAX_SECONDS_PER_SCENE else 2
    low = max(floor_scenes, math.floor(duration / MAX_SECONDS_PER_SCENE))
    high = max(low, math.ceil(duration / MIN_SECONDS_PER_SCENE))
    return low, high


def validate_script(data, target_words=None, scene_range=None):
    errors = []
    if not isinstance(data, dict):
        return ["script: expected an object"]
    if not isinstance(data.get("title"), str) or not data["title"].strip():
        errors.append("title: expected non-empty text")
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return errors + ["scenes: expected a non-empty list"]
    for i, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            errors.append(f"scenes[{i}]: expected an object")
            continue
        for field in ("narration", "visual_keyword"):
            if not isinstance(scene.get(field), str) or not scene[field].strip():
                errors.append(f"scenes[{i}].{field}: expected non-empty text")
        for field in ("key_text", "cutaway_keyword"):
            if field in scene and (not isinstance(scene[field], str) or not 1 <= len(scene[field].strip()) <= 60):
                errors.append(f"scenes[{i}].{field}: expected 1 to 60 characters")
    if scene_range and not errors:
        low, high = scene_range
        if not low <= len(scenes) <= high:
            expected = str(low) if low == high else f"{low} to {high}"
            errors.append(f"scenes: got {len(scenes)} scenes; expected {expected}")
    if target_words and not errors:
        count = sum(len(scene["narration"].split()) for scene in scenes)
        if not 0.7 * target_words <= count <= 1.3 * target_words:
            errors.append(f"scenes.narration: got {count} words; expected approximately {target_words} (±30%)")
    return errors


def generate_script(topic, settings, workspace, client=None):
    if not settings.deepseek_api_key:
        raise ValueError("DEEPSEEK_API_KEY is required")
    client = client or OpenAI(api_key=settings.deepseek_api_key,
                              base_url="https://api.deepseek.com", timeout=60, max_retries=2)
    language = resolve(settings.language)
    word_target = max(1, round(settings.target_duration * language.words_per_minute / 60))
    scene_range = scene_count_range(settings.target_duration)
    low, high = scene_range
    scene_text = f"exactly {low} scene" + ("" if low == 1 else "s") if low == high else f"between {low} and {high} scenes"
    language_rules = ""
    if language.code == "bn":
        language_rules = (
            " Write natural standard Bangladeshi Bangla (চলিত ভাষা), not Kolkata Bengali or a regional dialect. "
            "Write numbers in a form that sounds natural when spoken. Keep visual keywords in English, "
            "and avoid full English sentences unless the topic requires a technical term."
        )
    messages = [{"role": "system", "content": (
        'Write an original, accurate explainer. Return only JSON with this shape: '
        '{"title":"Title", "scenes":[{"narration":"Spoken text", "visual_keyword":"ocean waves"}]}. '
        'Use an editorially intentional style common to successful short videos across platforms: '
        'open with a curiosity-driving but accurate hook, build a clear progression where each scene '
        'adds a distinct beat, and finish with a concise payoff or takeaway. Write conversationally '
        'with natural variation in sentence length; avoid formulaic filler and repeated transitions. '
        'Vary narration length to fit each beat rather than splitting it evenly, when the target duration permits. '
        f'Write narration in {language.prompt_name}, approximately {word_target} words total '
        f'for {settings.target_duration:g} seconds at {language.words_per_minute} spoken words per minute. '
        f'{language_rules}'
        f'Use {scene_text}. Give each scene a distinct, concrete, filmable 1–3 word English visual keyword '
        'that depicts its narration beat and works for stock-footage search; avoid generic or repeated keywords. '
        'Each scene must have narration and a visual keyword. Do not include stage directions in narration.')},
        {"role": "user", "content": topic}]
    if settings.effects_mode == "subtle":
        messages[0]["content"] += (
            ' For each scene also include "key_text": a short key phrase of at most 60 characters '
            'in the narration language, taken from the narration without adding claims; and '
            '"cutaway_keyword": a related, concrete 1–3 word English supporting-detail stock-video '
            'search phrase of at most 60 characters. Keep both separate from spoken narration.'
        )
    errors = []
    for attempt in range(settings.script_attempts):
        response = client.chat.completions.create(model=settings.deepseek_model,
                    response_format={"type": "json_object"}, messages=messages)
        content = response.choices[0].message.content
        try:
            script = json.loads(content)
            errors = validate_script(script, word_target, scene_range)
        except (json.JSONDecodeError, TypeError):
            errors = ["script: response is not valid JSON"]
        if not errors:
            write_json(workspace.script, script)
            return script
        if attempt + 1 < settings.script_attempts:
            messages.append({"role": "user", "content": "Correct these validation errors: " + "; ".join(errors)})
    raise ValueError("Invalid script after all attempts: " + "; ".join(errors))
