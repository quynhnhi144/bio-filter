"""Searlo web search API (Google results) — https://searlo.tech/docs/search-web

1 credit per request; the 3,000 free credits are a ONE-TIME grant (no card, valid
1 year), so SEARLO_MONTHLY_CAP spreads them out. Out of credits → HTTP 402, not charged.
"""

import requests

from biofilter.models import Profile
from biofilter.sources.serp import MeteredSource, profile_from_serp, site_query

API_URL = "https://api.searlo.tech/api/v1/search/web"
PAGE_SIZE = 10  # Searlo's max `limit`


def profile_from_result(result: dict, query: str) -> Profile | None:
    # `description`: full TikTok bio / full post caption (with the "- @user on <date>"
    # author tail), but only boilerplate for IG profiles. `snippet`: Google's excerpt,
    # which is where an IG profile's bio shows up ("… posts · @user: “bio”").
    return profile_from_serp(result.get("link", ""), result.get("title", ""),
                             result.get("description", ""), query, "searlo",
                             alt_snippet=result.get("snippet", ""))


class SearloSearch(MeteredSource):
    name = "searlo"
    # Free accounts share a pool of 8 in-flight searches across ALL free users; when it's
    # full Searlo answers 429 FREE_POOL_BUSY "retry in 2s" (not charged). Be patient.
    min_interval = 1.0
    max_retries = 6

    def __init__(self, api_key: str, platforms: list[str], pages: int = 1,
                 monthly_cap: int | None = None, session: requests.Session | None = None):
        super().__init__(monthly_cap, session)
        self.api_key = api_key
        self.platforms = platforms
        self.pages = pages

    def search(self, query: str) -> list[Profile]:
        out: list[Profile] = []
        for platform in self.platforms:
            for page in range(1, self.pages + 1):
                resp = self._get(
                    API_URL,
                    params={"q": site_query(platform, query), "limit": PAGE_SIZE, "page": page},
                    headers={"x-api-key": self.api_key},
                )
                if resp is None:
                    return out
                if resp.status_code == 402:  # INSUFFICIENT_CREDITS — not charged
                    self.requests -= 1
                    self._stop("hết credit Searlo")
                    return out
                if resp.status_code == 400 and page > 1:  # PAGE_OUT_OF_RANGE — not charged
                    self.requests -= 1
                    break
                if not self._ok(resp, f"{platform} '{query}'"):
                    if self.exhausted:
                        return out
                    break
                results = resp.json().get("organic") or []
                for r in results:
                    p = profile_from_result(r, query)
                    if p and p.platform == platform:
                        out.append(p)
                if len(results) < PAGE_SIZE:
                    break
        return out
