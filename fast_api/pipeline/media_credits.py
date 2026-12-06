"""Create a readable credits sidecar from safe source records."""

import json
from pathlib import Path

from .workspace import atomic_output

REVIEW_NOTICE = ("Review notice: Recognisable people, logos, trademarks and possible Content ID claims "
                 "were not checked automatically. Review the video before publishing.")


def music_credit(bgm_dir, track):
    """Title and attribution of a music track from its `assets/bgm/<file>.json` sidecar.

    A track without a valid sidecar is still named by its file name, so the credits never
    hide that music was used. Returns ("", "") when there is no track."""
    if not track:
        return "", ""
    name = Path(str(track)).name
    sidecar = Path(bgm_dir) / f"{name}.json"
    try:
        record = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        record = None
    if not isinstance(record, dict) or record.get("filename") != name:
        return name, ""
    title = str(record.get("title") or name).strip()
    attribution = str(record.get("attribution") or "").strip()
    return title, attribution


def credits_text(records, music_title="", music_attribution=""):
    lines = ["Media credits", ""]

    def add_credit(record, scene, role=""):
        provider = str(record.get("provider", "")).strip()
        if not provider or provider in {"generated", "replicate", "user"}:
            return
        raw_author = str(record.get("author") or "").strip()
        author = raw_author or "Creator not listed"
        page = str(record.get("page_url") or "").strip()
        license_id = str(record.get("license_id") or "").strip()
        license_name = str(record.get("license_name") or "License details on source page").strip()
        license_url = str(record.get("license_url") or "").strip()
        attribution = str(record.get("attribution") or "requested").strip()
        label = f"Scene {scene}{' ' + role if role else ''}"
        if provider == "coverr":
            lines.append(f"{label}: " + (f"Video by {raw_author} on Coverr"
                                         if raw_author else "Video on Coverr"))
        else:
            lines.append(f"{label}: {author} — {provider}")
        if page:
            lines.append(f"  Source: {page}")
        elif provider == "coverr":
            lines.append("  Source: https://coverr.co")
        if license_id == "unknown" or attribution == "check":
            lines.append("  Licence unknown — check before publishing")
        else:
            lines.append(f"  License: {license_name}" + (f" ({license_url})" if license_url else ""))
            if attribution == "required":
                lines.append("  Attribution required")
            elif attribution == "requested":
                lines.append("  Attribution requested")
        if provider == "archive":
            lines.append("  Internet Archive item — verify its public-domain status before publishing")
        if record.get("library_file"):
            lines.append(f"  Local file: {record['library_file']}")

    for record in records:
        if not isinstance(record, dict):
            continue
        scene = record.get("scene_index", "?")
        add_credit(record, scene)
        for role in ("fill", "cutaway"):
            nested = record.get(role)
            if isinstance(nested, dict):
                add_credit(nested, scene, role)
    if music_title or music_attribution:
        lines.extend(["", "Music"])
        if music_title:
            lines.append(f"  {music_title}")
        if music_attribution:
            lines.append(f"  {music_attribution}")
    lines.extend(["", REVIEW_NOTICE])
    return "\n".join(lines) + "\n"


def write_media_credits(records, path: str | Path, music_title="", music_attribution=""):
    text = credits_text(records, music_title, music_attribution)
    with atomic_output(path) as temporary:
        temporary.write_text(text, encoding="utf-8", newline="\n")
    return Path(path)
