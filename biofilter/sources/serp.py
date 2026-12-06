"""Shared plumbing for search-engine sources (Brave, Searlo, …).

- `site:` query building and result → Profile parsing, identical across engines
- `MeteredSource`: a monthly request quota. The pipeline sets `allowance` from what
  the `_quota` tab says was already used this month; the source stops when it's spent.
"""

import html
import re
import time
from urllib.parse import parse_qs, urlparse

import requests

from biofilter.core.links import INSTAGRAM, TIKTOK, parse_profile_url
from biofilter.models import Profile

SITES = {INSTAGRAM: "instagram.com", TIKTOK: "tiktok.com"}

# Without these most hits are posts/videos, whose text is a caption, not a bio. Google
# honours them only partly, so post results are still handled (username only) below.
_SITE_FILTERS = {
    INSTAGRAM: "-inurl:p -inurl:reel -inurl:reels -inurl:explore",
    TIKTOK: "-inurl:video -inurl:photo",
}
_POST_PATH = re.compile(r"^/(p|reel|reels|tv)/|^/@[^/]+/(video|photo)/")

# Boilerplate around the real bio in profile-page descriptions.
_N = r"[\d.,]+\s*[KkMm]?"
_BIO_NOISE = [
    # IG: "3,094 Followers, 3 Following, 101 Posts - See Instagram photos and videos from X (@x)"
    re.compile(rf"^{_N}\s+Followers?,\s*{_N}\s+Following,\s*{_N}\s+Posts?\s*-\s*", re.I),
    re.compile(r"See Instagram photos and videos from .*$", re.I),
    # IG: "13929 followers · 511 following · 285 posts · @user: “bio”"
    re.compile(rf"^{_N}\s+followers?\s*·\s*{_N}\s+following\s*·\s*{_N}\s+posts?\s*·\s*@[\w.]+:\s*", re.I),
    # TikTok: "Name (@user) on TikTok | 825 Likes. 104 Followers. bio.Watch the latest video from …"
    re.compile(rf"^.*?\(@[\w.]+\)\s+on TikTok\s*\|\s*{_N}\s+Likes\.\s*{_N}\s+Followers\.\s*", re.I),
    re.compile(r"\.?\s*Watch the latest video from .*$", re.I),
    # TikTok: "bio.Watch Nyomi | Dutch UGC Creator's popular videos: "…". Join 9476 followers…"
    re.compile(r"\.?\s*Watch [^\n]{0,120}?['’]s? popular videos\b.*$", re.I | re.S),
]

# "Jenni | UGC | Digital Marketing (@ugcbyjennikonen) • Instagram photos and videos"
_TITLE_NAME = re.compile(r"^(?P<name>.*?)\s*\(@[^)]+\)")
_TAGS = re.compile(r"<[^>]+>")
# Post captions in results end with "… - @thereseravn.ugc on January 9, 2026"
_POST_AUTHOR = re.compile(r"-\s*@?(?P<user>[A-Za-z0-9._]{1,30}) on [A-Z][a-z]+ \d{1,2}, \d{4}")
_IG_POST_PATHS = ("/p/", "/reel/", "/reels/", "/tv/")


def site_query(platform: str, query: str) -> str:
    return " ".join(filter(None, [f"site:{SITES[platform]}", _SITE_FILTERS.get(platform), query]))


def clean(text: str) -> str:
    return html.unescape(_TAGS.sub("", text or "")).strip()


def unwrap_redirect(url: str) -> str:
    """Google-sourced engines sometimes hand back google.com/goto?url=… or /url?q=…"""
    parsed = urlparse(url or "")
    if (parsed.hostname or "").endswith("google.com") and parsed.path in ("/goto", "/url"):
        qs = parse_qs(parsed.query)
        for key in ("url", "q"):
            if qs.get(key):
                return qs[key][0]
    return url or ""


def is_post_url(url: str) -> bool:
    return bool(_POST_PATH.match(urlparse(url).path))


def profile_bio(text: str) -> str:
    bio = clean(text)
    for pattern in _BIO_NOISE:
        bio = pattern.sub("", bio).strip()
    return bio.strip("“”\"' ")


def _ig_post_author(url: str, text: str) -> str | None:
    parsed = urlparse(url)
    if (parsed.hostname or "").removeprefix("www.") != "instagram.com" or not parsed.path.startswith(_IG_POST_PATHS):
        return None
    authors = _POST_AUTHOR.findall(clean(text))
    return authors[-1].lower() if authors else None


def profile_from_serp(url: str, title: str, snippet: str, query: str, source: str,
                      alt_snippet: str = "") -> Profile | None:
    """`alt_snippet`: a second text field some engines return; whichever yields the
    longer real bio wins (Searlo puts IG bios in `snippet` but TikTok's in `description`)."""
    url = unwrap_redirect(url)
    parsed = parse_profile_url(url)
    if not parsed:
        # A post: we learn who posted it, but its caption is not their bio — leave bio
        # empty so enrichment (or a later run) decides whether the account matches.
        author = _ig_post_author(url, snippet) or _ig_post_author(url, alt_snippet)
        return Profile(INSTAGRAM, author, source=source, query=query) if author else None
    platform, username = parsed
    if is_post_url(url):  # a TikTok video: we know the account, not its bio
        return Profile(platform, username, source=source, query=query)
    m = _TITLE_NAME.match(clean(title))
    return Profile(
        platform=platform,
        username=username,
        name=m.group("name").strip() if m else "",
        bio=max(profile_bio(snippet), profile_bio(alt_snippet), key=len),
        source=source,
        query=query,
    )


class MeteredSource:
    """Counts outbound requests and refuses to pass `allowance` for this run.

    Subclasses call `self._get(...)` (None once the quota is spent) and `self._ok(...)`,
    which files non-fatal HTTP errors in `errors` so one failed request doesn't throw
    away what the others already found.
    """

    name = ""
    min_interval = 0.0   # seconds between requests
    max_retries = 3      # on 429

    def __init__(self, monthly_cap: int | None, session: requests.Session | None):
        self.monthly_cap = monthly_cap
        self.allowance: int | None = None   # set by the pipeline; None = unlimited
        self.requests = 0
        self.exhausted = False
        self.stop_reason = ""
        self.errors: list[str] = []
        self.session = session or requests.Session()
        self._last = 0.0

    def _stop(self, reason: str) -> None:
        self.exhausted = True
        self.stop_reason = reason

    def _send(self, url: str, **kwargs) -> requests.Response:
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        try:
            return self.session.get(url, timeout=30, **kwargs)
        finally:
            self._last = time.monotonic()

    @staticmethod
    def _retry_after(resp: requests.Response, attempt: int) -> float:
        hint = resp.headers.get("Retry-After")
        if not hint:
            try:
                hint = resp.json().get("retryAfterSec")
            except ValueError:
                pass
        try:
            return min(float(hint), 30.0)
        except (TypeError, ValueError):
            return float(2 ** (attempt + 1))  # 2, 4, 8 s

    def _get(self, url: str, **kwargs) -> requests.Response | None:
        if self.exhausted:
            return None
        if self.allowance is not None and self.requests >= self.allowance:
            self._stop(f"đạt giới hạn {self.monthly_cap} lượt/tháng")
            return None
        self.requests += 1  # counted before sending: errs on the side of under-spending
        resp = self._send(url, **kwargs)
        for attempt in range(self.max_retries):
            if resp.status_code != 429:
                return resp
            time.sleep(self._retry_after(resp, attempt))
            resp = self._send(url, **kwargs)
        if resp.status_code == 429:
            self.requests -= 1  # rate-limited requests aren't billed
        return resp

    def _ok(self, resp: requests.Response, label: str) -> bool:
        if resp.status_code in (401, 403):
            self._stop(f"API key bị từ chối (HTTP {resp.status_code})")
            return False
        if resp.status_code >= 400:
            self.errors.append(f"{label}: HTTP {resp.status_code}")
            return False
        return True
