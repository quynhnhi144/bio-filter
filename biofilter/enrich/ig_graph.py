"""Instagram Graph API — Business Discovery, through the user's own Creator account.

Official and free, but only for Business/Creator targets: personal and age-gated
accounts come back as an error, and we just keep what the search source gave us.
"""

from datetime import datetime, timezone

import requests

from biofilter.models import Profile

# Graph API throttling codes — stop enriching for this run, don't hammer it.
_RATE_LIMIT_CODES = {4, 17, 32, 613}
# Token dead (190, 102) or missing the permission (10): every later call would fail too.
_TOKEN_CODES = {10, 102, 190}
REQUIRED_SCOPES = ("instagram_basic", "instagram_manage_insights", "pages_read_engagement")
WARN_DAYS = 14
FIX = "tạo token mới theo docs/setup.md (Người dùng hệ thống, thời hạn: Không bao giờ)"


class RateLimited(Exception):
    pass


class TokenError(Exception):
    """The token can't be used any more: expired, revoked or lacking permissions."""


def _when(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%d-%m-%Y")


class InstagramGraph:
    def __init__(self, token: str, ig_user_id: str, version: str = "v25.0", session: requests.Session | None = None):
        self.token = token
        self.base = f"https://graph.facebook.com/{version}"
        self.url = f"{self.base}/{ig_user_id}"
        self.session = session or requests.Session()

    def check(self, now: datetime | None = None) -> tuple[bool, list[str]]:
        """Ask Meta about our own token before using it: (usable, warnings).

        Unusable = invalid/expired; warnings also for expiry within WARN_DAYS and
        missing permissions. A failed check itself never blocks the run."""
        now_ts = int((now or datetime.now(timezone.utc)).timestamp())
        try:
            resp = self.session.get(f"{self.base}/debug_token",
                                    params={"input_token": self.token, "access_token": self.token}, timeout=30)
            body = resp.json()
        except (requests.RequestException, ValueError) as e:
            return True, [f"không kiểm tra được token Graph API ({type(e).__name__}), vẫn thử dùng"]
        if err := body.get("error"):
            if err.get("code") in _TOKEN_CODES:
                return False, [f"token Graph API không dùng được ({err.get('message', '')}), {FIX}"]
            return True, [f"không kiểm tra được token Graph API ({err.get('message', '')}), vẫn thử dùng"]

        data = body.get("data") or {}
        if not data.get("is_valid", False):
            msg = (data.get("error") or {}).get("message", "không còn hiệu lực")
            return False, [f"token Graph API hết hạn hoặc bị thu hồi ({msg}), {FIX}"]
        warnings = []
        for key, label in (("expires_at", "hết hạn"), ("data_access_expires_at", "hết quyền đọc dữ liệu")):
            ts = data.get(key) or 0   # 0 = never
            if ts and ts <= now_ts:
                return False, [f"token Graph API đã {label} từ {_when(ts)}, {FIX}"]
            if ts and ts - now_ts <= WARN_DAYS * 86400:
                warnings.append(f"token Graph API sẽ {label} ngày {_when(ts)} "
                                f"(còn {(ts - now_ts) // 86400} ngày), {FIX}")
        scopes = set(data.get("scopes") or [])
        if scopes and (missing := [s for s in REQUIRED_SCOPES if s not in scopes]):
            warnings.append(f"token Graph API thiếu quyền {', '.join(missing)}, {FIX}")
        return True, warnings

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
            if code in _TOKEN_CODES:
                raise TokenError(f"token Graph API không dùng được (lỗi #{code}), {FIX}")
            return None  # personal / age-gated / unknown account: keep the search data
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
