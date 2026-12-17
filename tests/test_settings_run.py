"""The Settings tab drives countries, languages, keywords and filters."""
import csv
from datetime import datetime

import pytest

from biofilter.core.links import INSTAGRAM
from biofilter.core.locale import LocaleRules, guess_locale
from biofilter.core.settings import parse_settings
from biofilter.enrich.language import language_detector, parse_language
from biofilter.models import Profile
from biofilter.run import apply_settings, execute
from biofilter.sources.fake import FakeSource
from biofilter.store import MemoryStore
from biofilter.store.settings_tab import CATALOG, COUNTRY_HEADER, GENERAL, HEADER_ROW, catalog_rows

DEFAULTS = dict(match_keywords=["UGC"], platforms=["instagram", "tiktok"], queries_per_run=6,
                gender_filter="off", locale_filter=True)


def grid(enabled, general=None, edit=None):
    """The Settings tab as get_all_values() returns it."""
    general = {**{label: value for label, value, _, _ in GENERAL}, **(general or {})}
    top = [["Bio Filter Settings", "", "", "how to"]] + [[k, "", v, "help"] for k, v in general.items()] + [[]]
    rows = [["TRUE" if r[0] else "FALSE"] + r[1:] for r in catalog_rows(enabled)]
    for r in rows:
        if edit and r[1] in edit:
            for col, value in edit[r[1]].items():
                r[COUNTRY_HEADER.index(col)] = value
    assert len(top) == HEADER_ROW - 1
    return top + [COUNTRY_HEADER] + rows


def settings(enabled, **kw):
    return parse_settings(grid(enabled, **kw), parse_language, **DEFAULTS)


def rules(enabled):
    s = settings(enabled)
    return LocaleRules(s.catalog, s.enabled)


def loc(r, bio, name="", bio_link="", username="x.ugc"):
    detect = language_detector(frozenset(r.wanted_langs))
    return guess_locale(Profile(INSTAGRAM, username, name, bio, bio_link), detect, rules=r)


# --- parsing ------------------------------------------------------------------

def test_parses_general_settings_and_enabled_countries():
    s = settings(["IT", "DE"], general={"Keywords per run": "3", "Gender filter": "not_male",
                                        "Platforms": "TikTok", "Match keywords": "UGC, user generated"})
    assert s.enabled == ["IT", "DE"] and s.queries_per_run == 3 and s.gender_filter == "not_male"
    assert s.platforms == ["tiktok"] and s.match_keywords == ["UGC", "user generated"]
    assert s.queries[0] == "UGC Italia" and "UGC Deutschland" in s.queries
    it = next(c for c in s.catalog if c.code == "IT")
    assert it.languages == ("it",) and it.phone == "39" and it.domain == "it" and "Milano" in it.cities
    assert s.warnings == []


def test_bad_cells_warn_and_fall_back():
    s = settings(["IT"], general={"Keywords per run": "50", "Gender filter": "men"},
                 edit={"IT": {"Languages": "Italian, Klingon"}})
    assert s.queries_per_run == 6 and s.gender_filter == "off"
    assert any("50" in w for w in s.warnings) and any("Klingon" in w for w in s.warnings)
    assert next(c for c in s.catalog if c.code == "IT").languages == ("it",)


def test_nothing_enabled_warns():
    s = settings([])
    assert s.enabled == [] and any("chưa tick" in w for w in s.warnings)


def test_user_edits_are_used():
    s = settings(["IT"], edit={"IT": {"Cities": "Bergamo", "Search keywords": "UGC Bergamo"}})
    assert s.queries == ["UGC Bergamo"]
    assert loc(LocaleRules(s.catalog, s.enabled), "UGC creator from Bergamo").country == "IT"


# --- a newly enabled country works end to end ----------------------------------

def test_enabling_italy_keeps_italian_bios_and_drops_disabled_markets():
    r = rules(["IT"])
    assert loc(r, "Creo contenuti UGC per brand di moda, sono una mamma di Roma").target is True
    assert loc(r, "UGC creator 🇮🇹").country == "IT"
    assert loc(r, "UGC creator | call +39 333 1234567").target is True
    # Germany is no longer a target: German bio + German flag → elsewhere
    assert loc(r, "UGC Creatorin aus Berlin 🇩🇪 ich erstelle Inhalte").target is False


def test_new_language_from_settings_is_detected():
    r = rules(["HU"])
    assert "hu" in r.wanted_langs
    assert loc(r, "Tartalomkészítő vagyok, szeretem a kávét és a divatot").target is True


def test_english_only_country_needs_country_signals():
    r = rules(["GB"])
    assert "en" not in r.wanted_langs
    assert loc(r, "UGC creator for skincare brands").target is None
    assert loc(r, "UGC creator based in Manchester").country == "GB"


# --- ambiguous words never drop anyone -----------------------------------------

@pytest.mark.parametrize("bio, link", [
    ("UGC creator making nice videos for male grooming brands", ""),   # Nice (FR), Male (MV)
    ("UGC creator | portfolio", "https://linktr.ee/mia"),               # .ee is not Estonia
    ("UGC creator | portfolio", "https://hoo.be/mia"),                  # .be is not Belgium
    ("UGC creator | portfolio", "https://beacons.ai/mia"),              # .ai is not Anguilla
])
def test_ambiguous_signals_do_not_drop(bio, link):
    assert loc(rules(["DE"]), bio, bio_link=link).target is None


def test_person_named_like_a_country_is_not_dropped():
    assert loc(rules(["DE"]), "UGC creator for beauty brands", name="Jordan Smith").target is None


def test_catalog_has_no_common_english_words_as_cities():
    rows = list(csv.DictReader(CATALOG.open(encoding="utf-8")))
    cities = {c.strip().lower() for r in rows for c in r["Cities"].split(",")}
    assert not cities & {"nice", "male", "split", "reading", "bath", "mobile", "most"}


# --- the run uses the Settings tab ---------------------------------------------

class SettingsStore(MemoryStore):
    def __init__(self, g):
        super().__init__()
        self.g = g

    def settings_grid(self, default_enabled):
        return self.g


def test_apply_settings_and_run():
    from dataclasses import dataclass, field

    @dataclass
    class C:
        match_keywords: list = field(default_factory=lambda: ["UGC"])
        platforms: list = field(default_factory=lambda: ["instagram", "tiktok"])
        queries_per_run: int = 6
        gender_filter: str = "off"
        locale_filter: bool = True
        exclude_agencies: bool = True
        target_countries: list = field(default_factory=lambda: ["DE"])

    store = SettingsStore(grid(["IT"], general={"Keywords per run": "2"}))
    cfg, r, queries, warnings = apply_settings(C(), store, ["file query"])
    assert cfg.target_countries == ["IT"] and cfg.queries_per_run == 2 and queries[0] == "UGC Italia"
    italian = Profile(INSTAGRAM, "giulia.ugc", "Giulia", "Creo contenuti UGC per brand, mamma di Milano")
    german = Profile(INSTAGRAM, "lena.ugc", "Lena", "UGC Creatorin aus Hamburg 🇩🇪 ich erstelle Inhalte")
    s = execute(store=store, match_keywords=cfg.match_keywords, all_queries=queries,
                queries_per_run=cfg.queries_per_run, search_sources=[FakeSource([italian, german])],
                apify=None, graph=None, now=datetime(2026, 12, 11, 9), locale_filter=True,
                detect_language=language_detector(frozenset(r.wanted_langs)), locale_rules=r,
                warnings=warnings)
    assert [p.username for p, _ in s.matched] == ["giulia.ugc"] and s.dropped_locale == 1
    assert s.queries == ["UGC Italia", "UGC creator Roma"]


def test_no_settings_tab_uses_defaults():
    class C:
        target_countries = ["DE", "NL"]
    cfg, r, queries, warnings = apply_settings(C(), MemoryStore(), ["file query"])
    assert queries == ["file query"] and r.target_codes == ["DE", "NL"] and warnings == []


def test_gender_uses_the_enabled_countrys_language():
    from biofilter.enrich.names import name_gender
    r = rules(["IT"])
    p = Profile(INSTAGRAM, "studio.luce", "Studio Luce", "Creatrice di contenuti UGC per brand di moda")
    s = execute(store=MemoryStore(), match_keywords=["UGC"], all_queries=["q"], queries_per_run=1,
                search_sources=[FakeSource([p])], apify=None, graph=None, now=datetime(2026, 12, 11, 9),
                locale_filter=True, name_gender=name_gender,
                detect_language=language_detector(frozenset(r.wanted_langs)), locale_rules=r)
    assert s.matched[0][0].gender == "female" and "creatrice" in s.matched[0][0].gender_reasons


def test_match_keywords_accept_semicolons_and_stray_punctuation():
    # 15-12-2026: "UGC;" was taken literally and nothing matched
    assert settings(["DE"], general={"Match keywords": "UGC;"}).match_keywords == ["UGC"]
    assert settings(["DE"], general={"Match keywords": 'UGC; "creator",'}).match_keywords == ["UGC", "creator"]


def test_exclude_agencies_setting():
    assert settings(["DE"]).exclude_agencies is True
    assert settings(["DE"], general={"Exclude agencies": "off"}).exclude_agencies is False
    s = settings(["DE"], general={"Exclude agencies": "maybe"})
    assert s.exclude_agencies is True and any("Exclude agencies" in w for w in s.warnings)


def test_gender_filter_accepts_men_options():
    assert settings(["DE"], general={"Gender filter": "male"}).gender_filter == "male"
    assert settings(["DE"], general={"Gender filter": "not_female"}).gender_filter == "not_female"
