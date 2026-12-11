"""How much has been used: Searlo/Brave requests this month, Apify this cycle, last runs,
enabled countries, Graph token. Read-only, costs nothing.

Usage (from the repo root): .venv/bin/python .claude/skills/bio-filter/scripts/status.py"""

from datetime import date

from _common import bad, config, graph_status, ok, store, warn

REQUESTS_PER_RUN = 6   # ~1 Searlo request per keyword, 6 keywords per run by default


def main() -> None:
    cfg = config()
    s = store(cfg)
    month = date.today().strftime("%Y-%m")
    tabs = {w.title: w for w in s.book.worksheets()}

    print(f"1. Lượt tìm kiếm tháng {month}")
    quota = tabs["_quota"].get_all_values()[1:] if "_quota" in tabs else []
    used = {r[1]: int(r[2] or 0) for r in quota if len(r) >= 3 and r[0] == month}
    for name, key, cap in [("searlo", cfg.searlo_api_key, cfg.searlo_monthly_cap),
                           ("brave", cfg.brave_api_key, cfg.brave_monthly_cap)]:
        if not key:
            continue
        n = used.get(name, 0)
        left = cap - n
        (ok if left > cap * 0.2 else warn)(
            f"{name}: {n}/{cap} lượt, còn {left} (~{max(left, 0) // REQUESTS_PER_RUN} lần chạy)")

    print("2. Apify (chu kỳ hiện tại)")
    if cfg.apify_token:
        from biofilter.sources.apify import ApifyClient
        try:
            u = ApifyClient(cfg.apify_token).usage()
            left = cfg.apify_cycle_cap_usd - u.used_usd
            (ok if left > 0.5 else warn)(f"đã dùng ${u.used_usd:.2f} / trần ${cfg.apify_cycle_cap_usd:.2f}, "
                                         f"còn ${left:.2f}; chu kỳ mới từ {u.cycle_end:%d-%m-%Y}")
        except Exception as e:
            bad(f"không đọc được: {type(e).__name__}")
    else:
        warn("không dùng Apify")

    print("3. Các lần chạy gần nhất (tab _usage)")
    if "_usage" in tabs:
        rows = tabs["_usage"].get_all_values()
        header, rows = rows[0], rows[1:]
        print("     " + " | ".join(header))
        for r in rows[-5:]:
            print("     " + " | ".join(r))
        if not rows:
            print("     (chưa có)")
    else:
        print("     (chưa có tab _usage: tool chưa chạy lần nào)")

    print("4. Nước đang bật (tab Settings)")
    if "Settings" in tabs:
        from biofilter.core.settings import parse_settings
        from biofilter.enrich.language import parse_language
        st = parse_settings(tabs["Settings"].get_all_values(), parse_language,
                            match_keywords=cfg.match_keywords, platforms=cfg.platforms,
                            queries_per_run=cfg.queries_per_run, gender_filter=cfg.gender_filter,
                            locale_filter=cfg.locale_filter)
        names = {c.code: c.name for c in st.catalog}
        ok(", ".join(f"{c} ({names.get(c, c)})" for c in st.enabled) or "không nước nào: dùng mặc định")
        for w in st.warnings:
            warn(w)
    else:
        warn("chưa có tab Settings")

    print("5. Token Graph API")
    graph_status(cfg)
    print(f"\nSheet: {s.url()}")


if __name__ == "__main__":
    main()
