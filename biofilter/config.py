"""Settings from environment variables (`.env` locally, Secrets/Variables on GitHub)."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from biofilter.core.links import INSTAGRAM, PLATFORMS, TIKTOK
from biofilter.sources.apify import IG_PROFILE_ACTOR, TIKTOK_PROFILE_ACTOR, ProfileActor


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _csv(name: str, default: str) -> list[str]:
    return [v.strip() for v in _env(name, default).split(",") if v.strip()]


@dataclass
class Config:
    sheet_id: str
    service_account_info: dict | None
    match_keywords: list[str]
    gender_filter: str
    locale_filter: bool
    exclude_agencies: bool
    target_countries: list[str]
    queries_file: Path
    queries_per_run: int
    platforms: list[str]
    timezone: str
    brave_api_key: str
    brave_pages: int
    brave_monthly_cap: int
    searlo_api_key: str
    searlo_pages: int
    searlo_monthly_cap: int
    apify_token: str
    apify_cycle_cap_usd: float
    apify_queries_per_run: int
    apify_actors: dict[str, tuple[str, ...]] = field(default_factory=dict)  # platform → (id, input, price)
    apify_enrich: bool = True
    apify_fallback_queries: int = 2
    apify_profile_actors: list = field(default_factory=list)
    ig_graph_token: str = ""
    ig_user_id: str = ""
    graph_api_version: str = "v25.0"


def _service_account() -> dict | None:
    raw = _env("GOOGLE_SERVICE_ACCOUNT_JSON")
    if raw:
        return json.loads(raw)
    path = _env("GOOGLE_SERVICE_ACCOUNT_FILE")
    if path and Path(path).is_file():
        return json.loads(Path(path).read_text())
    return None


def load_config() -> Config:
    load_dotenv()
    platforms = [p for p in _csv("PLATFORMS", ",".join(PLATFORMS)) if p in PLATFORMS]
    return Config(
        sheet_id=_env("SHEET_ID"),
        service_account_info=_service_account(),
        match_keywords=_csv("MATCH_KEYWORDS", "UGC"),
        # off = keep everyone, just fill the gender column (default)
        # not_male = women + unknown · female = women only
        gender_filter=_env("GENDER_FILTER", "off").lower(),
        # on = drop accounts clearly outside the target countries/languages (see core/locale.py)
        locale_filter=_env("LOCALE_FILTER", "on").lower() != "off",
        # on = drop agencies and creator platforms (see core/agency.py)
        exclude_agencies=_env("EXCLUDE_AGENCIES", "on").lower() != "off",
        target_countries=[c.upper() for c in _csv("TARGET_COUNTRIES", "DE,NL,SE,FI,ES,DK,CH,FR,CZ,AU")],
        queries_file=Path(_env("QUERIES_FILE", "config/search_queries.txt")),
        queries_per_run=int(_env("QUERIES_PER_RUN", "6")),
        platforms=platforms,
        timezone=_env("TIMEZONE", "Asia/Ho_Chi_Minh"),
        brave_api_key=_env("BRAVE_API_KEY"),
        brave_pages=int(_env("BRAVE_PAGES", "1")),
        # Brave: $5 credit ≈ 1,000 requests/month → stay under it.
        brave_monthly_cap=int(_env("BRAVE_MONTHLY_CAP", "900")),
        searlo_api_key=_env("SEARLO_API_KEY"),
        searlo_pages=int(_env("SEARLO_PAGES", "1")),
        # Searlo: 3,000 free credits are one-time → 500/month lasts ~6 months.
        searlo_monthly_cap=int(_env("SEARLO_MONTHLY_CAP", "500")),
        apify_token=_env("APIFY_TOKEN"),
        apify_cycle_cap_usd=float(_env("APIFY_CYCLE_CAP_USD", "4.5")),
        # Apify's own keyword search costs ~2.5x reading a profile; off unless set > 0.
        apify_queries_per_run=int(_env("APIFY_QUERIES_PER_RUN", "0")),
        apify_enrich=_env("APIFY_ENRICH", "on").lower() != "off",
        # Queries/run Apify searches itself when no search engine is left (scenario C).
        apify_fallback_queries=int(_env("APIFY_FALLBACK_QUERIES", "2")),
        apify_profile_actors=[
            ProfileActor(INSTAGRAM, _env("APIFY_IG_PROFILE_ACTOR", IG_PROFILE_ACTOR),
                         float(_env("APIFY_IG_PROFILE_PRICE_PER_1000", "2.6"))),
            ProfileActor(TIKTOK, _env("APIFY_TIKTOK_PROFILE_ACTOR", TIKTOK_PROFILE_ACTOR),
                         float(_env("APIFY_TIKTOK_PROFILE_PRICE_PER_1000", "3.0"))),
        ],
        apify_actors={
            # Input fields checked against each actor's schema on 2026-12-06.
            # maximedupre~instagram-user-search-scraper returned 0 accounts for every query tried.
            INSTAGRAM: (_env("APIFY_IG_ACTOR", "apify~instagram-search-scraper"),
                        _env("APIFY_IG_INPUT", '{"search": "{query}", "searchType": "user", "searchLimit": "{limit}"}'),
                        _env("APIFY_IG_PRICE_PER_1000", "2.7"), _env("APIFY_IG_MIN_CHARGE_USD", "0")),
            TIKTOK: (_env("APIFY_TIKTOK_ACTOR", "clockworks~tiktok-scraper"),
                     _env("APIFY_TIKTOK_INPUT", '{"searchQueries": ["{query}"], "searchSection": "/user", '
                                                '"maxProfilesPerQuery": "{limit}", "resultsPerPage": "{limit}"}'),
                     _env("APIFY_TIKTOK_PRICE_PER_1000", "3.7"), _env("APIFY_TIKTOK_MIN_CHARGE_USD", "0.5")),
        },
        ig_graph_token=_env("IG_GRAPH_TOKEN"),
        ig_user_id=_env("IG_USER_ID"),
        graph_api_version=_env("GRAPH_API_VERSION", "v25.0"),
    )
