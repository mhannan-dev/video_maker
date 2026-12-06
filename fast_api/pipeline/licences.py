"""Versioned licence registry for every media source the pipeline can record."""

from __future__ import annotations

# Date every entry was last checked against the provider's published licence and API terms
# (add-timeline-manifest task 4.1). Re-check and bump when a provider changes its terms.
REGISTRY_VERSION = "2026-12-06"
ATTRIBUTION_LEVELS = frozenset({"required", "requested", "none"})


class Licence(dict):
    """Dict-compatible entry with attribute access for convenient callers."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as error:
            raise AttributeError(name) from error


def _entry(identifier, name, url, commercial_use=True, attribution="none", obligations=()):
    return Licence(id=identifier, version=REGISTRY_VERSION, name=name, url=url,
                   commercial_use=bool(commercial_use), attribution=attribution,
                   obligations=list(obligations))


REGISTRY = {
    "pexels": _entry("pexels", "Pexels License", "https://www.pexels.com/license/",
                     attribution="requested"),
    "pixabay": _entry("pixabay", "Pixabay Content License",
                      "https://pixabay.com/service/license-summary/", attribution="requested"),
    "unsplash": _entry("unsplash", "Unsplash License", "https://unsplash.com/license",
                       attribution="required", obligations=("unsplash-download-tracking",)),
    "coverr": _entry("coverr", "Coverr License", "https://coverr.co/license",
                     attribution="required"),
    "wikimedia": _entry("wikimedia", "Wikimedia Commons licence",
                        "https://commons.wikimedia.org/wiki/Commons:Licensing",
                        attribution="required", obligations=("per-item-licence-allowlist",)),
    "archive": _entry("archive", "Internet Archive item licence",
                      "https://archive.org/about/terms.php", attribution="required",
                      obligations=("per-item-licence-allowlist",)),
    "mixkit": _entry("mixkit", "Mixkit Stock Video Free License", "https://mixkit.co/license/",
                     attribution="requested"),
    "local": _entry("local", "User-provided local library", "", attribution="none",
                    obligations=("check-unknown-licence",)),
    "library": _entry("library", "User-provided local library", "", attribution="none",
                      obligations=("check-unknown-licence",)),
    "user": _entry("user", "User-provided media", "", attribution="none"),
    "generated": _entry("generated", "Generated image or video", "", attribution="none"),
    "replicate": _entry("replicate", "Replicate model output", "",
                        obligations=("check-model-licence",)),
    # Attribution depends on the track: only Creative Commons tracks need it, and the credits
    # print each track's own attribution text from its assets/bgm sidecar.
    "youtube-audio-library": _entry("youtube-audio-library", "YouTube Audio Library",
                                    "https://support.google.com/youtube/answer/3376882",
                                    attribution="none", obligations=("per-track-attribution",)),
}

for _name, _item in REGISTRY.items():
    if _item["id"] != _name:
        raise ValueError(f"Licence registry key {_name!r} does not match id {_item['id']!r}")
    if _item["attribution"] not in ATTRIBUTION_LEVELS:
        raise ValueError(f"Invalid attribution level for {_name!r}")


def entry(provider):
    """Return a registry entry by provider id, or None when unregistered."""
    return REGISTRY.get(str(provider or "").casefold())


def allowed(provider) -> bool:
    """Only registered sources whose licence permits commercial use are selectable."""
    item = entry(provider)
    return bool(item and item["commercial_use"])


def allowed_clip(clip) -> bool:
    """Whether a chosen visual may be used.

    Files from the creator's local library are always allowed (user decision, 2026-12-05):
    an unknown or unregistered licence is flagged in credits instead of blocking the file."""
    if getattr(clip, "library_file", ""):
        return True
    return allowed(getattr(clip, "provider", ""))


def fields(provider) -> dict:
    """Return the five source-record licence fields for a registered provider."""
    item = entry(provider)
    if item is None:
        return {}
    return {"license_id": item["id"], "license_version": item["version"],
            "license_name": item["name"], "license_url": item["url"],
            "attribution": item["attribution"]}


def ensure(clip):
    """Fill missing licence fields on a clip without overwriting provider specifics."""
    item = entry(getattr(clip, "provider", ""))
    if item is None and getattr(clip, "library_file", ""):
        item = REGISTRY["local"]
    if item is None:
        return False
    for key, value in fields(item["id"]).items():
        if not getattr(clip, key, ""):
            setattr(clip, key, value)
    return item["commercial_use"]
