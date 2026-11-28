"""Instagram Graph API — Business Discovery, through the user's own Creator account.

Official and free, but only for Business/Creator targets: personal and age-gated
accounts come back as an error, and we just keep what the search source gave us.
"""

import requests

from biofilter.models import Profile

# Graph API throttling codes — stop enriching for this run, don't hammer it.
_RATE_LIMIT_CODES = {4, 17, 32, 613}


class RateLimited(Exception):
    pass


class InstagramGraph:
    def __init__(self, token: str, ig_user_id: str, version: str = "v25.0", session: requests.Session | None = None):
        self.token = token
        self.url = f"https://graph.facebook.com/{version}/{ig_user_id}"
        self.session = session or requests.Session()

    def lookup(self, username: str) -> dict | None:
        fields = f"business_discovery.username({username}){{username,name,biography,website}}"
        resp = self.session.get(self.url, params={"fields": fields, "access_token": self.token}, timeout=30)
        if resp.status_code >= 400:
            try:
                code = (resp.json().get("error") or {}).get("code")
            except ValueError:
                code = None
            if code in _RATE_LIMIT_CODES:
                raise RateLimited(resp.text)
            if code == 190:  # token expired/invalid — every later call would fail too
                raise RuntimeError("190: token hết hạn hoặc không hợp lệ, làm lại bước 5.5 trong docs/setup.md")
            return None
        return resp.json().get("business_discovery")

    def enrich(self, profile: Profile) -> bool:
        data = self.lookup(profile.username)
        if not data:
            return False
        profile.name = data.get("name") or profile.name
        profile.bio = data.get("biography") or profile.bio
        profile.bio_link = data.get("website") or profile.bio_link
        profile.enriched = True
        return True
