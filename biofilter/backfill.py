"""Fill NA cells of rows already in the Sheet by reading the real profiles.

Rows written before profile reading existed (or when the day's Apify share ran out)
have Portfolio / Email = NA. This reads those profiles — IG via Graph API (free) when
configured, otherwise Apify — and fills ONLY cells that are still NA. Status and
anything edited by hand are never touched.

    python -m biofilter.backfill --platform tiktok --max-usd 0.25
    python -m biofilter.backfill --tab 06-12-2026 --platform all --max-usd 0.5 --dry-run
"""

import argparse
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from biofilter.core.contact import clean_link, extract_email
from biofilter.core.links import INSTAGRAM, TIKTOK
from biofilter.models import Profile

NA = "NA"
FILLABLE = {"Portfolio (link on Bio)": "bio_link", "Email": "email", "Bio": "bio", "Account Name": "name"}
PLATFORM_OF = {"Instagram": INSTAGRAM, "TikTok": TIKTOK}
DAY_TAB = re.compile(r"\d{2}-\d{2}-\d{4}")


def rows_to_fill(values: list[list[str]], platforms: set[str]) -> list[tuple[int, Profile]]:
    """(sheet row number, profile) for rows whose Portfolio or Email is NA."""
    header = values[0]
    out = []
    for n, row in enumerate(values[1:], start=2):
        r = dict(zip(header, row + [""] * (len(header) - len(row))))
        platform = PLATFORM_OF.get(r.get("Platform", ""))
        if platform in platforms and r.get("Username") and NA in (r.get("Portfolio (link on Bio)"), r.get("Email")):
            out.append((n, Profile(platform, r["Username"])))
    return out


def cell_updates(header: list[str], row: list[str], n: int, p: Profile) -> list[dict]:
    """A1 updates for the cells of row `n` that are NA and now known."""
    p.bio_link = clean_link(p.bio_link)
    p.email = p.email or extract_email(p.name, p.bio)
    row = row + [""] * (len(header) - len(row))
    updates = []
    for col, attr in FILLABLE.items():
        if col in header and row[header.index(col)] in (NA, "") and getattr(p, attr):
            a1 = f"{chr(65 + header.index(col))}{n}"
            updates.append({"range": a1, "values": [[getattr(p, attr)]]})
    return updates


def main(argv: list[str] | None = None) -> None:
    from biofilter.config import load_config
    from biofilter.enrich.ig_graph import InstagramGraph, RateLimited, TokenError
    from biofilter.sources.apify import ApifyClient, ApifyEnricher
    from biofilter.store.sheets import SheetStore

    ap = argparse.ArgumentParser(description="Fill NA Portfolio/Email in existing tabs")
    ap.add_argument("--tab", help="one tab (dd-mm-yyyy); default: every day tab")
    ap.add_argument("--platform", choices=["tiktok", "instagram", "all"], default="all")
    ap.add_argument("--max-usd", type=float, default=0.25, help="Apify spend ceiling for this backfill")
    ap.add_argument("--dry-run", action="store_true", help="show what would be read, spend nothing")
    args = ap.parse_args(argv)

    cfg = load_config()
    store = SheetStore(cfg.service_account_info, cfg.sheet_id)
    platforms = {TIKTOK, INSTAGRAM} if args.platform == "all" else {args.platform}
    tabs = [ws for ws in store.book.worksheets()
            if (ws.title == args.tab if args.tab else DAY_TAB.fullmatch(ws.title))]

    graph = InstagramGraph(cfg.ig_graph_token, cfg.ig_user_id, cfg.graph_api_version) \
        if cfg.ig_graph_token and cfg.ig_user_id else None
    enricher = ApifyEnricher(ApifyClient(cfg.apify_token), cfg.apify_profile_actors, cfg.apify_cycle_cap_usd) \
        if cfg.apify_token else None
    now = datetime.now(ZoneInfo(cfg.timezone))
    if graph:
        usable, warnings = graph.check(now)
        for w in warnings:
            print(f"⚠️ {w}")
        graph = graph if usable else None
    budget, spent_total, filled_total = args.max_usd, 0.0, 0

    for ws in tabs:
        values = ws.get_all_values()
        if len(values) < 2:
            continue
        todo = rows_to_fill(values, platforms)
        print(f"{ws.title}: {len(todo)} dòng thiếu Portfolio/Email ({args.platform})")
        if args.dry_run or not todo:
            continue
        profiles = [p for _, p in todo]
        if graph:
            for p in profiles:
                if p.platform == INSTAGRAM:
                    try:
                        graph.enrich(p)
                    except RateLimited:
                        print("  Graph API: chạm giới hạn tốc độ, phần còn lại để Apify")
                        break
                    except TokenError as e:
                        print(f"  ⚠️ {e}")
                        graph = None
                        break
        unread = [p for p in profiles if not p.enriched]
        if enricher and unread and budget > 0.005:
            r = enricher.enrich(unread, now.date(), 0.0, budget_usd=budget)
            budget -= r.spent_usd
            spent_total += r.spent_usd
            print("  " + r.note)
        updates = [u for n, p in todo if p.enriched
                   for u in cell_updates(values[0], values[n - 1], n, p)]
        if updates:
            ws.batch_update(updates, value_input_option="RAW")
        filled = len({u["range"].lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for u in updates})
        filled_total += filled
        print(f"  đã điền {len(updates)} ô ở {filled} dòng; "
              f"{sum(p.enriched for p in profiles) - filled} profile đọc được nhưng không có thêm thông tin")
    if spent_total:  # count it against today's Apify share, like a normal run
        store.log_usage(now, now.date(), f"backfill-{args.platform}", 0, 0, 0, filled_total, spent_total)
    print(f"Xong: tốn ${spent_total:.3f} Apify")


if __name__ == "__main__":
    main()
