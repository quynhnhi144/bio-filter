from datetime import date

import pytest

from biofilter.core.budget import daily_allowance, items_affordable, plan_calls
from biofilter.core.links import INSTAGRAM, TIKTOK, parse_profile_url, profile_url
from biofilter.core.match import matched_fields
from biofilter.core.queries import QueryStats, load_queries, pick_queries, record_run
from biofilter.models import Profile


# --- links ---------------------------------------------------------------

@pytest.mark.parametrize("url, expected", [
    ("https://www.instagram.com/ugcbyjennikonen/", (INSTAGRAM, "ugcbyjennikonen")),
    ("https://instagram.com/UGCbyJenniKonen?hl=en", (INSTAGRAM, "ugcbyjennikonen")),
    ("https://www.instagram.com/mia.creates/reel/C1x2y3/", (INSTAGRAM, "mia.creates")),
    ("https://www.instagram.com/p/C1x2y3/", None),
    ("https://www.instagram.com/explore/tags/ugc/", None),
    ("https://www.tiktok.com/@silje.h.olesen_ugc", (TIKTOK, "silje.h.olesen_ugc")),
    ("https://www.tiktok.com/@Silje.H.Olesen_UGC/video/123", (TIKTOK, "silje.h.olesen_ugc")),
    ("https://www.tiktok.com/%40silje.h.olesen_ugc", (TIKTOK, "silje.h.olesen_ugc")),
    ("https://www.tiktok.com/tag/ugc", None),
    ("https://linktr.ee/jennikonen.ugc", None),
    ("not a url", None),
])
def test_parse_profile_url(url, expected):
    assert parse_profile_url(url) == expected


def test_profile_url_is_canonical_dedup_key():
    assert profile_url(INSTAGRAM, "@UGCbyJenniKonen") == "https://www.instagram.com/ugcbyjennikonen/"
    assert profile_url(TIKTOK, "Silje.H.Olesen_UGC") == "https://www.tiktok.com/@silje.h.olesen_ugc"


# --- match (the two screenshots from the brief) --------------------------

def test_match_instagram_screenshot():
    p = Profile(INSTAGRAM, "ugcbyjennikonen", "Jenni | UGC | Digital Marketing Solutions",
                "Creating content around the World", "linktr.ee/jennikonen.ugc")
    assert matched_fields(p, ["UGC"]) == ["name", "username", "bio_link"]


def test_match_tiktok_screenshot_is_case_insensitive():
    p = Profile(TIKTOK, "silje.h.olesen_ugc", "silje.h.olesen_UGC", "velkommen til mit UGC portfølge")
    assert matched_fields(p, ["ugc"]) == ["name", "username", "bio"]


def test_no_match_and_blank_keywords_ignored():
    p = Profile(INSTAGRAM, "travelwithanna", "Anna", "Travel diaries")
    assert matched_fields(p, ["UGC", "  "]) == []


# --- budget --------------------------------------------------------------

def test_allowance_spreads_balance_over_days_left():
    # $4.50 cap, $1.50 used, 10 days left incl. today → $0.30/day
    assert daily_allowance(4.5, 1.5, 0.0, date(2026, 11, 1), date(2026, 11, 10)) == pytest.approx(0.30)


def test_second_run_same_day_only_gets_the_rest_of_todays_share():
    # morning balance $3.00 over 10 days = $0.30; already spent $0.20 today
    assert daily_allowance(4.5, 1.7, 0.2, date(2026, 11, 1), date(2026, 11, 10)) == pytest.approx(0.10)


def test_allowance_never_negative_or_above_cap():
    assert daily_allowance(4.5, 5.0, 0.0, date(2026, 11, 1), date(2026, 11, 10)) == 0.0
    assert daily_allowance(4.5, 4.4, 0.0, date(2026, 11, 10), date(2026, 11, 10)) == pytest.approx(0.1)


def test_last_day_and_past_cycle_end_get_everything_left():
    assert daily_allowance(4.5, 4.0, 0.0, date(2026, 11, 12), date(2026, 11, 10)) == pytest.approx(0.5)


def test_items_and_call_planning():
    assert items_affordable(0.15, 5.4) == 27
    assert items_affordable(0.15, 0) == 0
    assert plan_calls(0.15, 5.4, wanted_calls=2, min_items=10) == (2, 13)
    assert plan_calls(0.08, 5.4, wanted_calls=2, min_items=10) == (1, 14)   # can't afford 2×10
    assert plan_calls(0.04, 5.4, wanted_calls=2, min_items=10) == (0, 0)


# --- query rotation ------------------------------------------------------

def test_load_queries_skips_comments_blank_and_duplicates():
    assert load_queries("# c\nUGC creator\n\nugc creator\nUGC food\n") == ["UGC creator", "UGC food"]


def test_never_run_first_then_least_recent():
    today = date(2026, 11, 20)
    stats = {
        "a": QueryStats(runs=3, new_hits=9, last_run=date(2026, 11, 19)),
        "b": QueryStats(runs=3, new_hits=1, last_run=date(2026, 11, 10)),
    }
    assert pick_queries(["a", "b", "c"], stats, today, limit=3) == ["c", "b", "a"]


def test_dry_queries_rest_then_come_back():
    stats = {"dry": QueryStats(runs=5, zero_streak=3, last_run=date(2026, 11, 15))}
    assert pick_queries(["dry", "x"], stats, date(2026, 11, 20), limit=5) == ["x"]
    assert pick_queries(["dry", "x"], stats, date(2026, 12, 5), limit=5) == ["x", "dry"]


def test_record_run_tracks_streak():
    d = date(2026, 11, 20)
    s = record_run(None, 0, d)
    s = record_run(s, 0, d)
    assert (s.runs, s.zero_streak) == (2, 2)
    s = record_run(s, 4, d)
    assert (s.runs, s.new_hits, s.zero_streak, s.last_run) == (3, 4, 0, d)
