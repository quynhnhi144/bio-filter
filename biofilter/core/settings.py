"""Read the Settings tab (a grid of strings) into what a run needs. Pure: no I/O.

Anything unreadable is skipped with a warning (shown under "⚠️ Cần xử lý" in the run
report) and the default is used, so a typo in the Sheet never stops a run.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from biofilter.core.locale import CountrySpec

PLATFORM_NAMES = {"instagram": "instagram", "tiktok": "tiktok"}
GENDER_MODES = ("off", "not_male", "female", "not_female", "male")
MAX_QUERIES_PER_RUN = 10   # Searlo: 500 requests/month


@dataclass
class Settings:
    match_keywords: list[str]
    platforms: list[str]
    queries_per_run: int
    gender_filter: str
    locale_filter: bool
    exclude_agencies: bool = True
    catalog: list[CountrySpec] = field(default_factory=list)
    enabled: list[str] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _list(cell: str) -> list[str]:
    """"UGC; creator," → ["UGC", "creator"]: commas or semicolons, stray punctuation and
    quotes dropped (a trailing ";" once made "UGC;" the keyword and nothing matched)."""
    out, seen = [], set()
    for x in re.split(r"[,;\n]", cell or ""):
        x = x.strip().strip("\"'“”‘’.:;").strip()
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out


def _general(grid: list[list[str]], header_row: int) -> dict[str, str]:
    """Label (column A) → value (column C) for the rows above the catalog."""
    values = {}
    for row in grid[:header_row]:
        if row and row[0].strip():
            values[row[0].strip().lower()] = row[2].strip() if len(row) > 2 else ""
    return values


def parse_settings(grid: list[list[str]], parse_language: Callable[[str], str], *,
                   match_keywords: list[str], platforms: list[str], queries_per_run: int,
                   gender_filter: str, locale_filter: bool, exclude_agencies: bool = True) -> Settings:
    """`parse_language("Italian") -> "it"` ("" if undetectable); keyword args are the defaults."""
    warn: list[str] = []
    header_row = next((i for i, r in enumerate(grid) if "Enabled" in r and "Code" in r), None)
    if header_row is None:
        return Settings(match_keywords, platforms, queries_per_run, gender_filter, locale_filter, exclude_agencies,
                        warnings=["Settings: không thấy bảng Countries (dòng tiêu đề Enabled/Code), dùng cấu hình mặc định"])

    g = _general(grid, header_row)
    s = Settings(match_keywords, platforms, queries_per_run, gender_filter, locale_filter, exclude_agencies,
                 warnings=warn)

    if words := _list(g.get("match keywords", "")):
        s.match_keywords = words
    if "platforms" in g:
        chosen = [PLATFORM_NAMES.get(p.lower()) for p in _list(g["platforms"])]
        if chosen and all(chosen):
            s.platforms = chosen
        else:
            warn.append(f"Settings: Platforms '{g['platforms']}' không hợp lệ, dùng {', '.join(platforms)}")
    if raw := g.get("keywords per run", ""):
        if raw.isdigit() and 1 <= int(raw) <= MAX_QUERIES_PER_RUN:
            s.queries_per_run = int(raw)
        else:
            warn.append(f"Settings: Keywords per run '{raw}' phải từ 1 đến {MAX_QUERIES_PER_RUN}, dùng {queries_per_run}")
    if raw := g.get("gender filter", "").lower():
        if raw in GENDER_MODES:
            s.gender_filter = raw
        else:
            warn.append(f"Settings: Gender filter '{raw}' không hợp lệ, dùng {gender_filter}")
    if raw := g.get("locale filter", "").lower():
        if raw in ("on", "off"):
            s.locale_filter = raw == "on"
        else:
            warn.append(f"Settings: Locale filter '{raw}' không hợp lệ, dùng {'on' if locale_filter else 'off'}")
    if raw := g.get("exclude agencies", "").lower():
        if raw in ("on", "off"):
            s.exclude_agencies = raw == "on"
        else:
            warn.append(f"Settings: Exclude agencies '{raw}' không hợp lệ, dùng {'on' if exclude_agencies else 'off'}")

    header = [h.strip() for h in grid[header_row]]

    def col(row: list[str], name: str) -> str:
        i = header.index(name) if name in header else -1
        return row[i].strip() if 0 <= i < len(row) else ""

    seen_codes = set()
    for row in grid[header_row + 1:]:
        code = col(row, "Code").upper()
        enabled = col(row, "Enabled").upper() == "TRUE"
        if not re.fullmatch(r"[A-Z]{2}", code):
            if enabled:
                warn.append(f"Settings: dòng '{col(row, 'Country') or '?'}' được tick nhưng Code '{code}' không hợp lệ, bỏ qua")
            continue
        if code in seen_codes:
            if enabled:
                warn.append(f"Settings: Code {code} bị trùng, chỉ dùng dòng đầu tiên")
            continue
        seen_codes.add(code)
        langs = []
        for name in _list(col(row, "Languages")):
            if lang := parse_language(name):
                langs.append(lang)
            elif enabled:
                warn.append(f"Settings: {code} — ngôn ngữ '{name}' không nhận diện được, chỉ dùng tín hiệu quốc gia")
        spec = CountrySpec(
            code=code, name=col(row, "Country") or code, languages=tuple(dict.fromkeys(langs)),
            words=tuple(_list(col(row, "Country words"))), cities=tuple(_list(col(row, "Cities"))),
            phone=re.sub(r"\D", "", col(row, "Phone")), domain=col(row, "Domain").lstrip(".").lower(),
            keywords=tuple(_list(col(row, "Search keywords"))),
        )
        s.catalog.append(spec)
        if enabled:
            s.enabled.append(code)
            s.queries += [q for q in spec.keywords if q not in s.queries]

    if not s.enabled:
        warn.append("Settings: chưa tick nước nào ở cột Enabled, dùng danh sách nước mặc định")
    elif not s.queries:
        warn.append("Settings: các nước được tick không có Search keywords, dùng config/search_queries.txt")
    return s
