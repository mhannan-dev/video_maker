"""Creator media in a job workspace: the creator's clips and voice recording.

The API (and the CLI) write `custom_media.json` plus copies under `uploads/`; the pipeline stages
read it here. Without the manifest every stage behaves exactly as before.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path

from .media import probe, probe_duration, run_ffmpeg
from .workspace import atomic_output, atomic_write, read_json, write_json

logger = logging.getLogger(__name__)
MANIFEST = "custom_media.json"
BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


# --- Manifest -------------------------------------------------------------------------------

def _inside_uploads(workspace, relative):
    if not isinstance(relative, str) or not relative.startswith("uploads/"):
        raise ValueError("Creator media must be inside the workspace uploads folder")
    uploads = (workspace.root / "uploads").resolve()
    path = (workspace.root / relative).resolve()
    if path.parent != uploads or not path.is_file():
        raise ValueError("Creator media file is missing")
    return path


def load_manifest(workspace):
    """Return the validated manifest, or None for jobs without creator media."""
    path = workspace.path(MANIFEST)
    if not path.is_file():
        return None
    data = read_json(path)
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Unsupported creator media manifest")
    voice = data.get("voice")
    clips = data.get("clips") or []
    if voice is not None:
        _inside_uploads(workspace, voice.get("file") if isinstance(voice, dict) else None)
    seen = set()
    for clip in clips:
        scene = clip.get("scene") if isinstance(clip, dict) else None
        if not isinstance(scene, int) or isinstance(scene, bool) or scene < 1 or scene in seen:
            raise ValueError("Invalid creator clip scene")
        seen.add(scene)
        _inside_uploads(workspace, clip.get("file"))
        if not isinstance(clip.get("keep_audio"), bool):
            raise ValueError("Invalid creator clip sound choice")
    return {"version": 1, "voice": voice, "clips": clips}


def scene_clips(manifest):
    return {clip["scene"]: clip for clip in (manifest or {}).get("clips", [])}


def voice_file(workspace, manifest):
    voice = (manifest or {}).get("voice")
    return _inside_uploads(workspace, voice["file"]) if voice else None


def broll_record(manifest):
    """The creator-clip part of broll_inputs.json, so resume can tell inputs apart."""
    return [{"scene": clip["scene"], "upload_id": clip.get("upload_id"), "keep_audio": clip["keep_audio"]}
            for clip in (manifest or {}).get("clips", [])]


# --- Creator clips (B-roll) -----------------------------------------------------------------

def clip_audio_path(workspace, index):
    return workspace.path(f"audio/clip_{index:02d}.wav")


def source_user_clip(clip, index, scene, workspace):
    """Normalise a creator clip into the scene's clip slot and return its source record."""
    source = _inside_uploads(workspace, clip["file"])
    with atomic_output(workspace.clip(index)) as temporary:
        run_ffmpeg(["-y", "-i", str(source), "-map", "0:v:0", "-an", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(temporary)])
    audio = clip_audio_path(workspace, index)
    audio.unlink(missing_ok=True)
    has_audio = any(stream.get("codec_type") == "audio" for stream in probe(source).get("streams", []))
    if clip["keep_audio"] and has_audio:
        with atomic_output(audio) as temporary:
            run_ffmpeg(["-y", "-i", str(source), "-map", "0:a:0", "-vn", "-ar", "48000", "-ac", "1",
                        "-c:a", "pcm_s16le", str(temporary)])
    elif clip["keep_audio"]:
        logger.warning("Scene %s: your clip has no sound to keep", index)
    logger.info("Scene %s: using your clip", index)
    return {"scene_index": index, "kind": "video", "provider": "user", "video_id": clip.get("upload_id") or "",
            "author": "You", "page_url": "", "license_url": None, "keyword": scene["visual_keyword"],
            "file": f"clips/scene_{index:02d}.mp4", "keep_audio": bool(clip["keep_audio"] and has_audio)}


# --- Creator voice recording ----------------------------------------------------------------

def _normalise_word(word):
    text = unicodedata.normalize("NFC", str(word)).casefold().translate(BANGLA_DIGITS)
    return re.sub(r"[^\w]", "", text)


def script_words(scenes):
    """[(scene index 0-based, normalised word)] for every narration word, in order."""
    words = []
    for index, scene in enumerate(scenes):
        for word in scene["narration"].split():
            cleaned = _normalise_word(word)
            if cleaned:
                words.append((index, cleaned))
    return words


def align_scenes(scenes, spoken, total, window=8):
    """Scene durations from a recording's word timestamps.

    `spoken` is [{"word", "start", "end"}] from Whisper. Script words are matched greedily to the
    next matching spoken word within `window` words; each scene boundary falls midway between the
    last matched word of one scene and the first matched word of the next. A boundary with no
    matches is placed by the scene's share of script characters. Returns (durations, match ratio).
    """
    if not scenes:
        raise ValueError("Alignment needs at least one scene")
    total = float(total)
    expected = script_words(scenes)
    heard = [(_normalise_word(item.get("word", "")), float(item.get("start", 0)), float(item.get("end", 0)))
             for item in spoken]
    heard = [item for item in heard if item[0]]
    first_match, last_match = {}, {}
    position, matched = 0, 0
    for scene_index, word in expected:
        for offset in range(position, min(position + window, len(heard))):
            if heard[offset][0] == word:
                first_match.setdefault(scene_index, heard[offset][1])
                last_match[scene_index] = heard[offset][2]
                position, matched = offset + 1, matched + 1
                break
    characters = [max(1, len(scene["narration"])) for scene in scenes]
    total_characters = sum(characters)
    boundaries = [0.0]
    for index in range(1, len(scenes)):
        before, after = last_match.get(index - 1), first_match.get(index)
        if before is not None and after is not None and after >= before:
            boundary = (before + after) / 2
        else:
            boundary = total * sum(characters[:index]) / total_characters
        boundaries.append(min(max(boundary, boundaries[-1] + 0.1), total))
    boundaries.append(total)
    durations = [round(end - start, 3) for start, end in zip(boundaries, boundaries[1:])]
    if any(duration <= 0 for duration in durations):
        raise ValueError("The recording is too short for the number of scenes")
    return durations, (matched / len(expected) if expected else 0.0)


def transcribe_words(settings, audio_path):
    import whisper  # Large dependency; loaded only when a recording is used.
    from .languages import resolve
    from .subtitles import filtered_words
    model = whisper.load_model(settings.whisper_model)
    result = model.transcribe(str(audio_path), language=resolve(settings.language).whisper, word_timestamps=True)
    return filtered_words(word for segment in result["segments"] for word in segment.get("words", []))


def recorded_voiceover(script, settings, workspace, manifest, transcribe=transcribe_words):
    """Use the creator's recording as the narration: convert, align scenes, split per scene."""
    source = voice_file(workspace, manifest)
    workspace.set_timing_mode("measured")
    with atomic_output(workspace.voiceover) as temporary:
        run_ffmpeg(["-y", "-i", str(source), "-vn", "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(temporary)])
    total = probe_duration(workspace.voiceover)
    words = transcribe(settings, workspace.voiceover)
    durations, ratio = align_scenes(script["scenes"], words, total)
    if ratio < 0.5:
        logger.warning("Your recording may not match your script: %.0f%% of the script's words were recognised",
                       ratio * 100)
    start = 0.0
    for index, duration in enumerate(durations, 1):
        wave = workspace.path(f"audio/scene_{index:02d}.wav")
        with atomic_output(wave) as temporary:
            run_ffmpeg(["-y", "-i", str(workspace.voiceover), "-af",
                        f"atrim=start={start:.3f}:duration={duration:.3f},asetpts=PTS-STARTPTS",
                        "-c:a", "pcm_s16le", str(temporary)])
        with atomic_output(workspace.audio(index)) as temporary:
            run_ffmpeg(["-y", "-i", str(wave), "-c:a", "libmp3lame", "-q:a", "4", str(temporary)])
        start += duration
    write_json(workspace.durations, durations)
    write_json(workspace.words, {"max_words": settings.sub_max_words, "words": words,
                                 "source": "recording"})
    logger.info("Voiceover taken from your recording")
    return durations


def narration_fingerprint(manifest, settings):
    voice = (manifest or {}).get("voice")
    if not voice:
        return None
    return {"source": "recording", "upload_id": voice.get("upload_id"), "language": settings.language}


# --- Clip sound bed (render) ----------------------------------------------------------------

def build_clip_bed(workspace, durations, manifest):
    """Concatenate kept clip sound (or silence) per scene into audio/clip_bed.wav; None when unused."""
    kept = {clip["scene"] for clip in (manifest or {}).get("clips", []) if clip.get("keep_audio")}
    kept = {index for index in kept if clip_audio_path(workspace, index).is_file()}
    bed = workspace.path("audio/clip_bed.wav")
    if not kept:
        bed.unlink(missing_ok=True)
        return None
    parts = []
    for index, duration in enumerate(durations, 1):
        part = workspace.path(f"audio/clip_bed_{index:02d}.wav")
        if index in kept:
            command = ["-y", "-i", str(clip_audio_path(workspace, index)), "-af",
                       f"apad,atrim=duration={duration:.3f}", "-ar", "48000", "-ac", "1"]
        else:
            command = ["-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", f"{duration:.3f}"]
        with atomic_output(part) as temporary:
            run_ffmpeg([*command, "-c:a", "pcm_s16le", str(temporary)])
        parts.append(part.name)
    listing = workspace.path("audio/clip_bed.txt")
    atomic_write(listing, "".join(f"file '{name}'\n" for name in parts))
    with atomic_output(bed) as temporary:
        run_ffmpeg(["-y", "-f", "concat", "-safe", "0", "-i", "audio/clip_bed.txt", "-c:a", "pcm_s16le",
                    str(temporary)], cwd=workspace.root)
    return bed


def clip_bed_graph(voice_label, bed_label, volume):
    """Filter graph that ducks the clip-sound bed under the voice and mixes them into [voicebed]."""
    return (f"[{voice_label}]asplit=2[bedvoice][bedside];[{bed_label}]volume={volume}[bedraw];"
            "[bedraw][bedside]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=300[bedducked];"
            "[bedvoice][bedducked]amix=inputs=2:duration=first:normalize=0[voicebed];")


def creator_status(workspace):
    """(every scene has a creator clip, a creator recording is used) for preflight; safe on bad input."""
    if workspace is None:
        return False, False
    try:
        manifest = load_manifest(workspace)
        if manifest is None:
            return False, False
        scenes = read_json(workspace.script)["scenes"]
    except (OSError, ValueError, KeyError, TypeError):
        return False, False
    clips = scene_clips(manifest)
    covered = bool(scenes) and all(index in clips for index in range(1, len(scenes) + 1))
    return covered, manifest.get("voice") is not None


def creator_fingerprint(workspace, settings):
    """Render-fingerprint entries for creator media; empty for jobs without it (old fingerprints match)."""
    if workspace is None:
        return {}
    try:
        manifest = load_manifest(workspace)
    except (OSError, ValueError):
        return {"creator_media": "invalid"}
    if manifest is None:
        return {}
    entries = {}
    narration = narration_fingerprint(manifest, settings)
    if narration is not None:
        entries["narration"] = narration
    if any(clip.get("keep_audio") for clip in manifest.get("clips", [])):
        entries["clip_audio_volume"] = settings.clip_audio_volume
    if manifest.get("clips"):
        entries["creator_clips"] = broll_record(manifest)
    return entries
