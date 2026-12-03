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

# IG post/reel links carry no username, and without these exclusions most IG hits are
# posts. Google honours them only partly, hence also `_POST_AUTHOR` below.
_SITE_FILTERS = {INSTAGRAM: "-inurl:p -inurl:reel -inurl:reels -inurl:explore"}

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


def _ig_post_author(url: str, text: str) -> str | None:
    parsed = urlparse(url)
    if (parsed.hostname or "").removeprefix("www.") != "instagram.com" or not parsed.path.startswith(_IG_POST_PATHS):
        return None
    authors = _POST_AUTHOR.findall(clean(text))
    return authors[-1].lower() if authors else None


def profile_from_serp(url: str, title: str, snippet: str, query: str, source: str) -> Profile | None:
    url = unwrap_redirect(url)
    parsed = parse_profile_url(url)
    if not parsed:
        # A post: we learn who posted it, but its caption is not their bio — leave bio
        # empty so enrichment (or a later run) decides whether the account matches.
        author = _ig_post_author(url, snippet)
        return Profile(INSTAGRAM, author, source=source, query=query) if author else None
    platform, username = parsed
    m = _TITLE_NAME.match(clean(title))
    return Profile(
        platform=platform,
        username=username,
        name=m.group("name").strip() if m else "",
        bio=clean(snippet),
        source=source,
        query=query,
    )


class MeteredSource:
    """Counts outbound requests and refuses to pass `allowance` for this run.

    Subclasses call `self._get(...)`, which returns None once the quota is spent.
    """

    name = ""

    def __init__(self, monthly_cap: int | None, session: requests.Session | None):
        self.monthly_cap = monthly_cap
        self.allowance: int | None = None   # set by the pipeline; None = unlimited
        self.requests = 0
        self.exhausted = False
        self.stop_reason = ""
        self.session = session or requests.Session()

    def _stop(self, reason: str) -> None:
        self.exhausted = True
        self.stop_reason = reason

    def _get(self, url: str, **kwargs) -> requests.Response | None:
        if self.exhausted:
            return None
        if self.allowance is not None and self.requests >= self.allowance:
            self._stop(f"đạt giới hạn {self.monthly_cap} lượt/tháng")
            return None
        self.requests += 1  # counted before sending: errs on the side of under-spending
        resp = self.session.get(url, timeout=30, **kwargs)
        if resp.status_code == 429:  # rate limited: wait once, retry once
            time.sleep(min(float(resp.headers.get("Retry-After") or 2), 10))
            resp = self.session.get(url, timeout=30, **kwargs)
        return resp
