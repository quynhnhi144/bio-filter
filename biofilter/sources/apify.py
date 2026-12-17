"""Apify actors as a secondary, budget-guarded source.

Three layers keep spend under the cycle cap (see core/budget.py for the maths):
  1. read real cycle usage from Apify before running; nothing left → skip, don't fail
  2. today's allowance = balance spread evenly over the days left in the cycle
  3. every actor call carries `maxItems` + `maxTotalChargeUsd`, so Apify itself stops
     at the limit even if our price estimate is wrong
Actual spend is measured as the usage delta, not estimated.
"""

import json
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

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
    # Some actors refuse a maxTotalChargeUsd below a floor (clockworks~tiktok-scraper: $0.50).
    # Cost is still bounded by maxItems × price; the floor only has to fit in the cycle.
    min_charge_usd: float = 0.0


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
        bio_link=_pick(item, "externalUrl", "external_url", "bioLink", "website") or _pick(author, "bioLink")
        or next((u.get("url") for u in item.get("externalUrls") or [] if isinstance(u, dict) and u.get("url")), ""),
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
        started = datetime.now(timezone.utc)
        try:
            resp = self.session.post(
                f"{API_URL}/acts/{actor_id}/run-sync-get-dataset-items",
                params={"maxItems": max_items, "maxTotalChargeUsd": f"{max_charge_usd:.4f}", "timeout": 280},
                json=run_input,
                timeout=300,
            )
        except (requests.ConnectionError, requests.Timeout):
            # The connection dropped but the run usually goes on and is paid for anyway
            # (17-12-2026: 24 TikTok profiles, $0.072, "connection reset"): take its results.
            items = self.finished_run_items(actor_id, started)
            if items is None:
                raise
            return items
        resp.raise_for_status()
        return resp.json()

    def finished_run_items(self, actor_id: str, since: datetime, wait_s: float = 300,
                           poll_s: float = 10) -> list[dict] | None:
        """Items of this actor's latest run if it started after `since` (ours) and succeeds
        within `wait_s`; None if there is no such run or it failed."""
        deadline = time.monotonic() + wait_s
        while True:
            try:
                run = self.session.get(f"{API_URL}/acts/{actor_id}/runs/last", timeout=30).json().get("data") or {}
            except (requests.RequestException, ValueError):
                return None
            started = run.get("startedAt", "")
            if not started or datetime.fromisoformat(started.replace("Z", "+00:00")) < since - timedelta(seconds=30):
                return None
            if run.get("status") == "SUCCEEDED":
                resp = self.session.get(f"{API_URL}/datasets/{run['defaultDatasetId']}/items",
                                        params={"clean": 1}, timeout=60)
                resp.raise_for_status()
                return resp.json()
            if run.get("status") not in ("READY", "RUNNING") or time.monotonic() > deadline:
                return None
            time.sleep(poll_s)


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
        committed = 0.0  # worst case of every call made so far
        for actor in self.actors:
            wanted = min(self.queries_per_run, len(queries))
            calls, items = plan_calls(per_actor, actor.price_per_1000_usd, wanted, MIN_ITEMS_PER_CALL)
            for query in queries[:calls]:
                charge = max(per_actor / calls, actor.min_charge_usd)
                if before.used_usd + committed + charge > self.cycle_cap_usd:
                    errors.append(f"{actor.actor_id}: cần trần tối thiểu ${actor.min_charge_usd:.2f}/lần, "
                                  f"chu kỳ không còn đủ, bỏ qua")
                    break
                committed += charge
                try:
                    rows = self.client.run_actor(
                        actor.actor_id,
                        fill_template(actor.input_template, query, items),
                        max_items=items,
                        max_charge_usd=charge,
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


def actor_from_env(platform: str, actor_id: str, input_json: str, price: str,
                   min_charge: str = "0") -> ActorSpec | None:
    if not actor_id:
        return None
    return ActorSpec(platform, actor_id, json.loads(input_json), float(price), float(min_charge or 0))


# --- enrichment: read real profiles for usernames another source found -------------

IG_PROFILE_ACTOR = "apify~instagram-profile-scraper"      # $2.60 / 1,000 profiles (Free tier, 12/2026)
TIKTOK_PROFILE_ACTOR = "clockworks~tiktok-profile-scraper"  # $3.00 / 1,000 results, 1 result per profile
CALL_OVERHEAD_USD = 0.002                                  # actor-start events and rounding


@dataclass(frozen=True)
class ProfileActor:
    platform: str
    actor_id: str
    price_per_1000_usd: float

    def run_input(self, usernames: list[str]) -> dict:
        if self.platform == "instagram":
            return {"usernames": usernames}
        return {"profiles": usernames, "resultsPerPage": 1, "profileScrapeSections": ["videos"]}

    def cost(self, n: int) -> float:
        return n * self.price_per_1000_usd / 1000 + CALL_OVERHEAD_USD


@dataclass
class EnrichResult:
    enriched: int
    spent_usd: float
    note: str


class ApifyEnricher:
    """Reads bio, website link and e-mail from the real profile page (Searlo/Google only
    sees what it indexed: often a post caption, never the website field). Profiles are
    taken in the given priority order until today's Apify allowance is used up."""

    name = "apify"

    def __init__(self, client: ApifyClient, actors: list[ProfileActor], cycle_cap_usd: float):
        self.client = client
        self.actors = {a.platform: a for a in actors}
        self.cycle_cap_usd = cycle_cap_usd

    def plan(self, profiles: list[Profile], allowance: float) -> dict[str, list[Profile]]:
        """Take profiles in order while the cost of all planned calls stays within allowance."""
        picked: dict[str, list[Profile]] = {}

        def cost(counts: dict[str, int]) -> float:
            return sum(self.actors[k].cost(n) for k, n in counts.items() if n)

        for p in profiles:
            if p.platform not in self.actors:
                continue
            counts = {k: len(v) for k, v in picked.items()}
            counts[p.platform] = counts.get(p.platform, 0) + 1
            if cost(counts) <= allowance:
                picked.setdefault(p.platform, []).append(p)
        return picked

    def enrich(self, profiles: list[Profile], today: date, spent_today_usd: float,
               budget_usd: float | None = None) -> EnrichResult:
        """`budget_usd`: spend up to this instead of today's share (one-off backfills);
        still never past the cycle cap."""
        if not profiles:
            return EnrichResult(0, 0.0, "Apify: không có account mới cần đọc profile")
        before = self.client.usage()
        if budget_usd is None:
            allowance = daily_allowance(self.cycle_cap_usd, before.used_usd, spent_today_usd, today, before.cycle_end)
        else:
            allowance = max(0.0, min(budget_usd, self.cycle_cap_usd - before.used_usd))
        status = f"đã dùng ${before.used_usd:.2f}/${self.cycle_cap_usd:.2f} chu kỳ này, lần này được ${allowance:.2f}"
        picked = self.plan(profiles, allowance)
        if not picked:
            return EnrichResult(0, 0.0, f"Apify bỏ qua đọc profile — {status}")

        done, errors = 0, []
        for platform, group in picked.items():
            actor = self.actors[platform]
            by_user = {p.username.lower(): p for p in group}
            try:
                rows = self.client.run_actor(actor.actor_id, actor.run_input([p.username for p in group]),
                                             max_items=len(group), max_charge_usd=actor.cost(len(group)))
            except requests.RequestException as e:
                errors.append(f"{actor.actor_id}: {e}")
                continue
            for row in rows:
                real = profile_from_item(row, platform, "")
                if real and (p := by_user.pop(real.username.lower(), None)):
                    # The real profile beats a search snippet, field by field.
                    p.name = real.name or p.name
                    p.bio = real.bio or p.bio
                    p.bio_link = real.bio_link or p.bio_link
                    p.email = real.email or p.email
                    p.enriched = True
                    done += 1

        spent = max(0.0, self.client.usage().used_usd - before.used_usd)
        wanted = len(profiles)
        note = f"Apify đọc profile: {done}/{wanted} account, tốn ${spent:.3f} — {status}"
        if done < wanted:
            note += f" (còn {wanted - done} account chưa đọc: account nào chưa khớp sẽ được đọc khi gặp lại)"
        if errors:
            note += " | lỗi: " + "; ".join(errors)
        return EnrichResult(done, spent, note)
