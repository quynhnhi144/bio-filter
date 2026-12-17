"""One run = find → drop already-seen → enrich → match "UGC" → agency? → country/language → gender → write.

    python -m biofilter.run            # real run (needs .env / GitHub secrets)
    python -m biofilter.run --dry-run  # fake data, in-memory store, no keys needed
"""

import argparse
import os
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from collections import Counter

from biofilter.core.agency import guess_agency
from biofilter.core.contact import clean_link, extract_email, extract_link
from biofilter.core.gender import FEMALE, MALE, guess_gender, keep
from biofilter.core.locale import TARGET_COUNTRIES, LocaleRules, default_rules, guess_locale
from biofilter.core.links import INSTAGRAM
from biofilter.core.match import matched_fields
from biofilter.core.queries import load_queries, pick_queries, record_run
from biofilter.enrich.ig_graph import InstagramGraph, RateLimited, TokenError
from biofilter.models import Profile
from biofilter.sources.apify import ApifyEnricher, ApifySource


@dataclass
class RunSummary:
    day: date
    tab: str
    queries: list[str]
    raw: dict[str, int]
    new: int
    matched: list[tuple[Profile, list[str]]]
    apify_usd: float
    enriched: int
    notes: list[str] = field(default_factory=list)
    quota: dict[str, tuple[int, int]] = field(default_factory=dict)  # source → (used this month, cap)
    dropped_gender: int = 0
    gender_mode: str = "off"
    dropped_locale: int = 0
    dropped_agencies: list[Profile] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)  # need the owner's attention (shown first)


def execute(*, store, match_keywords, all_queries, queries_per_run, search_sources,
            apify: ApifySource | None, graph: InstagramGraph | None, now: datetime,
            gender_mode: str = "off", name_gender=None,
            locale_filter: bool = False, target_countries: list[str] | None = None,
            detect_language=None, apify_enricher: ApifyEnricher | None = None,
            apify_search_always: bool = False, locale_rules: LocaleRules | None = None,
            warnings: list[str] | None = None, exclude_agencies: bool = False) -> RunSummary:
    today = now.date()
    notes: list[str] = []
    warnings = list(warnings or [])
    seen = store.load_seen()
    stats = store.load_stats()
    queries = pick_queries(all_queries, stats, today, queries_per_run)

    candidates: dict[str, Profile] = {}
    raw: dict[str, int] = {}

    def merge(found: list[Profile], source: str) -> None:
        raw[source] = raw.get(source, 0) + len(found)
        for p in found:
            if p.url in candidates:
                candidates[p.url].fill_from(p)
            else:
                candidates[p.url] = p

    month = today.strftime("%Y-%m")
    quota: dict[str, tuple[int, int]] = {}
    # Fallback chain: each engine only gets the queries the ones before it couldn't serve
    # (out of credits / monthly cap). With Searlo working, Brave isn't touched at all.
    remaining = list(queries)
    for src in search_sources:
        if not remaining:
            break
        cap = getattr(src, "monthly_cap", None)
        if cap is not None:
            used = store.requests_used(src.name, month)
            src.allowance = max(0, cap - used)
            if not src.allowance:
                quota[src.name] = (used, cap)
                notes.append(f"{src.name}: đã dùng hết {cap} lượt của tháng {month}, chuyển nguồn sau")
                continue
        served = []
        for q in remaining:
            try:
                merge(src.search(q), src.name)
            except Exception as e:  # one broken source/query must not sink the run;
                notes.append(f"{src.name} lỗi với '{q}': {e}")  # the next source retries it
                continue
            if getattr(src, "exhausted", False):
                notes.append(f"{src.name}: dừng sớm, {src.stop_reason}")
                break
            served.append(q)
        remaining = [q for q in remaining if q not in served]
        notes += [f"{src.name} lỗi {e}" for e in getattr(src, "errors", [])]
        if spent := getattr(src, "requests", 0):
            store.add_requests(src.name, month, spent)
        if cap is not None:
            quota[src.name] = (store.requests_used(src.name, month), cap)

    # Apify's own search: always if APIFY_QUERIES_PER_RUN > 0, otherwise only as the last
    # fallback when no search engine could serve today's queries. Same monthly budget.
    apify_usd = 0.0
    apify_queries = queries if apify_search_always else remaining
    if apify and apify_queries:
        if not apify_search_always:
            notes.append(f"Không còn search engine nào dùng được, chuyển sang Apify tự tìm ({len(apify_queries)} từ khoá)")
        try:
            result = apify.collect(apify_queries, today, store.spent_on(today))
            for prof in result.profiles:   # already the real profile: don't pay to read it again
                prof.enriched = bool(prof.bio or prof.bio_link)
            merge(result.profiles, apify.name)
            apify_usd = result.spent_usd
            notes.append(result.note)
        except Exception as e:
            notes.append(f"Apify lỗi: {e}")
    elif remaining:
        notes.append(f"{len(remaining)} từ khoá chưa tìm được vì hết nguồn: {', '.join(remaining)}")

    fresh = [p for url, p in candidates.items() if url not in seen]

    enriched = 0
    if graph and (check := getattr(graph, "check", None)):
        usable, found = check(now)
        warnings += found
        if not usable:
            graph = None   # Apify reads the Instagram profiles instead
    if graph:
        for p in fresh:
            if p.platform != INSTAGRAM:
                continue
            try:
                enriched += graph.enrich(p)
            except RateLimited:
                notes.append("IG Graph API: chạm giới hạn tốc độ, phần còn lại dùng dữ liệu từ nguồn tìm kiếm")
                break
            except TokenError as e:
                warnings.append(str(e))
                break
            except Exception as e:
                notes.append(f"IG Graph API lỗi: {e}")
                break

    if apify_enricher:
        # Real profiles for what's still unread, most promising first: already matching
        # "UGC" from the snippet, then accounts known only by username, then the rest.
        todo = [p for p in fresh if not p.enriched]
        todo.sort(key=lambda p: (not matched_fields(p, match_keywords), bool(p.bio)))
        try:
            result = apify_enricher.enrich(todo, today, store.spent_on(today) + apify_usd)
            apify_usd += result.spent_usd
            enriched += result.enriched
            notes.append(result.note)
        except Exception as e:
            notes.append(f"Apify đọc profile lỗi: {e}")

    rules = locale_rules or default_rules(tuple(target_countries or TARGET_COUNTRIES))
    j = judge(fresh, match_keywords=match_keywords, rules=rules, detect_language=detect_language,
              target_countries=target_countries, locale_filter=locale_filter, gender_mode=gender_mode,
              name_gender=name_gender, exclude_agencies=exclude_agencies)
    matched = j.matched
    matched_urls = {p.url for p, _ in matched}
    tab = store.write_day(today, matched)
    # Only remember accounts we actually judged. Written to today's tab, or read from the
    # real profile → judged. A search snippet alone counts only when nothing can read
    # profiles; otherwise an account today's budget didn't reach stays unseen, so a later
    # run that meets it again reads it (Google snippets are often a post caption).
    readable = bool(apify_enricher or graph)
    store.add_seen([p for p in fresh if p.url in matched_urls or p.enriched or (p.bio and not readable)],
                   matched_urls, today)

    for q in queries:
        stats[q] = record_run(stats.get(q), sum(1 for p, _ in matched if p.query == q), today)
    store.save_stats(stats)
    store.log_usage(now, today, ", ".join(f"{k}:{v}" for k, v in raw.items()) or "-", len(queries),
                    sum(raw.values()), len(fresh), len(matched), apify_usd)

    return RunSummary(today, tab, queries, raw, len(fresh), matched, apify_usd, enriched, notes, quota,
                      dropped_gender=j.dropped_gender, gender_mode=gender_mode, dropped_locale=j.dropped_locale,
                      dropped_agencies=j.agencies, warnings=warnings)


@dataclass
class Judged:
    matched: list[tuple[Profile, list[str]]]
    dropped_gender: int = 0
    dropped_locale: int = 0
    agencies: list[Profile] = field(default_factory=list)


def judge(profiles: list[Profile], *, match_keywords, rules: LocaleRules, detect_language=None,
          target_countries=None, locale_filter: bool = False, gender_mode: str = "off", name_gender=None,
          exclude_agencies: bool = False) -> Judged:
    """Which profiles go into the day tab: keyword → not an agency → country/language → gender.
    Fills email/link/country/gender on the profiles it looks at."""
    out = Judged([])
    for p in profiles:
        p.email = p.email or extract_email(p.name, p.bio)
        p.bio_link = clean_link(p.bio_link or extract_link(p.bio))
        if not (f := matched_fields(p, match_keywords)):
            continue
        if exclude_agencies and guess_agency(p).is_agency:
            out.agencies.append(p)
            continue
        loc = guess_locale(p, detect_language, target_countries, rules)
        p.country, p.language, p.locale_reasons = loc.country, loc.language, ", ".join(loc.reasons)
        if locale_filter and loc.target is False:
            out.dropped_locale += 1
            continue
        langs = [loc.language, *rules.languages.get(loc.country, ())]
        guess = guess_gender(p, name_gender, loc.country, langs)
        p.gender, p.gender_reasons = guess.label, ", ".join(guess.reasons)
        if not keep(guess, gender_mode):
            out.dropped_gender += 1
            continue
        out.matched.append((p, f))
    return out


def report(summary: RunSummary, sheet_url: str) -> str:
    lines = [
        f"## Bio filter — {summary.tab}",
        "",
        f"- Từ khoá đã chạy: {', '.join(summary.queries) or '(không có)'}",
        f"- Kết quả thô theo nguồn: {', '.join(f'{k} {v}' for k, v in summary.raw.items()) or '0'}",
        f"- Account mới (chưa có trong _seen): {summary.new}",
        f"- Đọc profile thật (Graph API / Apify): {summary.enriched}",
        f"- **Account khớp keyword ghi vào tab `{summary.tab}`: {len(summary.matched)}**",
        f"- Chi phí Apify lần này: ${summary.apify_usd:.3f}",
        f"- Lượt search engine tháng này: "
        f"{', '.join(f'{k} {u}/{c}' for k, (u, c) in summary.quota.items()) or '-'}",
        f"- Google Sheet: {sheet_url}",
    ]
    genders = Counter(p.gender for p, _ in summary.matched)
    gender_line = f"- Giới tính (ước đoán): nữ {genders[FEMALE]}, nam {genders[MALE]}, " \
                  f"chưa rõ {len(summary.matched) - genders[FEMALE] - genders[MALE]}"
    if summary.gender_mode != "off":
        gender_line += f" · bỏ {summary.dropped_gender} account do bộ lọc giới tính ({summary.gender_mode})"
    from biofilter.store.settings_tab import country_name
    countries = Counter(country_name(p.country) or "NA" for p, _ in summary.matched)
    lines[-3:-3] = [
        gender_line,
        f"- Quốc gia: {', '.join(f'{k} {v}' for k, v in countries.most_common()) or '-'}"
        f" · bỏ {summary.dropped_locale} account thuộc nước/ngôn ngữ khác",
    ]
    if summary.dropped_agencies:
        names = ", ".join(f"@{p.username}" for p in summary.dropped_agencies[:15])
        more = len(summary.dropped_agencies) - 15
        lines.insert(-3, f"- Bỏ {len(summary.dropped_agencies)} account agency/nền tảng: {names}"
                         + (f" và {more} account khác" if more > 0 else ""))
    if summary.warnings:
        lines[2:2] = ["### ⚠️ Cần xử lý"] + [f"- ⚠️ {w}" for w in summary.warnings] + [""]
    if summary.notes:
        lines += ["", "### Ghi chú"] + [f"- {n}" for n in summary.notes]
    if summary.matched:
        lines += ["", "| Tên | Link | Khớp ở |", "|---|---|---|"]
        for p, f in summary.matched[:50]:
            name = (p.name or p.username).replace("|", r"\|")
            lines.append(f"| {name} | {p.url} | {', '.join(f)} |")
    return "\n".join(lines)


def open_store(cfg):
    from biofilter.store.sheets import SheetStore

    if not cfg.sheet_id or not cfg.service_account_info:
        sys.exit("Thiếu SHEET_ID hoặc service account Google — xem docs/setup.md, bước 2.")
    return SheetStore(cfg.service_account_info, cfg.sheet_id)


def apply_settings(cfg, store, file_queries: list[str]):
    """Settings tab → (cfg with the user's choices, locale rules, search queries, warnings)."""
    from dataclasses import replace

    from biofilter.core.settings import parse_settings
    from biofilter.enrich.language import parse_language

    grid = store.settings_grid(cfg.target_countries)
    if not grid:
        return cfg, default_rules(tuple(cfg.target_countries)), file_queries, []
    s = parse_settings(grid, parse_language, match_keywords=cfg.match_keywords, platforms=cfg.platforms,
                       queries_per_run=cfg.queries_per_run, gender_filter=cfg.gender_filter,
                       locale_filter=cfg.locale_filter, exclude_agencies=cfg.exclude_agencies)
    cfg = replace(cfg, match_keywords=s.match_keywords, platforms=s.platforms,
                  queries_per_run=s.queries_per_run, gender_filter=s.gender_filter,
                  locale_filter=s.locale_filter, exclude_agencies=s.exclude_agencies,
                  target_countries=s.enabled or cfg.target_countries)
    rules = LocaleRules(s.catalog, s.enabled) if s.enabled else default_rules(tuple(cfg.target_countries))
    return cfg, rules, s.queries or file_queries, s.warnings


def build(cfg, store=None):
    """Wire real adapters from config. Imported lazily so --dry-run needs none of them."""
    from biofilter.sources.apify import ApifyClient, actor_from_env
    from biofilter.sources.brave import BraveSearch
    from biofilter.sources.searlo import SearloSearch

    store = store or open_store(cfg)

    sources = []
    if cfg.searlo_api_key:
        sources.append(SearloSearch(cfg.searlo_api_key, cfg.platforms, cfg.searlo_pages, cfg.searlo_monthly_cap))
    if cfg.brave_api_key:
        sources.append(BraveSearch(cfg.brave_api_key, cfg.platforms, cfg.brave_pages, cfg.brave_monthly_cap))

    apify = enricher = None
    if cfg.apify_token:
        client = ApifyClient(cfg.apify_token)
        # Apify's own keyword search (pricier): every run if APIFY_QUERIES_PER_RUN > 0,
        # else only as the fallback once Searlo/Brave can't search any more.
        actors = [a for platform, spec in cfg.apify_actors.items()
                  if platform in cfg.platforms and (a := actor_from_env(platform, *spec))]
        apify = ApifySource(client, actors, cfg.apify_cycle_cap_usd,
                            cfg.apify_queries_per_run or cfg.apify_fallback_queries)
        if cfg.apify_enrich:
            enricher = ApifyEnricher(client, [a for a in cfg.apify_profile_actors if a.platform in cfg.platforms],
                                     cfg.apify_cycle_cap_usd)

    graph = InstagramGraph(cfg.ig_graph_token, cfg.ig_user_id, cfg.graph_api_version) \
        if cfg.ig_graph_token and cfg.ig_user_id else None

    if not sources and not apify:
        sys.exit("Chưa cấu hình nguồn tìm kiếm nào (SEARLO_API_KEY, BRAVE_API_KEY hoặc APIFY_TOKEN).")
    return store, sources, apify, graph, enricher


def main(argv: list[str] | None = None) -> None:
    from biofilter.config import load_config

    parser = argparse.ArgumentParser(description="Bio filter run")
    parser.add_argument("--dry-run", action="store_true", help="fake data, in-memory store, no keys")
    args = parser.parse_args(argv)

    cfg = load_config()
    file_queries = load_queries(cfg.queries_file.read_text(encoding="utf-8"))

    if args.dry_run:
        from biofilter.sources.fake import FakeSource
        from biofilter.store import MemoryStore
        store = MemoryStore()
    else:
        store = open_store(cfg)
    # The Settings tab decides countries, languages, keywords and filters (before the
    # sources are built: it also picks the platforms).
    cfg, rules, all_queries, settings_warnings = apply_settings(cfg, store, file_queries)
    if args.dry_run:
        sources, apify, graph, enricher = [FakeSource()], None, None, None
    else:
        store, sources, apify, graph, enricher = build(cfg, store)

    from biofilter.enrich.language import language_detector
    from biofilter.enrich.names import name_gender
    detect_language = language_detector(frozenset(rules.wanted_langs))

    summary = execute(
        store=store, match_keywords=cfg.match_keywords, all_queries=all_queries,
        queries_per_run=cfg.queries_per_run, search_sources=sources, apify=apify, graph=graph,
        now=datetime.now(ZoneInfo(cfg.timezone)),
        gender_mode=cfg.gender_filter, name_gender=name_gender,
        locale_filter=cfg.locale_filter, target_countries=cfg.target_countries,
        detect_language=detect_language, apify_enricher=enricher,
        apify_search_always=cfg.apify_queries_per_run > 0,
        locale_rules=rules, warnings=settings_warnings, exclude_agencies=cfg.exclude_agencies,
    )
    text = report(summary, store.url())
    print(text)
    if os.environ.get("GITHUB_ACTIONS"):   # yellow banner on the run page
        for w in summary.warnings:
            print(f"::warning title=Bio filter::{w}")
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


if __name__ == "__main__":
    main()
