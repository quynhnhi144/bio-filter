"""Settings from environment variables (`.env` locally, Secrets/Variables on GitHub)."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from biofilter.core.links import INSTAGRAM, PLATFORMS, TIKTOK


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
    apify_actors: dict[str, tuple[str, str, str]] = field(default_factory=dict)  # platform → (id, input, price)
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
        target_countries=[c.upper() for c in _csv("TARGET_COUNTRIES", "DE,NL,SE,FI,ES,DK,CH")],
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
        apify_queries_per_run=int(_env("APIFY_QUERIES_PER_RUN", "2")),
        apify_actors={
            INSTAGRAM: (_env("APIFY_IG_ACTOR"), _env("APIFY_IG_INPUT", "{}"), _env("APIFY_IG_PRICE_PER_1000", "5.4")),
            TIKTOK: (_env("APIFY_TIKTOK_ACTOR"), _env("APIFY_TIKTOK_INPUT", "{}"), _env("APIFY_TIKTOK_PRICE_PER_1000", "5.0")),
        },
        ig_graph_token=_env("IG_GRAPH_TOKEN"),
        ig_user_id=_env("IG_USER_ID"),
        graph_api_version=_env("GRAPH_API_VERSION", "v25.0"),
    )
