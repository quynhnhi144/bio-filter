"""Apify actors as a secondary, budget-guarded source.

Three layers keep spend under the cycle cap (see core/budget.py for the maths):
  1. read real cycle usage from Apify before running; nothing left → skip, don't fail
  2. today's allowance = balance spread evenly over the days left in the cycle
  3. every actor call carries `maxItems` + `maxTotalChargeUsd`, so Apify itself stops
     at the limit even if our price estimate is wrong
Actual spend is measured as the usage delta, not estimated.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime

import requests

from biofilter.core.budget import daily_allowance, plan_calls
from biofilter.models import Profile

API_URL = "https://api.apify.com/v2"
MIN_ITEMS_PER_CALL = 10


@dataclass(frozen=True)
class ActorSpec:
    platform: str
    actor_id: str            # "owner~actor-name"
    input_template: dict     # "{query}" / "{limit}" placeholders get filled per call
    price_per_1000_usd: float


@dataclass(frozen=True)
class Usage:
    used_usd: float
    cycle_end: date


def fill_template(template, query: str, limit: int):
    if isinstance(template, dict):
        return {k: fill_template(v, query, limit) for k, v in template.items()}
    if isinstance(template, list):
        return [fill_template(v, query, limit) for v in template]
    if template == "{limit}":
        return limit
    if isinstance(template, str):
        return template.replace("{query}", query)
    return template


def _pick(d: dict, *keys: str) -> str:
    for k in keys:
        v = d.get(k)
        if isinstance(v, dict):  # TikTok bioLink comes as {"link": "..."}
            v = v.get("link") or v.get("url")
        if v:
            return str(v).strip()
    return ""


def profile_from_item(item: dict, platform: str, query: str) -> Profile | None:
    """Actors disagree on field names; accept the common spellings, user- or video-shaped."""
    author = item.get("authorMeta") or item.get("author") or {}
    if not isinstance(author, dict):
        author = {}
    username = _pick(item, "username", "userName", "uniqueId", "handle") or _pick(author, "name", "uniqueId", "username")
    if not username:
        return None
    return Profile(
        platform=platform,
        username=username.lstrip("@"),
        name=_pick(item, "fullName", "full_name", "nickname", "nickName", "displayName") or _pick(author, "nickName", "nickname"),
        bio=_pick(item, "biography", "bio", "signature") or _pick(author, "signature"),
        bio_link=_pick(item, "externalUrl", "external_url", "bioLink", "website") or _pick(author, "bioLink"),
        email=_pick(item, "publicEmail", "public_email", "businessEmail", "business_email", "email",
                    "contactEmail") or _pick(author, "email"),
        source="apify",
        query=query,
    )


class ApifyClient:
    def __init__(self, token: str, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.session.headers["Authorization"] = f"Bearer {token}"

    def usage(self) -> Usage:
        resp = self.session.get(f"{API_URL}/users/me/limits", timeout=30)
        resp.raise_for_status()
        data = resp.json()["data"]
        end = datetime.fromisoformat(data["monthlyUsageCycle"]["endAt"].replace("Z", "+00:00"))
        return Usage(used_usd=float(data["current"]["monthlyUsageUsd"]), cycle_end=end.date())

    def run_actor(self, actor_id: str, run_input: dict, max_items: int, max_charge_usd: float) -> list[dict]:
        resp = self.session.post(
            f"{API_URL}/acts/{actor_id}/run-sync-get-dataset-items",
            params={"maxItems": max_items, "maxTotalChargeUsd": f"{max_charge_usd:.4f}", "timeout": 280},
            json=run_input,
            timeout=300,
        )
        resp.raise_for_status()
        return resp.json()


@dataclass
class ApifyResult:
    profiles: list[Profile]
    spent_usd: float
    note: str


class ApifySource:
    name = "apify"

    def __init__(self, client: ApifyClient, actors: list[ActorSpec], cycle_cap_usd: float, queries_per_run: int):
        self.client = client
        self.actors = actors
        self.cycle_cap_usd = cycle_cap_usd
        self.queries_per_run = queries_per_run

    def collect(self, queries: list[str], today: date, spent_today_usd: float) -> ApifyResult:
        before = self.client.usage()
        allowance = daily_allowance(self.cycle_cap_usd, before.used_usd, spent_today_usd, today, before.cycle_end)
        status = f"đã dùng ${before.used_usd:.2f}/${self.cycle_cap_usd:.2f} chu kỳ này, hôm nay được ${allowance:.2f}"
        if allowance < 0.01 or not self.actors:
            return ApifyResult([], 0.0, f"Apify bỏ qua — {status}")

        per_actor = allowance / len(self.actors)
        profiles: list[Profile] = []
        errors: list[str] = []
        for actor in self.actors:
            wanted = min(self.queries_per_run, len(queries))
            calls, items = plan_calls(per_actor, actor.price_per_1000_usd, wanted, MIN_ITEMS_PER_CALL)
            for query in queries[:calls]:
                try:
                    rows = self.client.run_actor(
                        actor.actor_id,
                        fill_template(actor.input_template, query, items),
                        max_items=items,
                        max_charge_usd=per_actor / calls,
                    )
                except requests.RequestException as e:
                    errors.append(f"{actor.actor_id} '{query}': {e}")
                    continue
                profiles += [p for r in rows if (p := profile_from_item(r, actor.platform, query))]

        # Apify can lag a little in reporting usage; the per-call caps above still held.
        spent = max(0.0, self.client.usage().used_usd - before.used_usd)
        note = f"Apify: {len(profiles)} kết quả, tốn ${spent:.3f} — {status}"
        if errors:
            note += " | lỗi: " + "; ".join(errors)
        return ApifyResult(profiles, spent, note)


def actor_from_env(platform: str, actor_id: str, input_json: str, price: str) -> ActorSpec | None:
    if not actor_id:
        return None
    return ActorSpec(platform, actor_id, json.loads(input_json), float(price))
