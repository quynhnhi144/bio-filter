from datetime import datetime

import pytest

from biofilter.core.gender import FEMALE, MALE, UNKNOWN, first_name, guess_gender, keep
from biofilter.core.links import INSTAGRAM, TIKTOK
from biofilter.enrich.names import name_gender
from biofilter.models import Profile
from biofilter.run import execute
from biofilter.sources.fake import FakeSource
from biofilter.store import MemoryStore


def guess(username, name="", bio=""):
    return guess_gender(Profile(INSTAGRAM, username, name, bio), name_gender)


# --- real accounts from the 03-12-2026 run --------------------------------

@pytest.mark.parametrize("username, name, bio, label", [
    ("ellie.grace.creates", "Ellie | UGC Creator | Denver", "", FEMALE),
    ("megan_ugc", "Megan | UGC Creator & Coach", "Taught 17,000+ GenX women", FEMALE),
    ("ugcphotogirl", "Kate | UGC CREATOR & AMAZON INFLUENCER", "", FEMALE),
    ("charlotte.ugc", "", "", FEMALE),                         # name from username
    ("ugcbychrissy", "UGC creator | Skincare | Beauty", "", FEMALE),   # "ugc/by" glue stripped
    ("thereseravn.ugc", "", "", FEMALE),                       # name at the start of a token
    ("adamska_ugc", "Beauty UGC", "", UNKNOWN),                # not "Adam"
    ("ugcwithnyomi", "Nyomi | Dutch UGC Creator", "helping you land paid brand deals", UNKNOWN),
    ("joinpressbook", "Pressbook | Portfolio for UGC Creators", "", UNKNOWN),
])
def test_real_accounts(username, name, bio, label):
    assert guess(username, name, bio).label == label


# --- the signals ----------------------------------------------------------

def test_pronouns_win():
    assert guess("alex.ugc", "Alex | UGC", "she/her · Oslo").label == FEMALE
    assert guess("sam.ugc", "Sam", "UGC creator (he/him)").label == MALE


def test_a_male_first_name_alone_never_drops_an_account():
    g = guess("lars.ugc", "Lars | UGC", "UGC creator in Oslo")
    assert g.label == UNKNOWN and "tên Lars (nam)" in g.reasons


def test_male_name_plus_male_word_is_male():
    assert guess("lars.ugc", "Lars | UGC", "dad of two, UGC creator").label == MALE


def test_girl_dad_is_male_boy_mom_is_female():
    assert guess("x.ugc", "", "UGC creator · girl dad").label == MALE
    assert guess("y.ugc", "", "UGC creator · boy mom").label == FEMALE


def test_nordic_words_and_emoji():
    assert guess("a.ugc", "", "UGC · äiti · Helsinki").label == FEMALE
    assert guess("b.ugc", "", "UGC creator 👩‍💻").label == FEMALE


def test_so_far_is_not_danish_father():
    assert guess("c.ugc", "", "UGC creator, 40 brands so far").label == UNKNOWN


def test_reasons_are_listed():
    assert guess("mia.ugc", "Mia | UGC mom").reasons == ["mom", "tên Mia"]


def test_first_name_skips_non_names():
    assert first_name(Profile(INSTAGRAM, "x", "UGC Creator | Anna")) == "anna"
    assert first_name(Profile(TIKTOK, "charlotte.ugc")) == "charlotte"


def test_keep_modes():
    f, m, u = (guess("a", "Anna"), guess("b", "", "he/him"), guess("c"))
    assert [keep(g, "not_male") for g in (f, m, u)] == [True, False, True]
    assert [keep(g, "female") for g in (f, m, u)] == [True, False, False]
    assert [keep(g, "off") for g in (f, m, u)] == [True, True, True]


# --- pipeline -------------------------------------------------------------

def test_pipeline_drops_men_keeps_women_and_unknown():
    profiles = [
        Profile(INSTAGRAM, "anna.ugc", "Anna | UGC"),
        Profile(INSTAGRAM, "dan.ugc", "Dan | UGC", "dad · UGC creator"),
        Profile(TIKTOK, "studio.ugc", "UGC Studio"),
    ]
    store = MemoryStore()
    s = execute(store=store, match_keywords=["UGC"], all_queries=["q"], queries_per_run=1,
                search_sources=[FakeSource(profiles)], apify=None, graph=None,
                now=datetime(2026, 12, 5, 9, 0), gender_mode="not_male", name_gender=name_gender)
    assert {p.username: p.gender for p, _ in s.matched} == {"anna.ugc": FEMALE, "studio.ugc": UNKNOWN}
    assert s.dropped_gender == 1
    assert "https://www.instagram.com/dan.ugc/" in store.seen  # judged, so not re-checked
