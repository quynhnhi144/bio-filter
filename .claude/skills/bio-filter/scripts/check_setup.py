"""Read-only setup checklist: .env, Google Sheet, Settings tab, Apify, Graph token, GitHub Secrets.

Usage (from the repo root): .venv/bin/python .claude/skills/bio-filter/scripts/check_setup.py
Costs nothing: no search is run, Apify/Graph calls only read account info."""

import json
import shutil
import subprocess

from _common import REPO, bad, config, graph_status, ok, store, warn

REQUIRED = ["SHEET_ID", "GOOGLE_SERVICE_ACCOUNT_JSON"]
SEARCH = ["SEARLO_API_KEY", "BRAVE_API_KEY", "APIFY_TOKEN"]
OPTIONAL = ["IG_GRAPH_TOKEN", "IG_USER_ID"]


def main() -> None:
    cfg = config()

    print("1. File .env")
    for name, value in [("SHEET_ID", cfg.sheet_id), ("service account", cfg.service_account_info),
                        ("SEARLO_API_KEY", cfg.searlo_api_key), ("BRAVE_API_KEY", cfg.brave_api_key),
                        ("APIFY_TOKEN", cfg.apify_token), ("IG_GRAPH_TOKEN", cfg.ig_graph_token),
                        ("IG_USER_ID", cfg.ig_user_id)]:
        (ok if value else warn)(f"{name}: {'có' if value else 'trống'}")
    if not (cfg.searlo_api_key or cfg.brave_api_key or cfg.apify_token):
        bad("chưa có nguồn tìm kiếm nào (cần ít nhất một trong Searlo, Brave, Apify)")

    print("2. Google Sheet")
    if cfg.service_account_info:
        ok(f"service account: {cfg.service_account_info.get('client_email', '?')} "
           "(Sheet phải được share cho email này, quyền Editor)")
    try:
        s = store(cfg)
        ok(f"mở được Sheet '{s.book.title}'")
        tabs = [w.title for w in s.book.worksheets()]
        if "Settings" in tabs:
            ok("có tab Settings")
        else:
            warn("chưa có tab Settings: tạo bằng scripts/settings.py init hoặc lần chạy đầu tiên")
    except SystemExit as e:
        bad(str(e))
    except Exception as e:
        bad(f"không mở được Sheet: {type(e).__name__} {str(e)[:150]}")

    print("3. Apify")
    if cfg.apify_token:
        from biofilter.sources.apify import ApifyClient
        try:
            u = ApifyClient(cfg.apify_token).usage()
            ok(f"đã dùng ${u.used_usd:.2f} / trần ${cfg.apify_cycle_cap_usd:.2f}, chu kỳ hết ngày {u.cycle_end:%d-%m-%Y}")
        except Exception as e:
            bad(f"không đọc được mức dùng Apify: {type(e).__name__} {str(e)[:150]}")
    else:
        warn("không có APIFY_TOKEN: profile sẽ không được đọc lại (Portfolio/Email nhiều NA)")

    print("4. Instagram Graph API")
    graph_status(cfg)

    print(f"5. GitHub Secrets ({REPO})")
    if not shutil.which("gh"):
        warn("chưa cài gh (GitHub CLI): không kiểm tra được")
        return
    res = subprocess.run(["gh", "secret", "list", "--repo", REPO, "--json", "name"],
                         capture_output=True, text=True)
    if res.returncode:
        bad(f"gh secret list lỗi: {res.stderr.strip()[:150]} (đã gh auth login chưa?)")
        return
    have = {s["name"] for s in json.loads(res.stdout or "[]")}
    for name in REQUIRED:
        (ok if name in have else bad)(f"{name}: {'có' if name in have else 'THIẾU'}")
    if not have & set(SEARCH):
        bad("thiếu cả SEARLO_API_KEY, BRAVE_API_KEY và APIFY_TOKEN")
    for name in SEARCH + OPTIONAL:
        (ok if name in have else warn)(f"{name}: {'có' if name in have else 'không có'}")


if __name__ == "__main__":
    main()
