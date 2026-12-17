"""Agencies and creator platforms are dropped; creators who mention an agency are kept.

Examples are real bios from the Sheet (December 2026), shortened."""

from datetime import date

import pytest

from biofilter.core.agency import guess_agency
from biofilter.core.gender import FEMALE, MALE, GenderGuess, keep
from biofilter.core.locale import default_rules
from biofilter.core.links import INSTAGRAM
from biofilter.models import Profile
from biofilter.recheck import parse_day, unmatched_on
from biofilter.run import judge


def ig(username, name, bio=""):
    return Profile(INSTAGRAM, username, name, bio)


AGENCIES = [
    ig("ugeceagency", "UGECE Agency", "Somos el cupido entre marcas y creators 🏹 hello@ugeceagency.com"),
    ig("by.creators", "byCreators - Agencia UGC España", "🚀 Creamos contenido UGC para marcas 🤝 +2.500 creators"),
    ig("tellntagency", "TELLNT AGENCY | UGC AGENCY", "we create scroll stopping content so your brand sticks"),
    ig("thecurators.au", "The Curators | UGC & Influencer Marketing Agency Australia", "SPEAK WITH US TODAY"),
    ig("ugcslalom", "UGC Slalom", "Conectamos marcas y creadores UGC en un clic🤸🏽"),
    ig("ugc_tvurci", "UGC | Propojujeme UGC tvůrce a firmy", "🎥 Česká UGC platforma pro tvůrce, značky a agentury."),
    ig("realcreators.nl", "Real Creators | UGC Creator Nederland", "🎯 Vind UGC creators voor jouw brand."),
    ig("ugc.sverige", "UGC Scandinavia", "Vi driver ett Community och en Agentur för UGC kreatörer."),
    ig("ugcisverige", "Sveriges största UGC-nätverk 🌟", "Ett nätverk för UGC-kreatörer och företag 🩷"),
    ig("ugcsweden_", "UGC Sweden I UGC Partner för marknadsavdelningar", "800+ kreatörer"),
    ig("sarahxstudio", "Social Media Marketing & UGC Management",
       "📱We help brands organically grow through TikTok 🪩 Creators: Coaching, Recruitment"),
    ig("storymakers.es", "Storymakers - Plataforma UGC", "⭐️ Crea y gestiona tus campañas UGC"),
    ig("ugccreatoragency", "UGC Creator Agency"),
]

CREATORS = [
    # mention their agency / management / employer: still a person
    ig("lourdesteruel.ugc", "Lourdes✨ | UGC Spain", "🌟Creadora UGC 👩🏽‍💻CEO @Loulou | Agencia RRSS 📍Madrid"),
    ig("ladelugc", "Erika | La Del UGC Colombia", "Tu insider del mundo UGC 🎬 Trabajo en agencia · creo · enseño"),
    ig("elhanasaboticx", "Elhana | UGC Creator", "based in munich 💌 elhana@levenagency.co"),
    ig("gabsstudio.co", "Gabs | AUS UGC CREATOR", "beauty | wellness  mgmt > nina@neonmgmt.com"),
    ig("skldarya", "UGC-creator Prague & Stylist", "💌 contacts: skldarya.pr@gmail.com owner: @sokolova_agency"),
    ig("jasmin4ugc", "UGC | Social Media & Creator Management", "UGC CREATOR DEUTSCHLAND | SOCIAL MEDIA UGC ADS"),
    ig("ugcbyethama", "Sidney & Ethama | UGC creators", "Dutch husband + wife UGC duo"),
    ig("varjovisuals", "Sofia | UGC | Finnish & English", "Content creator & creative partner for brands, hotels"),
    ig("ugc.ashlee", "Ashlee • UGC + EGC Creator", "💌UGC creator • content for brands 📸200+ brands"),
    ig("ugcbyhelle", "UGC by Helle 🌸 Danish UGC Creator", "Vil du være creator? Se min UGC Creator Guide ⤵️"),
]


@pytest.mark.parametrize("p", AGENCIES, ids=lambda p: p.username)
def test_agencies_are_detected(p):
    assert guess_agency(p).is_agency, guess_agency(p).reasons


@pytest.mark.parametrize("p", CREATORS, ids=lambda p: p.username)
def test_creators_who_mention_an_agency_are_kept(p):
    assert not guess_agency(p).is_agency, guess_agency(p).reasons


def test_judge_drops_agencies_only_when_asked():
    people = [ig("anna.ugc", "Anna | UGC Creator", "UGC creator from Berlin 🇩🇪"),
              ig("ugeceagency", "UGECE Agency", "UGC: Somos el cupido entre marcas y creators")]
    rules = default_rules(("DE", "ES"))
    on = judge(people, match_keywords=["UGC"], rules=rules, exclude_agencies=True)
    assert [p.username for p, _ in on.matched] == ["anna.ugc"]
    assert [p.username for p in on.agencies] == ["ugeceagency"]
    off = judge(people, match_keywords=["UGC"], rules=rules, exclude_agencies=False)
    assert len(off.matched) == 2 and not off.agencies


def test_gender_filter_men_options():
    f, m, u = GenderGuess(FEMALE, 1, []), GenderGuess(MALE, -2, []), GenderGuess("unknown", 0, [])
    assert [keep(g, "male") for g in (f, m, u)] == [False, True, False]
    assert [keep(g, "not_female") for g in (f, m, u)] == [False, True, True]


def test_recheck_picks_unmatched_accounts_of_that_day():
    seen = [["Link Account", "Platform", "Username", "Matched Keyword", "First Seen"],
            ["https://www.instagram.com/a/", "instagram", "a", "", "2026-12-15"],
            ["https://www.instagram.com/b/", "instagram", "b", "x", "2026-12-15"],      # kept that day
            ["https://www.tiktok.com/@c", "tiktok", "c", "", "2026-12-15"],
            ["https://www.instagram.com/d/", "instagram", "d", "", "2026-12-10"],      # other day
            ["https://www.instagram.com/e/", "instagram", "e", "", "2026-12-15"]]      # already in the tab
    got = unmatched_on(seen, date(2026, 12, 15), {"https://www.instagram.com/e/"})
    assert [(p.platform, p.username) for p in got] == [(INSTAGRAM, "a"), ("tiktok", "c")]
    assert parse_day("15-12-2026") == parse_day("2026-12-15") == date(2026, 12, 15)
