"""Judge again the accounts a run looked at but didn't keep, with today's Settings.

For when a run's filter was wrong (15-12-2026: "UGC;" as the match keyword, so nothing
matched and 58 accounts went into _seen unmatched). Those accounts are never searched
again, so this reads their real profiles once more — IG via Graph API (free), the rest
via Apify within --max-usd — applies the current filters and appends the ones that pass
to that day's tab. No search engine requests. _seen itself is not changed.

    python -m biofilter.recheck --date 15-12-2026 --dry-run      # who, and the cost; spends nothing
    python -m biofilter.recheck --date 15-12-2026 --max-usd 0.15
"""

import argparse
from datetime import date, datetime
from zoneinfo import ZoneInfo

from biofilter.core.links import INSTAGRAM
from biofilter.models import Profile

PLATFORMS = {"instagram": INSTAGRAM, "tiktok": "tiktok"}


def parse_day(text: str) -> date:
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"ngày không hợp lệ: {text} (dùng dd-mm-yyyy)")


def unmatched_on(seen_rows: list[list[str]], day: date, skip_urls: set[str]) -> list[Profile]:
    """_seen rows (with header) first seen on `day` and not matched → profiles to read again."""
    header, rows = seen_rows[0], seen_rows[1:]
    col = {name: header.index(name) for name in header}
    out = []
    for r in rows:
        r = r + [""] * (len(header) - len(r))
        if (r[col["First Seen"]] == day.isoformat() and not r[col["Matched Keyword"]].strip()
                and r[col["Link Account"]] not in skip_urls and r[col["Platform"]] in PLATFORMS):
            out.append(Profile(PLATFORMS[r[col["Platform"]]], r[col["Username"]]))
    return out


def main(argv: list[str] | None = None) -> None:
    from biofilter.config import load_config
    from biofilter.enrich.ig_graph import InstagramGraph, RateLimited, TokenError
    from biofilter.enrich.language import language_detector
    from biofilter.enrich.names import name_gender
    from biofilter.run import apply_settings, judge, open_store
    from biofilter.sources.apify import ApifyClient, ApifyEnricher
    from biofilter.store import day_tab_name
    from biofilter.store.sheets import SEEN_HEADER

    ap = argparse.ArgumentParser(description="Judge again the accounts a run didn't keep")
    ap.add_argument("--date", type=parse_day, required=True, help="the run's day, dd-mm-yyyy")
    ap.add_argument("--max-usd", type=float, default=0.0, help="Apify ceiling (0 = Graph API only, free)")
    ap.add_argument("--dry-run", action="store_true", help="read via Graph only, write nothing, estimate Apify")
    args = ap.parse_args(argv)

    cfg = load_config()
    store = open_store(cfg)
    cfg, rules, _, warnings = apply_settings(cfg, store, [])
    for w in warnings:
        print(f"⚠️ {w}")
    now = datetime.now(ZoneInfo(cfg.timezone))

    tab = day_tab_name(args.date)
    titles = [w.title for w in store.book.worksheets()]
    already = set()
    if tab in titles:
        values = store.book.worksheet(tab).get_all_values()
        if values and "Link Account" in values[0]:
            i = values[0].index("Link Account")
            already = {r[i] for r in values[1:] if len(r) > i}
    profiles = unmatched_on(store._tab("_seen", SEEN_HEADER, hidden=True).get_all_values(), args.date, already)
    print(f"{len(profiles)} account ngày {tab} chưa được giữ: "
          f"{sum(p.platform == INSTAGRAM for p in profiles)} Instagram, "
          f"{sum(p.platform != INSTAGRAM for p in profiles)} TikTok")
    if not profiles:
        return

    graph = InstagramGraph(cfg.ig_graph_token, cfg.ig_user_id, cfg.graph_api_version) \
        if cfg.ig_graph_token and cfg.ig_user_id else None
    if graph:
        usable, found = graph.check(now)
        for w in found:
            print(f"⚠️ {w}")
        if usable:
            for p in profiles:
                if p.platform != INSTAGRAM:
                    continue
                try:
                    graph.enrich(p)
                except RateLimited:
                    print("Graph API: chạm giới hạn tốc độ, phần còn lại để Apify")
                    break
                except TokenError as e:
                    print(f"⚠️ {e}")
                    break
    print(f"Graph API đọc được {sum(p.enriched for p in profiles)} profile (miễn phí)")

    unread = [p for p in profiles if not p.enriched]
    spent = 0.0
    if unread and cfg.apify_token:
        enricher = ApifyEnricher(ApifyClient(cfg.apify_token), cfg.apify_profile_actors, cfg.apify_cycle_cap_usd)
        estimate = sum(enricher.actors[k].cost(n) for k, n in
                       {k: sum(p.platform == k for p in unread) for k in enricher.actors}.items() if n)
        print(f"Còn {len(unread)} profile cần Apify, ước tính ${estimate:.3f}")
        if not args.dry_run and args.max_usd > 0:
            r = enricher.enrich(unread, now.date(), 0.0, budget_usd=args.max_usd)
            spent = r.spent_usd
            print(r.note)

    readable = [p for p in profiles if p.enriched]
    j = judge(readable, match_keywords=cfg.match_keywords, rules=rules,
              detect_language=language_detector(frozenset(rules.wanted_langs)),
              target_countries=cfg.target_countries, locale_filter=cfg.locale_filter,
              gender_mode=cfg.gender_filter, name_gender=name_gender, exclude_agencies=cfg.exclude_agencies)
    print(f"Với Settings hiện tại (Match keywords: {', '.join(cfg.match_keywords)}): "
          f"{len(j.matched)} account đạt · bỏ {len(j.agencies)} agency · {j.dropped_locale} khác nước · "
          f"{j.dropped_gender} do giới tính · {len(readable) - len(j.matched) - len(j.agencies) - j.dropped_locale - j.dropped_gender} không có keyword"
          f" · {len(profiles) - len(readable)} chưa đọc được")
    for p in j.agencies:
        print(f"  agency: @{p.username} ({p.name})")
    for p, f in j.matched:
        print(f"  + @{p.username} ({p.platform}, {p.country or 'NA'}, {p.gender}) khớp ở {', '.join(f)}")
    if args.dry_run:
        print("(dry-run: chưa ghi gì)")
        return
    if j.matched:
        store.write_day(args.date, j.matched)
        print(f"Đã ghi {len(j.matched)} account vào tab {tab}")
    store.log_usage(now, now.date(), f"recheck-{tab}", 0, len(profiles), len(profiles), len(j.matched), spent)


if __name__ == "__main__":
    main()
