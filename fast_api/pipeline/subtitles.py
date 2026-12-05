"""Word timestamps to short, non-overlapping SubRip cues."""
from dataclasses import dataclass, field
import math
import re

from .media import probe_duration
from .languages import resolve
from .workspace import atomic_write, read_json, write_json


@dataclass
class Cue:
    start: float
    end: float
    text: str
    tokens: list[tuple[str, float, float]] = field(default_factory=list)


def filtered_words(words):
    """Return usable word intervals, splitting any multi-word timestamps."""
    tokens = []
    for word in words:
        pieces = str(word.get("word", "")).split()
        if not pieces:
            continue
        start, end = float(word["start"]), float(word["end"])
        if not math.isfinite(start) or not math.isfinite(end) or end <= start:
            continue
        for index, piece in enumerate(pieces):
            tokens.append({
                "word": piece,
                "start": start + (end - start) * index / len(pieces),
                "end": start + (end - start) * (index + 1) / len(pieces),
            })
    return sorted(tokens, key=lambda token: (token["start"], token["end"]))


def chunk_words(words, max_words=6, max_duration=3.0, audio_duration=math.inf):
    if max_words < 1 or max_duration <= 0:
        raise ValueError("Cue word and duration limits must be positive")
    tokens = [(word["word"], word["start"], word["end"]) for word in filtered_words(words)]
    cues, current = [], []
    previous_end = 0.0

    def flush():
        if current:
            cues.append(Cue(current[0][1], current[-1][2], " ".join(t[0] for t in current),
                            list(current)))
            current.clear()

    for text, start, end in tokens:
        start = max(0.0, start, previous_end)
        end = min(end, audio_duration)
        if end <= start:
            continue
        # An unusually long single timestamp is displayed for at most three seconds.
        end = min(end, start + max_duration)
        if current and (len(current) >= max_words or end - current[0][1] > max_duration):
            flush()
        current.append((text, start, end))
        previous_end = end
        if re.search(r"[.!?।][\"'’”)]*$", text):
            flush()
    flush()
    return cues


def timestamp(seconds):
    millis = max(0, int(seconds * 1000 + 1e-6))
    hours, millis = divmod(millis, 3_600_000)
    minutes, millis = divmod(millis, 60_000)
    seconds, millis = divmod(millis, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def write_srt(path, cues):
    blocks = []
    previous_end = 0
    for cue in cues:
        if cue.start < previous_end or cue.end <= cue.start:
            raise ValueError("Subtitle cues must be chronological and non-overlapping")
        if timestamp(cue.start) == timestamp(cue.end):
            continue
        text = " ".join(cue.text.split())
        if text:
            blocks.append(f"{len(blocks) + 1}\n{timestamp(cue.start)} --> {timestamp(cue.end)}\n{text}\n")
        previous_end = cue.end
    atomic_write(path, "\n".join(blocks))


def _recording_words(workspace):
    """Words the recorded-voiceover stage already transcribed from this voiceover, or None."""
    try:
        saved = read_json(workspace.words)
    except (OSError, ValueError):
        return None
    if (not isinstance(saved, dict) or saved.get("source") != "recording"
            or not isinstance(saved.get("words"), list)
            or workspace.words.stat().st_mtime < workspace.voiceover.stat().st_mtime):
        return None
    return saved["words"]


def transcribe(settings, workspace):
    words = _recording_words(workspace)
    reused = words is not None
    if not reused:
        import whisper  # Large dependency; loaded only when this stage runs.

        model = whisper.load_model(settings.whisper_model)
        language = resolve(settings.language)
        result = model.transcribe(
            str(workspace.voiceover), language=language.whisper, word_timestamps=True
        )
        words = filtered_words(
            word for segment in result["segments"] for word in segment.get("words", [])
        )
    cues = chunk_words(words, max_words=settings.sub_max_words,
                       audio_duration=probe_duration(workspace.voiceover))
    if not cues:
        raise ValueError("Whisper returned no usable word timestamps")
    write_srt(workspace.subtitles, cues)
    saved = {"max_words": settings.sub_max_words, "words": words}
    if reused:
        saved["source"] = "recording"  # Keep it reusable if the subtitle step runs again.
    write_json(workspace.words, saved)
    return cues
