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

# Boilerplate around the real bio in profile-page descriptions. Google localises it
# (German "bei TikTok … Follower*innen", Spanish "en TikTok … seguidores", Ukrainian …).
_N = r"[\d.,]+\s*[KkMm]?\+?"
_STAT = r"\s*[^\d.|]{0,20}?\d+(?:[.,]\d+)?\s*[KkMm]?[^\d.]{0,25}\."   # "18.2K Likes." / "Слідкувачі: 624."
_BIO_NOISE = [
    # "Oct 26, 2026 ... " / "3 days ago ... " in front of an IG snippet
    re.compile(r"^(?:[A-Z][a-z]{2} \d{1,2}, \d{4}|\d+ \w+ ago)\s*\.\.\.\s*"),
    # IG: "3,094 Followers, 3 Following, 101 Posts - See Instagram photos and videos from X (@x)"
    re.compile(rf"^{_N}\s+Followers?,\s*{_N}\s+Following,\s*{_N}\s+Posts?\s*-\s*", re.I),
    re.compile(r"See Instagram photos and videos from .*$", re.I),
    # IG: "6.7K+ followers · 870 following · 252 posts · @user: “bio”" (each count optional)
    re.compile(rf"^(?:{_N}\s+followers?\s*·\s*)?(?:{_N}\s+following\s*·\s*)?{_N}\s+posts?\s*·\s*"
               r"(?:@[\w.]+(?::|\s*\.\.\.)\s*)?", re.I),
    # TikTok: "Name (@user) on/bei/en/у TikTok (тикток) |18.2K Likes.1419 Follower*innen.bio"
    re.compile(rf"^.*?\(@[\w.]+\)\s+\S+\s+TikTok(?:\s*\([^)]*\))?\s*\|(?:{_STAT}){{1,2}}\s*", re.I),
    # TikTok tails: "….Watch the latest video from …", "….Schau dir die beliebten Videos …"
    re.compile(r"\.?\s*Watch the latest video from .*$", re.I | re.S),
    re.compile(r"\.?\s*Watch [^\n]{0,120}?['’]s? popular videos\b.*$", re.I | re.S),
    re.compile(r"\.\s*(?:Schau dir|Echa un vistazo|Bekijk|Kolla in|Titta på|Katso|Se (?:de|den|det|seneste)|"
               r"Посмотрите|Дивіться|Regarde|Guarda)\b.*$", re.I | re.S),
    # Snippet that starts mid-sentence in the tail: "... UGC AI's popular videos: "…". Join 43…"
    re.compile(r"^\.\.\.\s[^\n]{0,120}?['’]s? popular videos\b.*$", re.I | re.S),
]

# "Jenni | UGC | Digital Marketing (@ugcbyjennikonen) • Instagram photos and videos"
_TITLE_NAME = re.compile(r"^(?P<name>.*?)\s*\(@[^)]+\)")
# Google shortens titles ("Hamburg (@helen.vltn)"); descriptions keep the full name.
_FULL_NAME = re.compile(r"(?:photos and videos from|Fotos und Videos von|fotos y videos de|"
                        r"foto's en video's van)\s+(?P<name>.*?)\s*\(@", re.I)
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
    names = [m.group("name") for m in (_TITLE_NAME.match(clean(title)), _FULL_NAME.search(clean(snippet)),
                                        _FULL_NAME.search(clean(alt_snippet))) if m]
    names += [m.group("name") for text in (snippet, alt_snippet)
              if (m := re.match(rf"^(?P<name>.*?)\s*\(@{re.escape(username)}\)\s+\S+\s+TikTok", clean(text), re.I))]
    bio = max(profile_bio(snippet), profile_bio(alt_snippet), key=len)
    # IG snippet "Helen | UGC Creatorin | Hamburg · @helen.vltn. …": name, not bio
    bio = re.sub(rf"^[^\n]{{0,100}}?·\s*@{re.escape(username)}\.?\s*(?:\.\.\.\s*)?", "", bio, flags=re.I)
    return Profile(
        platform=platform,
        username=username,
        name=max((" ".join(n.split()) for n in names), key=len, default=""),
        bio=bio,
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
