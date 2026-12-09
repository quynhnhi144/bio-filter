from datetime import datetime

import pytest

from biofilter.core.contact import extract_email, extract_link
from biofilter.core.gender import FEMALE, MALE, UNKNOWN, guess_gender
from biofilter.core.links import INSTAGRAM, TIKTOK
from biofilter.core.locale import guess_locale
from biofilter.enrich.language import detect_language
from biofilter.enrich.names import name_gender
from biofilter.models import Profile
from biofilter.run import execute
from biofilter.sources.fake import FakeSource
from biofilter.store import MemoryStore
from biofilter.store.sheets import DAY_HEADER, day_row


def loc(bio="", name="", username="x.ugc", bio_link="", email=""):
    return guess_locale(Profile(INSTAGRAM, username, name, bio, bio_link, email=email), detect_language)


# --- e-mail & link --------------------------------------------------------

@pytest.mark.parametrize("text, email", [
    ("UGC creator 📩 anna.berg@gmail.com", "anna.berg@gmail.com"),
    ("collabs: anna [at] studio-anna [dot] de", "anna@studio-anna.de"),
    ("Kontakt: hej(at)silje.dk", "hej@silje.dk"),
    ("UGC creator | DM for collabs", ""),
    ("Boston UGC 💌elainegong04@gmail.com.Watch Elaine", "elainegong04@gmail.com"),
])
def test_extract_email(text, email):
    assert extract_email(text) == email


@pytest.mark.parametrize("text, link", [
    ("Portfolio 👉 linktr.ee/jennikonen.ugc", "linktr.ee/jennikonen.ugc"),
    ("see https://beacons.ai/anna.", "https://beacons.ai/anna"),
    ("www.annaberg.de | 🇩🇪", "www.annaberg.de"),
    ("mail anna@annaberg.de", ""),            # an e-mail's domain is not a bio link
    ("UGC creator, 40+ brands, 4.9 stars", ""),
])
def test_extract_link(text, link):
    assert extract_link(text) == link


# --- country --------------------------------------------------------------

@pytest.mark.parametrize("kw, country", [
    (dict(bio="UGC creator 🇩🇰 Copenhagen"), "DK"),
    (dict(bio="UGC Creator aus München"), "DE"),
    (dict(bio="UGC creator based in Stockholm"), "SE"),
    (dict(name="Lotte | UGC | Nederland"), "NL"),
    (dict(bio="UGC creator · Madrid"), "ES"),
    (dict(bio="Swiss UGC creator"), "CH"),
    (dict(bio="UGC creator", bio_link="https://anna-ugc.fi"), "FI"),
    (dict(bio="UGC creator", email="hej@silje.dk"), "DK"),
    (dict(bio="UGC creator", username="ugc.sverige"), "SE"),
    (dict(bio="Finnish | English\nThailand | SOON Finland 🇹🇭"), "FI"),   # target beats the other
])
def test_target_country(kw, country):
    g = loc(**kw)
    assert (g.country, g.target) == (country, True), g.reasons


@pytest.mark.parametrize("bio", ["UGC creator 🇺🇸", "UGC creator based in Los Angeles", "UGC creator | London",
                                 "UGC creator in Oslo, Norway"])
def test_other_country_is_not_target(bio):
    assert loc(bio).target is False


def test_nothing_known_is_kept_as_unknown():
    g = loc("UGC creator ✨")
    assert (g.country, g.language, g.target) == ("", "", None)


# --- language -------------------------------------------------------------

@pytest.mark.parametrize("bio, lang", [
    ("velkommen til mit UGC portfølge her poster jeg mit eget UGC content", "da"),
    ("Ich erstelle authentischen Content für Marken", "de"),
    ("Jag skapar innehåll för varumärken", "sv"),
    ("Teen sisältöä brändeille ja yrityksille", "fi"),
    ("Creadora de contenido UGC para marcas", "es"),
    ("Ik maak content voor merken en bedrijven", "nl"),
])
def test_target_language_alone_is_enough(bio, lang):
    g = loc(bio)
    assert (g.language, g.target) == (lang, True)


def test_local_line_in_a_mostly_english_bio():
    assert loc("UGC creator for beauty brands\nHer poster jeg mit eget UGC content til brands").language == "da"


def test_short_english_line_is_not_german():
    assert loc("Partnerships@ugcang.com Brand deals w/o the followers | UGC Creator Course").language in ("en", "")


def test_norwegian_is_not_danish():
    g = loc("jeg lager innhold for merkevarer og bedrifter")
    assert (g.language, g.target) == ("nb", False)


def test_english_bio_without_country_is_unknown():
    assert loc("UGC creator for beauty and skincare brands").target is None


# --- gender with country & local words ------------------------------------

def gender(bio="", name="", username="x.ugc", country=""):
    return guess_gender(Profile(INSTAGRAM, username, name, bio), name_gender, country).label


def test_name_is_read_the_local_way():
    assert gender(name="Janne | UGC", country="FI") == UNKNOWN   # male name in Finland: −1 only
    assert gender(name="Janne | UGC", country="DK") == FEMALE


@pytest.mark.parametrize("bio, label", [
    ("UGC Creatorin aus Berlin", FEMALE),
    ("Creadora de contenido UGC", FEMALE),
    ("Creador de contenido UGC · papá de dos", MALE),
    ("UGC · äiti · Helsinki", FEMALE),
    ("UGC · mor til to", FEMALE),
])
def test_local_gender_words(bio, label):
    assert gender(bio) == label


# --- pipeline & Sheet row -------------------------------------------------

def test_pipeline_keeps_target_and_unknown_drops_elsewhere_keeps_men():
    profiles = [
        Profile(INSTAGRAM, "anna.ugc", "Anna | UGC", "UGC creator 🇩🇰 · anna@ugc.dk"),
        Profile(INSTAGRAM, "dan.ugc", "Dan | UGC", "dad · UGC creator · Berlin"),
        Profile(TIKTOK, "studio.ugc", "UGC Studio", ""),
        Profile(INSTAGRAM, "la.ugc", "Kim | UGC", "UGC creator based in Los Angeles 🇺🇸"),
    ]
    store = MemoryStore()
    s = execute(store=store, match_keywords=["UGC"], all_queries=["q"], queries_per_run=1,
                search_sources=[FakeSource(profiles)], apify=None, graph=None,
                now=datetime(2026, 12, 6, 9, 0), name_gender=name_gender,
                locale_filter=True, detect_language=detect_language)
    got = {p.username: (p.country, p.gender) for p, _ in s.matched}
    assert got == {"anna.ugc": ("DK", FEMALE), "dan.ugc": ("DE", MALE), "studio.ugc": ("", UNKNOWN)}
    assert s.dropped_locale == 1
    assert "https://www.instagram.com/la.ugc/" in store.seen   # judged, not re-checked
    anna = next(p for p, _ in s.matched if p.username == "anna.ugc")
    assert anna.email == "anna@ugc.dk"


def test_day_row_fills_na():
    p = Profile(TIKTOK, "studio.ugc", "UGC Studio", gender=UNKNOWN)
    row = dict(zip(DAY_HEADER, day_row(p, ["name"])))
    assert row["Bio"] == row["Portfolio (link on Bio)"] == row["Email"] == row["Country"] == "NA"
    assert row["Gender"] == "Unknown"
    assert row["Status"] == "New"


def test_link_is_not_cut_out_of_an_email_domain():
    assert extract_link("📩 nadine@josa-mgmt.com | anja@tips-media.nl") == ""


def test_clean_link_unwraps_instagram_redirect():
    from biofilter.core.contact import clean_link
    wrapped = ("https://l.instagram.com/?u=https%3A%2F%2F3ce9-collabs.systeme.io%2Fugcwithnadia%3Futm_source%3Dig"
               "%26utm_medium%3Dsocial%26fbclid%3DPAZXh0bgNhZW0%26utm_id%3D97760&e=AUBnPhf0yiyS")
    assert clean_link(wrapped) == "https://3ce9-collabs.systeme.io/ugcwithnadia"
    assert clean_link("linktr.ee/anna") == "linktr.ee/anna"
    assert clean_link("https://beacons.ai/anna?ref=x&tab=2") == "https://beacons.ai/anna?tab=2"


# --- France, Czechia, Australia (added 09-12-2026) -------------------------

@pytest.mark.parametrize("bio, kw, country, language", [
    ("Créatrice de contenu UGC pour les marques beauté | je crée des vidéos authentiques", {}, "", "fr"),
    ("UGC creator 🇫🇷 skincare & food", {}, "FR", ""),
    ("UGC creator based in Lyon", {}, "FR", ""),
    ("Tvořím UGC obsah pro značky, jsem máma dvou dětí", {}, "", "cs"),
    ("UGC creator | Praha 🎬", {}, "CZ", ""),
    ("UGC creator 🇦🇺 beauty & lifestyle", {}, "AU", ""),
    ("Sydney based UGC creator, dog mum", {}, "AU", ""),
    ("UGC creator for beauty brands", {"bio_link": "https://mia.com.au"}, "AU", ""),
    ("UGC creator, Aussie mum of two", {}, "AU", ""),
])
def test_new_targets_are_kept(bio, kw, country, language):
    g = loc(bio, **kw)
    assert g.target is True
    if country:
        assert g.country == country
    if language:
        assert g.language == language


@pytest.mark.parametrize("bio", [
    "Tvorím UGC obsah pre značky, som mama dvoch detí a milujem kávu",   # Slovak, not Czech
    "UGC creator based in Auckland, New Zealand",
    "UGC creator based in Toronto",
])
def test_neighbours_are_not_mistaken_for_new_targets(bio):
    assert loc(bio).target is False


def test_plain_english_bio_still_unknown_and_kept():
    assert loc("UGC creator for skincare and lifestyle brands").target is None
