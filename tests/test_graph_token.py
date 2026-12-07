from datetime import datetime, timezone

from biofilter.core.links import INSTAGRAM
from biofilter.enrich.ig_graph import InstagramGraph, TokenError
from biofilter.models import Profile
from biofilter.run import execute, report
from biofilter.sources.fake import FakeSource
from biofilter.store import MemoryStore

NOW = datetime(2026, 12, 7, tzinfo=timezone.utc)
DAY = 86400
ALL_SCOPES = ["instagram_basic", "instagram_manage_insights", "pages_read_engagement"]


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status_code, self.text = body, status, str(body)

    def json(self):
        return self.body


class Session:
    def __init__(self, debug, lookup=None):
        self.debug, self.lookup = debug, lookup

    def get(self, url, params=None, timeout=None):
        return self.debug if url.endswith("/debug_token") else self.lookup


def graph(debug, lookup=None):
    return InstagramGraph("tok", "1784", session=Session(Resp(debug), lookup))


def valid(**extra):
    return {"data": {"is_valid": True, "expires_at": 0, "data_access_expires_at": 0, "scopes": ALL_SCOPES, **extra}}


def test_never_expiring_token_is_quiet():
    assert graph(valid()).check(NOW) == (True, [])


def test_warns_two_weeks_before_expiry():
    ok, w = graph(valid(expires_at=int(NOW.timestamp()) + 5 * DAY)).check(NOW)
    assert ok and "12-12-2026" in w[0] and "còn 5 ngày" in w[0]


def test_far_expiry_is_quiet():
    assert graph(valid(expires_at=int(NOW.timestamp()) + 50 * DAY)).check(NOW) == (True, [])


def test_expired_or_revoked_token_is_unusable():
    assert graph(valid(expires_at=int(NOW.timestamp()) - DAY)).check(NOW)[0] is False
    ok, w = graph({"data": {"is_valid": False, "error": {"message": "Session has expired"}}}).check(NOW)
    assert not ok and "Session has expired" in w[0]
    ok, w = graph({"error": {"code": 190, "message": "Invalid OAuth access token"}}).check(NOW)
    assert not ok and "Invalid OAuth" in w[0]


def test_missing_permission_warns():
    ok, w = graph(valid(scopes=["instagram_basic", "pages_read_engagement"])).check(NOW)
    assert ok and "instagram_manage_insights" in w[0]


def test_lookup_permission_error_raises_token_error():
    g = graph(valid(), Resp({"error": {"code": 10, "message": "no permission"}}, 400))
    try:
        g.lookup("someone")
    except TokenError as e:
        assert "#10" in str(e)
    else:
        raise AssertionError("expected TokenError")
    # an unreadable (personal) account is just skipped
    assert graph(valid(), Resp({"error": {"code": 110}}, 400)).lookup("someone") is None


def run_with(g):
    p = Profile(INSTAGRAM, "quiet.creator", "Q", "UGC creator")
    return execute(store=MemoryStore(), match_keywords=["ugc"], all_queries=["UGC"], queries_per_run=1,
                   search_sources=[FakeSource([p])], apify=None, graph=g, now=datetime(2026, 12, 7, 9))


def test_dead_token_skips_graph_and_report_shows_warning():
    class Dead:
        def check(self, now):
            return False, ["token Graph API hết hạn"]

        def enrich(self, p):
            raise AssertionError("must not be called")

    s = run_with(Dead())
    assert s.warnings == ["token Graph API hết hạn"] and len(s.matched) == 1
    text = report(s, "https://sheet")
    assert text.index("⚠️ token Graph API hết hạn") < text.index("Từ khoá đã chạy")


def test_token_error_during_run_becomes_warning():
    class Revoked:
        def check(self, now):
            return True, []

        def enrich(self, p):
            raise TokenError("token Graph API không dùng được (lỗi #190)")

    s = run_with(Revoked())
    assert s.warnings == ["token Graph API không dùng được (lỗi #190)"]
