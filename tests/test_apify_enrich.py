from datetime import date, datetime

from biofilter.core.links import INSTAGRAM, TIKTOK
from biofilter.models import Profile
from biofilter.run import execute
from biofilter.sources.apify import (IG_PROFILE_ACTOR, TIKTOK_PROFILE_ACTOR, ApifyEnricher, ProfileActor,
                                     Usage)
from biofilter.sources.fake import FakeSource
from biofilter.store import MemoryStore

# Shapes of real actor output (2026-12-06)
NADIA = {"username": "ugc.withnadia", "fullName": "Nadia | Conscious UGC Creator & Coach | Germany (Leipzig)",
         "biography": "I create content for eco/vegan & tech brands 🤳🏼\n💌 collabs@withnadia.com\n⤵️ FREE UGC Brand Finder",
         "externalUrl": "https://3ce9-collabs.systeme.io/ugcwithnadia", "businessEmail": None}
LUISA = {"authorMeta": {"name": "ugc.withluisa", "nickName": "Luisa ⭐️ | UGC Creator Germany",
                        "signature": "UGC Creator Germany \n📍 Frankfurt, Germany\n💌 mail@ugcwithluisa.com",
                        "bioLink": "https://ugcwithluisa.my.canva.site/"}}

ACTORS = [ProfileActor(INSTAGRAM, IG_PROFILE_ACTOR, 2.6), ProfileActor(TIKTOK, TIKTOK_PROFILE_ACTOR, 3.0)]


class FakeClient:
    def __init__(self, rows, used=0.0, cost_per_call=0.003):
        self.rows, self.used, self.cost_per_call = rows, used, cost_per_call
        self.calls = []

    def usage(self):
        return Usage(self.used, date(2027, 1, 4))

    def run_actor(self, actor_id, run_input, max_items, max_charge_usd):
        self.calls.append((actor_id, run_input, max_items, max_charge_usd))
        self.used += self.cost_per_call
        return self.rows[actor_id]


def test_real_profile_replaces_the_search_snippet():
    nadia = Profile(INSTAGRAM, "ugc.withnadia", "Germany (Leipzig)", "Because creating content is one thing.")
    luisa = Profile(TIKTOK, "ugc.withluisa", "Luisa", "UGC Creator Germany")
    client = FakeClient({IG_PROFILE_ACTOR: [NADIA], TIKTOK_PROFILE_ACTOR: [LUISA]})
    r = ApifyEnricher(client, ACTORS, 4.5).enrich([nadia, luisa], date(2026, 12, 6), 0.0)
    assert r.enriched == 2 and abs(r.spent_usd - 0.006) < 1e-9
    assert nadia.name.startswith("Nadia |") and "collabs@withnadia.com" in nadia.bio
    assert nadia.bio_link == "https://3ce9-collabs.systeme.io/ugcwithnadia" and nadia.enriched
    assert luisa.bio_link == "https://ugcwithluisa.my.canva.site/"
    ig_call = next(c for c in client.calls if c[0] == IG_PROFILE_ACTOR)
    assert ig_call[1] == {"usernames": ["ugc.withnadia"]} and ig_call[2] == 1


def test_budget_limits_how_many_profiles_are_read_in_priority_order():
    profiles = [Profile(INSTAGRAM, f"user{i}") for i in range(100)]
    enricher = ApifyEnricher(FakeClient({}), ACTORS, 4.5)
    picked = enricher.plan(profiles, allowance=0.05)          # (0.05 − 0.002) / 0.0026 ≈ 18
    assert [p.username for p in picked[INSTAGRAM]] == [f"user{i}" for i in range(18)]
    assert enricher.plan(profiles, allowance=0.001) == {}


def test_spent_cycle_means_no_calls():
    client = FakeClient({}, used=4.5)
    r = ApifyEnricher(client, ACTORS, 4.5).enrich([Profile(INSTAGRAM, "a")], date(2026, 12, 6), 0.0)
    assert r.enriched == 0 and client.calls == [] and "bỏ qua" in r.note


def test_pipeline_fills_email_and_portfolio_from_the_real_profile():
    store = MemoryStore()
    snippet = Profile(INSTAGRAM, "ugc.withnadia", "Germany (Leipzig)", "Because creating content is one thing.")
    client = FakeClient({IG_PROFILE_ACTOR: [NADIA], TIKTOK_PROFILE_ACTOR: []})
    s = execute(store=store, match_keywords=["UGC"], all_queries=["q"], queries_per_run=1,
                search_sources=[FakeSource([snippet])], apify=None, graph=None, now=datetime(2026, 12, 6, 9),
                apify_enricher=ApifyEnricher(client, ACTORS, 4.5))
    (p, _), = s.matched
    assert (p.email, p.bio_link, p.country) == ("collabs@withnadia.com", "https://3ce9-collabs.systeme.io/ugcwithnadia", "DE")
    assert s.apify_usd > 0 and store.usage[-1]["apify_usd"] == s.apify_usd


def test_minimum_charge_only_used_when_the_cycle_can_cover_it():
    from biofilter.sources.apify import ActorSpec, ApifySource
    tiktok = ActorSpec(TIKTOK, "clockworks~tiktok-scraper", {"searchQueries": ["{query}"]}, 3.7, min_charge_usd=0.5)
    ok = FakeClient({"clockworks~tiktok-scraper": [LUISA]}, used=1.0)
    r = ApifySource(ok, [tiktok], 4.5, 1).collect(["UGC Deutschland"], date(2026, 12, 6), 0.0)
    assert ok.calls[0][3] == 0.5 and ok.calls[0][2] >= 10 and len(r.profiles) == 1   # floor passed, maxItems bounds cost
    tight = FakeClient({"clockworks~tiktok-scraper": [LUISA]}, used=4.2)               # only $0.30 left
    r = ApifySource(tight, [tiktok], 4.5, 1).collect(["UGC Deutschland"], date(2026, 12, 6), 0.0)
    assert tight.calls == [] and r.profiles == []


def test_account_the_budget_did_not_reach_stays_unseen():
    store = MemoryStore()
    read = Profile(INSTAGRAM, "ugc.withnadia", "Germany (Leipzig)", "Because creating content is one thing.")
    unread = Profile(INSTAGRAM, "maybe.creator", "Maybe", "coffee & content")      # no "UGC" in the snippet
    client = FakeClient({IG_PROFILE_ACTOR: [NADIA], TIKTOK_PROFILE_ACTOR: []}, used=4.5 - 0.0049 * 30)
    enricher = ApifyEnricher(client, ACTORS, 4.5)
    enricher.plan = lambda profiles, allowance: {INSTAGRAM: [read]}   # budget for one profile only
    execute(store=store, match_keywords=["UGC"], all_queries=["q"], queries_per_run=1,
            search_sources=[FakeSource([read, unread])], apify=None, graph=None, now=datetime(2026, 12, 6, 9),
            apify_enricher=enricher)
    assert "https://www.instagram.com/ugc.withnadia/" in store.seen
    assert "https://www.instagram.com/maybe.creator/" not in store.seen


class _Resp:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data

    def raise_for_status(self):
        pass


class _DroppedConnection:
    """run-sync drops; the run itself finished on Apify's side."""
    def __init__(self, run):
        self.headers, self.run, self.gets = {}, run, []

    def post(self, *a, **kw):
        import requests
        raise requests.ConnectionError("Connection reset by peer")

    def get(self, url, **kw):
        self.gets.append(url)
        if url.endswith("/runs/last"):
            return _Resp({"data": self.run})
        return _Resp([{"username": "anna", "biography": "UGC creator"}])


def test_dropped_connection_takes_the_finished_runs_items():
    from datetime import datetime, timezone

    from biofilter.sources.apify import ApifyClient
    run = {"status": "SUCCEEDED", "startedAt": datetime.now(timezone.utc).isoformat(), "defaultDatasetId": "ds1"}
    client = ApifyClient("t", session=_DroppedConnection(run))
    assert client.run_actor("a~b", {}, 1, 0.1) == [{"username": "anna", "biography": "UGC creator"}]


def test_dropped_connection_with_no_new_run_still_fails():
    import pytest
    import requests

    from biofilter.sources.apify import ApifyClient
    old = {"status": "SUCCEEDED", "startedAt": "2026-01-01T00:00:00Z", "defaultDatasetId": "old"}
    client = ApifyClient("t", session=_DroppedConnection(old))
    with pytest.raises(requests.ConnectionError):
        client.run_actor("a~b", {}, 1, 0.1)
