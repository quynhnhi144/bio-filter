from datetime import date

from biofilter.core.links import INSTAGRAM, TIKTOK
from biofilter.sources.apify import ActorSpec, ApifySource, Usage, fill_template, profile_from_item
from biofilter.sources.brave import profile_from_result


def test_brave_result_to_profile():
    p = profile_from_result({
        "url": "https://www.instagram.com/ugcbyjennikonen/",
        "title": "Jenni | UGC | Digital Marketing Solutions (@ugcbyjennikonen) &bull; Instagram photos and videos",
        "description": "411 Followers - <strong>UGC</strong> creator &amp; marketer",
    }, "UGC creator")
    assert (p.platform, p.username, p.name) == (INSTAGRAM, "ugcbyjennikonen", "Jenni | UGC | Digital Marketing Solutions")
    assert p.bio == "411 Followers - UGC creator & marketer"
    assert (p.source, p.query) == ("brave", "UGC creator")


def test_brave_non_profile_result_dropped():
    assert profile_from_result({"url": "https://www.instagram.com/p/abc/", "title": "x"}, "q") is None


def test_fill_template():
    t = {"queries": ["{query}"], "maxResults": "{limit}", "note": "find {query}", "flag": True}
    assert fill_template(t, "UGC food", 13) == {"queries": ["UGC food"], "maxResults": 13, "note": "find UGC food", "flag": True}


def test_apify_user_shaped_item():
    p = profile_from_item({"username": "mia.creates", "fullName": "Mia", "biography": "UGC creator",
                           "externalUrl": "https://mia.carrd.co"}, INSTAGRAM, "q")
    assert (p.username, p.name, p.bio, p.bio_link) == ("mia.creates", "Mia", "UGC creator", "https://mia.carrd.co")


def test_apify_tiktok_video_shaped_item():
    p = profile_from_item({"authorMeta": {"name": "silje.h.olesen_ugc", "nickName": "Silje",
                                          "signature": "UGC portfølge", "bioLink": {"link": "https://x.y"}}},
                          TIKTOK, "q")
    assert (p.username, p.name, p.bio, p.bio_link) == ("silje.h.olesen_ugc", "Silje", "UGC portfølge", "https://x.y")


def test_apify_item_without_username_dropped():
    assert profile_from_item({"fullName": "nobody"}, INSTAGRAM, "q") is None


class FakeApify:
    def __init__(self, used, cycle_end, cost_per_call=0.01):
        self.used, self.cycle_end, self.cost = used, cycle_end, cost_per_call
        self.calls = []

    def usage(self):
        return Usage(self.used, self.cycle_end)

    def run_actor(self, actor_id, run_input, max_items, max_charge_usd):
        self.calls.append((actor_id, run_input, max_items, max_charge_usd))
        self.used += self.cost
        return [{"username": f"user{len(self.calls)}", "biography": "UGC"}]


IG = ActorSpec(INSTAGRAM, "x~ig", {"q": "{query}", "n": "{limit}"}, 5.4)


def test_apify_source_respects_daily_allowance_and_caps_each_call():
    client = FakeApify(used=1.5, cycle_end=date(2026, 11, 10))
    src = ApifySource(client, [IG], cycle_cap_usd=4.5, queries_per_run=2)
    res = src.collect(["UGC food", "UGC travel", "UGC tech"], date(2026, 11, 1), spent_today_usd=0.0)
    # $0.30 today → 2 calls of 27 items, each capped at $0.15
    assert [(c[1]["q"], c[2]) for c in client.calls] == [("UGC food", 27), ("UGC travel", 27)]
    assert all(abs(c[3] - 0.15) < 1e-9 for c in client.calls)
    assert len(res.profiles) == 2 and abs(res.spent_usd - 0.02) < 1e-9


def test_apify_source_skips_when_budget_used_up():
    client = FakeApify(used=4.5, cycle_end=date(2026, 11, 10))
    res = ApifySource(client, [IG], 4.5, 2).collect(["q"], date(2026, 11, 1), 0.0)
    assert client.calls == [] and res.profiles == [] and "bỏ qua" in res.note
