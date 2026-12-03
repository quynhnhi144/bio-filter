"""Brave Search API — `site:instagram.com <phrase>` style queries.

Only sees profiles Brave has indexed, and the snippet may be an old bio; IG profiles
get a fresh bio from the Graph API afterwards when that is configured.
Pricing: $5 credit/month (~1,000 requests), card required → capped by BRAVE_MONTHLY_CAP.
"""

import requests

from biofilter.models import Profile
from biofilter.sources.serp import MeteredSource, profile_from_serp, site_query

API_URL = "https://api.search.brave.com/res/v1/web/search"
PAGE_SIZE = 20  # Brave's max per request


def profile_from_result(result: dict, query: str) -> Profile | None:
    return profile_from_serp(result.get("url", ""), result.get("title", ""),
                             result.get("description", ""), query, "brave")


class BraveSearch(MeteredSource):
    name = "brave"

    def __init__(self, api_key: str, platforms: list[str], pages: int = 1,
                 monthly_cap: int | None = None, session: requests.Session | None = None):
        super().__init__(monthly_cap, session)
        self.api_key = api_key
        self.platforms = platforms
        self.pages = pages

    def search(self, query: str) -> list[Profile]:
        out: list[Profile] = []
        for platform in self.platforms:
            for page in range(self.pages):
                resp = self._get(
                    API_URL,
                    params={"q": site_query(platform, query), "count": PAGE_SIZE, "offset": page},
                    headers={"X-Subscription-Token": self.api_key, "Accept": "application/json"},
                )
                if resp is None:
                    return out
                if not self._ok(resp, f"{platform} '{query}'"):
                    if self.exhausted:
                        return out
                    break
                results = resp.json().get("web", {}).get("results", [])
                for r in results:
                    p = profile_from_result(r, query)
                    if p and p.platform == platform:
                        out.append(p)
                if len(results) < PAGE_SIZE:
                    break
        return out
