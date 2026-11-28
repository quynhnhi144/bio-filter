"""Brave Search API — `site:instagram.com <phrase>` style queries.

Only sees profiles Brave has indexed, and the snippet may be an old bio; IG profiles
get a fresh bio from the Graph API afterwards when that is configured.
"""

import html
import re

import requests

from biofilter.core.links import INSTAGRAM, TIKTOK, parse_profile_url
from biofilter.models import Profile

API_URL = "https://api.search.brave.com/res/v1/web/search"
SITES = {INSTAGRAM: "instagram.com", TIKTOK: "tiktok.com"}
PAGE_SIZE = 20  # Brave's max per request

# "Jenni | UGC | Digital Marketing (@ugcbyjennikonen) • Instagram photos and videos"
_TITLE_NAME = re.compile(r"^(?P<name>.*?)\s*\(@[^)]+\)")
_TAGS = re.compile(r"<[^>]+>")


def _clean(text: str) -> str:
    return html.unescape(_TAGS.sub("", text or "")).strip()


def profile_from_result(result: dict, query: str) -> Profile | None:
    parsed = parse_profile_url(result.get("url", ""))
    if not parsed:
        return None
    platform, username = parsed
    title = _clean(result.get("title", ""))
    m = _TITLE_NAME.match(title)
    return Profile(
        platform=platform,
        username=username,
        name=m.group("name").strip() if m else "",
        bio=_clean(result.get("description", "")),
        source="brave",
        query=query,
    )


class BraveSearch:
    name = "brave"

    def __init__(self, api_key: str, platforms: list[str], pages: int = 1, session: requests.Session | None = None):
        self.api_key = api_key
        self.platforms = platforms
        self.pages = pages
        self.session = session or requests.Session()

    def search(self, query: str) -> list[Profile]:
        out: list[Profile] = []
        for platform in self.platforms:
            for page in range(self.pages):
                resp = self.session.get(
                    API_URL,
                    params={"q": f"site:{SITES[platform]} {query}", "count": PAGE_SIZE, "offset": page},
                    headers={"X-Subscription-Token": self.api_key, "Accept": "application/json"},
                    timeout=30,
                )
                resp.raise_for_status()
                results = resp.json().get("web", {}).get("results", [])
                for r in results:
                    p = profile_from_result(r, query)
                    if p and p.platform == platform:
                        out.append(p)
                if len(results) < PAGE_SIZE:
                    break
        return out
