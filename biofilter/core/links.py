"""Canonical profile links — the dedup key stored in the `_seen` tab."""

import re
from urllib.parse import unquote, urlparse

INSTAGRAM = "instagram"
TIKTOK = "tiktok"
PLATFORMS = (INSTAGRAM, TIKTOK)

# First path segments on instagram.com that are pages, not usernames.
_IG_RESERVED = {
    "p", "reel", "reels", "explore", "stories", "accounts", "tv", "direct",
    "about", "legal", "developer", "web", "challenge", "popular", "locations", "tags",
}
_IG_USERNAME = re.compile(r"^[a-z0-9._]{1,30}$")
_TT_USERNAME = re.compile(r"^[a-z0-9._]{2,24}$")


def profile_url(platform: str, username: str) -> str:
    """The one canonical link per account; usernames are case-insensitive on both platforms."""
    user = username.strip().lstrip("@").lower()
    if platform == INSTAGRAM:
        return f"https://www.instagram.com/{user}/"
    if platform == TIKTOK:
        return f"https://www.tiktok.com/@{user}"
    raise ValueError(f"unknown platform: {platform}")


def parse_profile_url(url: str) -> tuple[str, str] | None:
    """(platform, username) for any IG/TikTok link that points into an account, else None.

    Post links count too (instagram.com/<user>/reel/..., tiktok.com/@<user>/video/...),
    because the account is what we want.
    """
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    for prefix in ("www.", "m."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    parts = [p for p in unquote(parsed.path).split("/") if p]
    if not parts:
        return None

    if host == "instagram.com":
        user = parts[0].lower()
        if user in _IG_RESERVED or not _IG_USERNAME.match(user):
            return None
        return INSTAGRAM, user

    if host == "tiktok.com":
        if not parts[0].startswith("@"):
            return None
        user = parts[0][1:].lower()
        if not _TT_USERNAME.match(user):
            return None
        return TIKTOK, user

    return None
