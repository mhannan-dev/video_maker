"""Post-render quality checks: measure the finished video and report warnings, never failures."""
from datetime import datetime, timezone
import logging
import re
import subprocess

from .config import redact
from .media import probe_duration
from .workspace import read_json, write_json

logger = logging.getLogger(__name__)
REPORT_VERSION = 1
DURATION_TOLERANCE = 0.25
BLACK_MIN = 0.5
FREEZE_MIN = 3.0
SILENCE_MIN = 2.0
LOUDNESS_RANGE = (-18.0, -10.0)
TRUE_PEAK_LIMIT = -1.0
ANALYSIS_TIMEOUT = 1800
CHECK_IDS = ("duration", "black_frames", "frozen_frames", "silence", "loudness", "true_peak",
             "caption_timing", "held_scene")
DETAIL_KEYS = ("start", "end", "scene", "value", "expected", "limit")

_NUMBER = r"(-?\d+(?:\.\d+)?)"


def _check(check_id, ok, message, **details):
    clean = {key: round(float(value), 2) for key, value in details.items()
             if key in DETAIL_KEYS and value is not None}
    return {"id": check_id, "ok": ok, "message": message, **({"details": clean} if clean else {})}


def _clock(seconds):
    seconds = max(0.0, float(seconds))
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def analysis_command(video, has_audio):
    command = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
               "-vf", f"blackdetect=d={BLACK_MIN}:pix_th=0.10,freezedetect=n=0.003:d={FREEZE_MIN}"]
    if has_audio:
        command += ["-af", f"silencedetect=n=-50dB:d={SILENCE_MIN},ebur128=peak=true"]
    else:
        command += ["-an"]
    return command + ["-f", "null", "-"]


def run_analysis(video, has_audio):
    result = subprocess.run(analysis_command(video, has_audio), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=ANALYSIS_TIMEOUT, check=False)
    if result.returncode != 0:
        raise RuntimeError("FFmpeg analysis failed")
    return result.stderr


def _intervals(text, start_pattern, end_pattern, total):
    """Pair start/end markers in order; an unterminated start runs to the end of the video."""
    events = sorted([(float(m.start()), "start", float(m.group(1))) for m in re.finditer(start_pattern, text)]
                    + [(float(m.start()), "end", float(m.group(1))) for m in re.finditer(end_pattern, text)])
    intervals, opened = [], None
    for _, kind, value in events:
        if kind == "start":
            opened = value
        elif opened is not None:
            intervals.append((opened, value))
            opened = None
    if opened is not None:
        intervals.append((opened, total))
    return intervals


def parse_black(text):
    return [(float(a), float(b)) for a, b in
            re.findall(rf"black_start:{_NUMBER}\s+black_end:{_NUMBER}", text)]


def parse_freeze(text, total):
    return _intervals(text, rf"freeze_start:\s*{_NUMBER}", rf"freeze_end:\s*{_NUMBER}", total)


def parse_silence(text, total):
    return _intervals(text, rf"silence_start:\s*{_NUMBER}", rf"silence_end:\s*{_NUMBER}", total)


def parse_loudness(text):
    """Return (integrated LUFS, true peak dBFS) from the ebur128 summary; None when absent or -inf."""
    summary = text[text.rfind("Summary:"):] if "Summary:" in text else text
    integrated = re.findall(rf"I:\s+{_NUMBER}\s+LUFS", summary)
    peak = re.findall(rf"Peak:\s+{_NUMBER}\s+dBFS", summary)
    return (float(integrated[-1]) if integrated else None, float(peak[-1]) if peak else None)


def parse_srt(text):
    stamp = r"(\d+):(\d{2}):(\d{2})[,.](\d{3})"
    cues = []
    for match in re.finditer(stamp + r"\s*-->\s*" + stamp, text):
        values = [int(v) for v in match.groups()]
        start = values[0] * 3600 + values[1] * 60 + values[2] + values[3] / 1000
        end = values[4] * 3600 + values[5] * 60 + values[6] + values[7] / 1000
        cues.append((start, end))
    return cues


def planned_static_spans(plans):
    """Time spans where a still image or a last-frame hold is expected, so not a fault."""
    spans, start = [], 0.0
    for plan in plans or []:
        duration = float(plan.get("duration", 0))
        if plan.get("still"):
            spans.append((start, start + duration))
        elif plan.get("hold_seconds", 0) > 0:
            spans.append((start + duration - float(plan["hold_seconds"]), start + duration))
        start += duration
    return spans


def _covered(interval, spans):
    a, b = interval
    if b <= a:
        return True
    overlap = sum(max(0.0, min(b, y) - max(a, x)) for x, y in spans)
    # A freeze also includes the 3 s detection window before it; allow some slack.
    return overlap / (b - a) >= 0.8


def build_checks(stderr, actual, expected, has_audio, narration, plans, captions):
    checks = []
    if abs(actual - expected) > DURATION_TOLERANCE:
        checks.append(_check("duration", False, f"The video lasts {actual:.2f}s but {expected:.2f}s was expected.",
                             value=actual, expected=expected, limit=DURATION_TOLERANCE))
    else:
        checks.append(_check("duration", True, "Length matches the narration and scenes."))

    black = [(a, b) for a, b in parse_black(stderr) if b - a >= BLACK_MIN]
    checks += [_check("black_frames", False, f"Black picture from {_clock(a)} to {_clock(b)}.", start=a, end=b)
               for a, b in black] or [_check("black_frames", True, "No black stretches.")]

    statics = planned_static_spans(plans)
    frozen = [(a, b) for a, b in parse_freeze(stderr, actual) if not _covered((a, b), statics)]
    checks += [_check("frozen_frames", False, f"The picture is frozen from {_clock(a)} to {_clock(b)}.",
                      start=a, end=b) for a, b in frozen] or [_check("frozen_frames", True, "No frozen stretches.")]

    if has_audio and narration:
        silent = [(a, min(b, expected)) for a, b in parse_silence(stderr, actual)
                  if a < expected and min(b, expected) - a >= SILENCE_MIN]
        checks += [_check("silence", False, f"No sound from {_clock(a)} to {_clock(b)} during narration.",
                          start=a, end=b) for a, b in silent] or [_check("silence", True, "No long silences.")]
    if has_audio:
        integrated, peak = parse_loudness(stderr)
        low, high = LOUDNESS_RANGE
        if integrated is None:
            checks.append(_check("loudness", False, "The audio has no measurable loudness."))
        elif not low <= integrated <= high:
            word = "quiet" if integrated < low else "loud"
            checks.append(_check("loudness", False,
                                 f"Too {word}: {integrated:.1f} LUFS (target {low:.0f} to {high:.0f} LUFS).",
                                 value=integrated, limit=low if integrated < low else high))
        else:
            checks.append(_check("loudness", True, f"Loudness {integrated:.1f} LUFS is within range.",
                                 value=integrated))
        if peak is not None and peak > TRUE_PEAK_LIMIT:
            checks.append(_check("true_peak", False,
                                 f"Peaks reach {peak:.1f} dBTP; keep them at or below {TRUE_PEAK_LIMIT:.0f} dBTP.",
                                 value=peak, limit=TRUE_PEAK_LIMIT))
        elif peak is not None:
            checks.append(_check("true_peak", True, "Peaks are within the limit.", value=peak))

    if captions is not None:
        problems = []
        for number, (start, end) in enumerate(captions, 1):
            if end > actual + 0.05:
                problems.append(_check("caption_timing", False, f"Caption {number} ends after the video ends.",
                                       start=start, end=end))
            if number < len(captions) and end > captions[number][0] + 0.001:
                problems.append(_check("caption_timing", False, f"Caption {number} overlaps the next caption.",
                                       start=start, end=end))
        checks += problems or [_check("caption_timing", True, "Captions fit the video.")]

    held = [plan for plan in plans or [] if plan.get("hold_seconds", 0) > 0 and not plan.get("still")]
    checks += [_check("held_scene", False,
                      f"Scene {plan['scene']} footage was too short; its last frame is held for "
                      f"{plan['hold_seconds']:.1f}s.", scene=plan["scene"], value=plan["hold_seconds"])
               for plan in held if isinstance(plan.get("scene"), int)]
    return checks


def run_quality_checks(workspace, video, expected, *, has_audio, narration, captions_path=None):
    """Measure the final video and save ``qa.json``; errors become an "unavailable" report."""
    created = datetime.now(timezone.utc).isoformat()
    try:
        try:
            plans = read_json(workspace.path("render/fill_plan.json"))
        except (OSError, ValueError):
            plans = []
        plans = plans if isinstance(plans, list) else []
        captions = None
        if captions_path is not None:
            captions = parse_srt(captions_path.read_text(encoding="utf-8", errors="replace"))
        actual = probe_duration(video)
        stderr = run_analysis(video, has_audio)
        checks = build_checks(stderr, actual, float(expected), has_audio, narration, plans, captions)
        status = "warnings" if any(not check["ok"] for check in checks) else "passed"
        report = {"version": REPORT_VERSION, "status": status, "created_at": created, "checks": checks}
        warnings = sum(not check["ok"] for check in checks)
        if warnings:
            logger.warning("Quality checks found %s warning(s); see the job's quality report", warnings)
    except Exception as error:
        logger.warning("Quality checks unavailable: %s", redact(type(error).__name__))
        report = {"version": REPORT_VERSION, "status": "unavailable", "created_at": created, "checks": [],
                  "reason": "Quality analysis failed"}
    try:
        write_json(workspace.path("qa.json"), report)
    except OSError as error:
        logger.warning("Could not save the quality report: %s", redact(error))
    return report


def public_report(value):
    """Whitelist a stored report for HTTP; return None when it is not a valid v1 report."""
    if not isinstance(value, dict) or value.get("version") != REPORT_VERSION:
        return None
    if value.get("status") not in {"passed", "warnings", "unavailable"} or not isinstance(value.get("created_at"), str):
        return None
    checks = []
    for item in value.get("checks") if isinstance(value.get("checks"), list) else []:
        if (not isinstance(item, dict) or item.get("id") not in CHECK_IDS or not isinstance(item.get("ok"), bool)
                or not isinstance(item.get("message"), str)):
            continue
        check = {"id": item["id"], "ok": item["ok"], "message": item["message"][:300]}
        details = item.get("details")
        if isinstance(details, dict):
            clean = {key: details[key] for key in DETAIL_KEYS
                     if isinstance(details.get(key), (int, float)) and not isinstance(details.get(key), bool)}
            if clean:
                check["details"] = clean
        checks.append(check)
    report = {"version": REPORT_VERSION, "status": value["status"], "created_at": value["created_at"][:40],
              "checks": checks}
    if isinstance(value.get("reason"), str):
        report["reason"] = value["reason"][:200]
    return report
