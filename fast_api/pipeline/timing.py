"""Generate frame-aligned scene timings when narration is disabled."""
import math

from .workspace import write_json


def write_non_narrated_durations(script, settings, workspace):
    """Allocate rounded target frames evenly across scenes and atomically save seconds."""
    scenes = script.get("scenes") if isinstance(script, dict) else None
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Non-narrated timing requires a script with at least one scene")

    duration = settings.target_duration
    frame_rate = settings.frame_rate
    if (
        isinstance(duration, bool)
        or not isinstance(duration, (int, float))
        or not math.isfinite(duration)
        or duration <= 0
    ):
        raise ValueError("Target duration must be a positive finite number")
    if isinstance(frame_rate, bool) or not isinstance(frame_rate, int) or frame_rate <= 0:
        raise ValueError("Output frame rate must be a positive integer")

    total_frames = round(duration * frame_rate)
    if total_frames < len(scenes):
        raise ValueError(
            f"Target duration of {duration:g}s at {frame_rate} fps cannot allocate "
            f"at least one frame to each of {len(scenes)} scenes"
        )

    base_frames, remainder = divmod(total_frames, len(scenes))
    frame_counts = [base_frames + (index < remainder) for index in range(len(scenes))]
    durations = [frames / frame_rate for frames in frame_counts]
    workspace.set_timing_mode("generated")
    write_json(workspace.durations, durations)
    return durations
