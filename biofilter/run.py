"""One run = find → drop already-seen → enrich → match "UGC" → write today's tab.

    python -m biofilter.run            # real run (needs .env / GitHub secrets)
    python -m biofilter.run --dry-run  # fake data, in-memory store, no keys needed
"""

import argparse
import os
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from biofilter.core.links import INSTAGRAM
from biofilter.core.match import matched_fields
from biofilter.core.queries import load_queries, pick_queries, record_run
from biofilter.enrich.ig_graph import InstagramGraph, RateLimited
from biofilter.models import Profile
from biofilter.sources.apify import ApifySource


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


def execute(*, store, match_keywords, all_queries, queries_per_run, search_sources,
            apify: ApifySource | None, graph: InstagramGraph | None, now: datetime) -> RunSummary:
    today = now.date()
    notes: list[str] = []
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

    for src in search_sources:
        for q in queries:
            try:
                merge(src.search(q), src.name)
            except Exception as e:  # one broken source/query must not sink the run
                notes.append(f"{src.name} lỗi với '{q}': {e}")

    apify_usd = 0.0
    if apify:
        try:
            result = apify.collect(queries, today, store.spent_on(today))
            merge(result.profiles, apify.name)
            apify_usd = result.spent_usd
            notes.append(result.note)
        except Exception as e:
            notes.append(f"Apify lỗi: {e}")

    fresh = [p for url, p in candidates.items() if url not in seen]

    enriched = 0
    if graph:
        for p in fresh:
            if p.platform != INSTAGRAM:
                continue
            try:
                enriched += graph.enrich(p)
            except RateLimited:
                notes.append("IG Graph API: chạm giới hạn tốc độ, phần còn lại dùng dữ liệu từ nguồn tìm kiếm")
                break
            except Exception as e:
                notes.append(f"IG Graph API lỗi: {e}")
                break

    matched = [(p, f) for p in fresh if (f := matched_fields(p, match_keywords))]
    tab = store.write_day(today, matched)
    store.add_seen(fresh, {p.url for p, _ in matched}, today)

    for q in queries:
        stats[q] = record_run(stats.get(q), sum(1 for p, _ in matched if p.query == q), today)
    store.save_stats(stats)
    store.log_usage(now, today, ", ".join(f"{k}:{v}" for k, v in raw.items()) or "-", len(queries),
                    sum(raw.values()), len(fresh), len(matched), apify_usd)

    return RunSummary(today, tab, queries, raw, len(fresh), matched, apify_usd, enriched, notes)


def report(summary: RunSummary, sheet_url: str) -> str:
    lines = [
        f"## Bio filter — {summary.tab}",
        "",
        f"- Từ khoá đã chạy: {', '.join(summary.queries) or '(không có)'}",
        f"- Kết quả thô theo nguồn: {', '.join(f'{k} {v}' for k, v in summary.raw.items()) or '0'}",
        f"- Account mới (chưa có trong _seen): {summary.new}",
        f"- Tra bio qua IG Graph API: {summary.enriched}",
        f"- **Account khớp keyword ghi vào tab `{summary.tab}`: {len(summary.matched)}**",
        f"- Chi phí Apify lần này: ${summary.apify_usd:.3f}",
        f"- Google Sheet: {sheet_url}",
    ]
    if summary.notes:
        lines += ["", "### Ghi chú"] + [f"- {n}" for n in summary.notes]
    if summary.matched:
        lines += ["", "| Tên | Link | Khớp ở |", "|---|---|---|"]
        for p, f in summary.matched[:50]:
            name = (p.name or p.username).replace("|", r"\|")
            lines.append(f"| {name} | {p.url} | {', '.join(f)} |")
    return "\n".join(lines)


def build(cfg):
    """Wire real adapters from config. Imported lazily so --dry-run needs none of them."""
    from biofilter.sources.apify import ApifyClient, actor_from_env
    from biofilter.sources.brave import BraveSearch
    from biofilter.store.sheets import SheetStore

    if not cfg.sheet_id or not cfg.service_account_info:
        sys.exit("Thiếu SHEET_ID hoặc service account Google — xem docs/setup.md, bước 2.")
    store = SheetStore(cfg.service_account_info, cfg.sheet_id)

    sources = [BraveSearch(cfg.brave_api_key, cfg.platforms, cfg.brave_pages)] if cfg.brave_api_key else []

    apify = None
    if cfg.apify_token:
        actors = [a for platform, spec in cfg.apify_actors.items()
                  if platform in cfg.platforms and (a := actor_from_env(platform, *spec))]
        apify = ApifySource(ApifyClient(cfg.apify_token), actors, cfg.apify_cycle_cap_usd, cfg.apify_queries_per_run)

    graph = InstagramGraph(cfg.ig_graph_token, cfg.ig_user_id, cfg.graph_api_version) \
        if cfg.ig_graph_token and cfg.ig_user_id else None

    if not sources and not apify:
        sys.exit("Chưa cấu hình nguồn tìm kiếm nào (BRAVE_API_KEY hoặc APIFY_TOKEN).")
    return store, sources, apify, graph


def main(argv: list[str] | None = None) -> None:
    from biofilter.config import load_config

    parser = argparse.ArgumentParser(description="Bio filter run")
    parser.add_argument("--dry-run", action="store_true", help="fake data, in-memory store, no keys")
    args = parser.parse_args(argv)

    cfg = load_config()
    all_queries = load_queries(cfg.queries_file.read_text(encoding="utf-8"))

    if args.dry_run:
        from biofilter.sources.fake import FakeSource
        from biofilter.store import MemoryStore
        store, sources, apify, graph = MemoryStore(), [FakeSource()], None, None
    else:
        store, sources, apify, graph = build(cfg)

    summary = execute(
        store=store, match_keywords=cfg.match_keywords, all_queries=all_queries,
        queries_per_run=cfg.queries_per_run, search_sources=sources, apify=apify, graph=graph,
        now=datetime.now(ZoneInfo(cfg.timezone)),
    )
    text = report(summary, store.url())
    print(text)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


if __name__ == "__main__":
    main()
