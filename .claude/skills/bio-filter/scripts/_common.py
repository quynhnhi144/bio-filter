"""Shared helpers for the skill scripts. Run them from the repository root with .venv/bin/python.

Nothing here prints a secret: only whether a key is set, and public facts (service-account
email, Sheet title, token type)."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.chdir(ROOT)   # config/countries.csv and relative key paths are found from here


def _repo() -> str:
    """owner/name of this clone's GitHub repo (a fork gets its own, not the original)."""
    import subprocess
    try:
        res = subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
                             capture_output=True, text=True)
    except FileNotFoundError:   # gh not installed
        return "?"
    return res.stdout.strip() or "?"


REPO = _repo()


def ok(msg: str) -> None:
    print(f"  ✅ {msg}")


def bad(msg: str) -> None:
    print(f"  ❌ {msg}")


def warn(msg: str) -> None:
    print(f"  ⚠️  {msg}")


def config():
    from biofilter.config import load_config
    return load_config()


def store(cfg):
    from biofilter.store.sheets import SheetStore
    if not cfg.sheet_id or not cfg.service_account_info:
        sys.exit("Thiếu SHEET_ID hoặc service account trong .env (docs/setup.md, bước 2).")
    return SheetStore(cfg.service_account_info, cfg.sheet_id)


def graph_status(cfg) -> None:
    """Token check via debug_token (free); prints the verdict, never the token."""
    from biofilter.enrich.ig_graph import InstagramGraph
    if not (cfg.ig_graph_token and cfg.ig_user_id):
        warn("Graph API chưa cấu hình (IG_GRAPH_TOKEN / IG_USER_ID): Instagram sẽ do Apify đọc")
        return
    graph = InstagramGraph(cfg.ig_graph_token, cfg.ig_user_id, cfg.graph_api_version)
    usable, warnings = graph.check()
    try:
        data = graph.session.get(f"{graph.base}/debug_token", timeout=30,
                                 params={"input_token": cfg.ig_graph_token,
                                         "access_token": cfg.ig_graph_token}).json().get("data") or {}
    except Exception:
        data = {}
    kind = data.get("type", "?")
    expiry = "không hết hạn" if not data.get("expires_at") else "có hạn"
    (ok if usable and not warnings else bad if not usable else warn)(
        f"Token Graph API: {'dùng được' if usable else 'KHÔNG dùng được'} (loại {kind}, {expiry})")
    for w in warnings:
        warn(w)
