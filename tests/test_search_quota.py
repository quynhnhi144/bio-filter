from datetime import datetime

import pytest

from biofilter.core.links import INSTAGRAM, TIKTOK
from biofilter.run import execute
from biofilter.sources.brave import BraveSearch
from biofilter.sources.searlo import SearloSearch, profile_from_result
from biofilter.sources.serp import profile_bio, unwrap_redirect
from biofilter.store import MemoryStore


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("biofilter.sources.serp.time.sleep", lambda s: None)


class Resp:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body or {}, headers or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class Session:
    """Replays `responses` in order (last one repeats) and records every call."""

    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(params)
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


def brave_body(*urls):
    return {"web": {"results": [{"url": u, "title": "", "description": "UGC"} for u in urls]}}


def searlo_body(*urls):
    return {"organic": [{"link": u, "title": "", "snippet": "UGC"} for u in urls]}


# --- parsing -------------------------------------------------------------

def test_unwrap_google_redirect():
    assert unwrap_redirect("https://www.google.com/goto?url=https://www.tiktok.com/@abc") == "https://www.tiktok.com/@abc"
    assert unwrap_redirect("https://www.google.com/url?q=https://www.instagram.com/abc/&sa=U") == "https://www.instagram.com/abc/"
    assert unwrap_redirect("https://www.instagram.com/abc/") == "https://www.instagram.com/abc/"


def test_searlo_result_to_profile():
    p = profile_from_result({
        "link": "https://www.tiktok.com/@silje.h.olesen_ugc",
        "title": "silje.h.olesen_UGC (@silje.h.olesen_ugc) | TikTok",
        "snippet": "velkommen til mit UGC portfølge",
    }, "UGC Denmark")
    assert (p.platform, p.username, p.name, p.bio, p.source) == (
        TIKTOK, "silje.h.olesen_ugc", "silje.h.olesen_UGC", "velkommen til mit UGC portfølge", "searlo")


def test_instagram_query_excludes_post_urls():
    session = Session(Resp(body=searlo_body()))
    SearloSearch("k", [INSTAGRAM], session=session).search("UGC creator")
    assert session.calls[0]["q"] == "site:instagram.com -inurl:p -inurl:reel -inurl:reels -inurl:explore UGC creator"


def test_post_result_yields_its_author_without_bio():
    # Shape of a real Searlo result (2026-12-03)
    p = profile_from_result({
        "link": "https://www.instagram.com/reel/DTSILs9DFwb/",
        "title": "WHAT IS A UGC-CREATOR? Well this short video ...",
        "snippet": "Jan 9, 2026 ... It's all about creating authentic content ...",
        "description": "WHAT IS A UGC-CREATOR? ... feel free to send me an email 💌\n\n"
                       "#ugcdanmark #ugccreator - @thereseravn.ugc on January 9, 2026",
    }, "UGC creator")
    assert (p.platform, p.username, p.name, p.bio) == (INSTAGRAM, "thereseravn.ugc", "", "")


def test_post_author_is_last_attribution_not_a_mention():
    p = profile_from_result({
        "link": "https://www.instagram.com/reel/DcTCkZ8M_G1/",
        "description": "features my friend @_themediagirl who explains it - @salemkinging on August 21, 2026",
    }, "q")
    assert p.username == "salemkinging"


def test_post_without_author_or_help_page_dropped():
    assert profile_from_result({"link": "https://www.instagram.com/p/CuXCRaVuIhd/", "description": "What is UGC?"}, "q") is None
    assert profile_from_result({"link": "https://help.instagram.com/3514581701914650/"}, "q") is None


def test_username_only_accounts_stay_unseen_unless_matched():
    from biofilter.models import Profile
    from biofilter.sources.fake import FakeSource
    store = MemoryStore()
    unknown = Profile(INSTAGRAM, "salemkinging")          # post author, bio unknown
    by_name = Profile(INSTAGRAM, "thereseravn.ugc")       # post author, username matches
    run_ = execute(store=store, match_keywords=["UGC"], all_queries=["a"], queries_per_run=1,
                   search_sources=[FakeSource([unknown, by_name])], apify=None, graph=None,
                   now=datetime(2026, 12, 1, 9, 0))
    assert [p.username for p, _ in run_.matched] == ["thereseravn.ugc"]
    assert set(store.seen) == {"https://www.instagram.com/thereseravn.ugc/"}


# --- quota ---------------------------------------------------------------

def test_brave_stops_at_allowance():
    session = Session(Resp(body=brave_body("https://www.instagram.com/a/")))
    src = BraveSearch("k", [INSTAGRAM, TIKTOK], monthly_cap=900, session=session)
    src.allowance = 3
    src.search("q1")          # 2 requests (IG + TikTok)
    src.search("q2")          # 1 more, then refused
    assert len(session.calls) == 3 and src.requests == 3
    assert src.exhausted and "900" in src.stop_reason


def test_searlo_out_of_credits_is_not_counted():
    session = Session(Resp(body=searlo_body("https://www.instagram.com/a/")), Resp(status=402))
    src = SearloSearch("k", [INSTAGRAM, TIKTOK], session=session)
    found = src.search("q")
    assert [p.username for p in found] == ["a"]
    assert src.requests == 1 and src.exhausted and "credit" in src.stop_reason


def test_searlo_sends_site_query_and_limit():
    session = Session(Resp(body=searlo_body()))
    SearloSearch("k", [TIKTOK], session=session).search("UGC food")
    assert session.calls == [{"q": "site:tiktok.com -inurl:video -inurl:photo UGC food", "limit": 10, "page": 1}]


def test_rate_limit_retried():
    session = Session(Resp(status=429, headers={"Retry-After": "1"}), Resp(body=brave_body("https://www.instagram.com/b/")))
    found = BraveSearch("k", [INSTAGRAM], session=session).search("q")
    assert [p.username for p in found] == ["b"] and len(session.calls) == 2


def test_persistent_429_keeps_other_results_and_is_not_counted():
    session = Session(Resp(body=searlo_body("https://www.instagram.com/a/")), Resp(status=429))
    src = SearloSearch("k", [INSTAGRAM, TIKTOK], session=session)
    found = src.search("q")
    assert [p.username for p in found] == ["a"]          # IG half survives
    assert len(session.calls) == 1 + 1 + src.max_retries  # IG, TikTok + retries
    assert src.requests == 1 and src.errors == ["tiktok 'q': HTTP 429"] and not src.exhausted


def test_bad_key_stops_the_source():
    src = SearloSearch("k", [INSTAGRAM, TIKTOK], session=Session(Resp(status=401)))
    assert src.search("q") == [] and src.exhausted and "401" in src.stop_reason


# --- bio = the account's bio, never a post caption or page boilerplate ----

def test_tiktok_video_result_gives_username_only():
    # Shape of a real Searlo result (2026-12-03)
    p = profile_from_result({
        "link": "https://www.tiktok.com/@niki.ugc/video/7412345678901234567",
        "title": "100K UGC PORTFOLIO | TikTok",
        "description": "30K likes, 371 comments. “100K UGC PORTFOLIO |”",
    }, "UGC portfolio")
    assert (p.platform, p.username, p.name, p.bio) == (TIKTOK, "niki.ugc", "", "")


def test_instagram_bio_taken_from_snippet_when_description_is_boilerplate():
    # Shape of a real Searlo IG profile result (2026-12-03)
    p = profile_from_result({
        "link": "https://www.instagram.com/juliaphillipscreative/",
        "title": "Julia Phillips | UGC Creator (@juliaphillipscreative) - Instagram",
        "snippet": "13929 followers · 511 following · 285 posts · @juliaphillipscreative: “Rebuilding my life”",
        "description": "13K Followers, 511 Following, 285 Posts - See Instagram photos and videos from "
                       "Julia Phillips | UGC Creator (@juliaphillipscreative)",
    }, "q")
    assert (p.name, p.bio) == ("Julia Phillips | UGC Creator", "Rebuilding my life")


@pytest.mark.parametrize("text, bio", [
    ("3,094 Followers, 3 Following, 101 Posts - See Instagram photos and videos from Pressbook (@joinpressbook)", ""),
    ("13929 followers · 511 following · 285 posts · @juliaphillipscreative: “Rebuilding my life | UGC creator”",
     "Rebuilding my life | UGC creator"),
    ("Silje (@silje.h.olesen_ugc) on TikTok | 825 Likes. 104 Followers. velkommen til mit UGC portfølge."
     "Watch the latest video from Silje (@silje.h.olesen_ugc).", "velkommen til mit UGC portfølge"),
    ("UGC creator based in Oslo 🇳🇴", "UGC creator based in Oslo 🇳🇴"),
])
def test_profile_bio_strips_boilerplate(text, bio):
    assert profile_bio(text) == bio


# --- pipeline keeps the monthly count across runs -------------------------

def run(store, src, day):
    return execute(store=store, match_keywords=["UGC"], all_queries=["a", "b", "c"], queries_per_run=3,
                   search_sources=[src], apify=None, graph=None, now=datetime(2026, 12, day, 9, 0))


def fresh_brave():
    return BraveSearch("k", [INSTAGRAM, TIKTOK], monthly_cap=8,
                       session=Session(Resp(body=brave_body("https://www.instagram.com/x/"))))


def test_monthly_cap_carries_over_runs_then_skips():
    store = MemoryStore()
    s1 = run(store, fresh_brave(), 1)          # 3 queries × 2 platforms = 6
    assert store.requests_used("brave", "2026-12") == 6 and s1.quota["brave"] == (6, 8)

    s2 = run(store, fresh_brave(), 2)          # only 2 left
    assert store.requests_used("brave", "2026-12") == 8
    assert any("dừng sớm" in n for n in s2.notes)

    s3 = run(store, fresh_brave(), 3)          # nothing left → not called at all
    assert s3.raw == {} and any("hết 8 lượt" in n for n in s3.notes)


def test_new_month_resets_the_count():
    store = MemoryStore()
    store.add_requests("brave", "2026-11", 8)
    run(store, fresh_brave(), 1)
    assert store.requests_used("brave", "2026-12") == 6


# --- localised boilerplate (real Searlo results, 06-12-2026) ----------------

@pytest.mark.parametrize("text, bio", [
    ("6.7K+ followers · 870 following · 252 posts · @nada.ugc: “✨curly German & English UGC Creator",
     "✨curly German & English UGC Creator"),
    ("Oct 26, 2026 ... 528 followers · 508 following · 17 posts · @cianna.annica: “UGC Creator Hearing aid wearer",
     "UGC Creator Hearing aid wearer"),
    ("3 days ago ... 844 followers · 7 posts · Lifestyle•Tech•SaaS •Beauty", "Lifestyle•Tech•SaaS •Beauty"),
    ("Nads | UGC Content Creator (@nadsaboutyou.ugc) bei TikTok |18.2K Likes.1419 Follower*innen.UGC Creator "
     "📩 nadine@josa-mgmt.com |📍 München.Schau dir die beliebte", "UGC Creator 📩 nadine@josa-mgmt.com |📍 München"),
    ("anna | UGC Creator (@annaramosugc) en TikTok |12.9M me gusta.182.8K seguidores.UGC Creator 🇬🇧 | 🇪🇸."
     "Echa un vistazo a los vídeos populares de anna", "UGC Creator 🇬🇧 | 🇪🇸"),
    ("Ksenia • UGC in Munich 🧸 (@ksenia.okolovych) у TikTok |Уподобайки: 52.9K.Слідкувачі: 624.💗 life, beauty",
     "💗 life, beauty"),
    ("UGC creator Germany | Ukraine (@an_life_intiktok_) в TikTok (тикток) |313.4K лайк.20.1K подписч.Обзоры "
     "товаров.Посмотрите популярные видео", "Обзоры товаров"),
    ("My UGC Journey | beginner | 📍Stockholm.Titta på UGC BY MARIEs populära videor: ”New skinca",
     "My UGC Journey | beginner | 📍Stockholm"),
    ('... UGC AI\'s popular videos: "Window seat view: No...". Join 43', ""),
])
def test_profile_bio_strips_localised_boilerplate(text, bio):
    assert profile_bio(text) == bio


def test_full_name_from_description_when_google_shortens_the_title():
    p = profile_from_result({
        "link": "https://www.instagram.com/helen.vltn/",
        "title": "Hamburg (@helen.vltn) - UGC Creatorin - Instagram",
        "snippet": "Helen | UGC Creatorin | Hamburg · @helen.vltn.",
        "description": "1,562 Followers, 974 Following, 340 Posts - See Instagram photos and videos from "
                       "Helen | UGC Creatorin |  Hamburg (@helen.vltn)",
    }, "q")
    assert (p.name, p.bio) == ("Helen | UGC Creatorin | Hamburg", "")
