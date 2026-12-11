"""View or change the Settings tab.

  show               enabled countries, general settings, warnings (read-only)
  enable IT PL       tick Enabled for these country codes   (writes to the Sheet)
  disable AU         untick Enabled                          (writes to the Sheet)
  init               create the Settings tab if it doesn't exist yet (never rebuilds one)

Columns are found by name, so users may reorder them. Only the Enabled cells change.
Usage (from the repo root): .venv/bin/python .claude/skills/bio-filter/scripts/settings.py show"""

import sys

from _common import bad, config, ok, store, warn

TAB = "Settings"


def parse(cfg, grid):
    from biofilter.core.settings import parse_settings
    from biofilter.enrich.language import parse_language
    return parse_settings(grid, parse_language, match_keywords=cfg.match_keywords, platforms=cfg.platforms,
                          queries_per_run=cfg.queries_per_run, gender_filter=cfg.gender_filter,
                          locale_filter=cfg.locale_filter)


def show(cfg, ws) -> None:
    st = parse(cfg, ws.get_all_values())
    specs = {c.code: c for c in st.catalog}
    print(f"Nước đang bật ({len(st.enabled)}):")
    for code in st.enabled:
        c = specs[code]
        langs = ", ".join(c.languages) or "chỉ tiếng Anh: nhận qua cờ/thành phố/đầu số/tên miền"
        print(f"  {code}  {c.name:<22} ngôn ngữ: {langs}")
    print(f"Match keywords: {', '.join(st.match_keywords)} · Platforms: {', '.join(st.platforms)} · "
          f"Keywords per run: {st.queries_per_run} · Gender filter: {st.gender_filter} · "
          f"Locale filter: {'on' if st.locale_filter else 'off'}")
    print(f"Từ khoá tìm kiếm từ các nước đang bật: {len(st.queries)}")
    for w in st.warnings:
        warn(w)


def set_enabled(ws, codes: list[str], value: bool) -> None:
    from gspread.utils import rowcol_to_a1
    grid = ws.get_all_values()
    head = next((i for i, r in enumerate(grid) if "Enabled" in r and "Code" in r), None)
    if head is None:
        sys.exit("Không thấy dòng tiêu đề Enabled/Code trong tab Settings.")
    e_col, c_col = grid[head].index("Enabled"), grid[head].index("Code")
    rows = {r[c_col].strip().upper(): i for i, r in enumerate(grid) if i > head and len(r) > c_col}
    updates = []
    for code in codes:
        if code not in rows:
            bad(f"{code}: không có trong tab Settings (dùng mã ISO 2 chữ, ví dụ IT, PL)")
            continue
        i = rows[code]
        current = grid[i][e_col].upper() == "TRUE" if len(grid[i]) > e_col else False
        if current == value:
            ok(f"{code}: đã {'bật' if value else 'tắt'} sẵn")
            continue
        updates.append({"range": rowcol_to_a1(i + 1, e_col + 1), "values": [[value]]})
        ok(f"{code}: {'bật' if value else 'tắt'}")
    if updates:
        ws.batch_update(updates, value_input_option="USER_ENTERED")


def main(argv: list[str]) -> None:
    if not argv or argv[0] not in ("show", "enable", "disable", "init"):
        sys.exit(__doc__)
    cmd, codes = argv[0], [c.upper() for c in argv[1:]]
    cfg = config()
    s = store(cfg)
    titles = [w.title for w in s.book.worksheets()]
    if cmd == "init":
        if TAB in titles:
            ok("tab Settings đã có, không dựng lại (để giữ các ô người dùng đã sửa)")
            return
        from biofilter.store.settings_tab import write_settings_tab
        write_settings_tab(s.book, cfg.target_countries)
        ok(f"đã tạo tab Settings, bật sẵn: {', '.join(cfg.target_countries)}")
        return
    if TAB not in titles:
        sys.exit("Chưa có tab Settings: chạy 'settings.py init' trước.")
    ws = s.book.worksheet(TAB)
    if cmd in ("enable", "disable"):
        if not codes:
            sys.exit(f"Cần mã nước, ví dụ: settings.py {cmd} IT PL")
        set_enabled(ws, codes, cmd == "enable")
    show(cfg, ws)


if __name__ == "__main__":
    main(sys.argv[1:])
