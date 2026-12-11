"""Persistence. The Google Sheet IS the database:

  <dd-mm-yyyy>  one visible tab per day — the matching accounts found that day
  _seen         every account ever checked (link = dedup key), matched or not, so we
                never pay to look at it again
  _keywords     per-query stats that drive rotation
  _usage        one row per run, incl. Apify spend
  _quota        requests used per search engine per month (enforces monthly caps)

`MemoryStore` has the same interface for dry runs and tests. Moving to Postgres later
means one more implementation of this interface, nothing else.
"""

from datetime import date, datetime

from biofilter.core.queries import QueryStats
from biofilter.models import Profile

DAY_FORMAT = "%d-%m-%Y"


def day_tab_name(day: date) -> str:
    return day.strftime(DAY_FORMAT)


class MemoryStore:
    def __init__(self):
        self.seen: dict[str, bool] = {}
        self.days: dict[str, list[tuple[Profile, list[str]]]] = {}
        self.stats: dict[str, QueryStats] = {}
        self.usage: list[dict] = []
        self.quota: dict[tuple[str, str], int] = {}

    def settings_grid(self, default_enabled: list[str]) -> None:
        return None   # no Settings tab: built-in defaults

    def load_seen(self) -> set[str]:
        return set(self.seen)

    def load_stats(self) -> dict[str, QueryStats]:
        return dict(self.stats)

    def spent_on(self, day: date) -> float:
        return sum(u["apify_usd"] for u in self.usage if u["day"] == day)

    def write_day(self, day: date, results: list[tuple[Profile, list[str]]]) -> str:
        tab = day_tab_name(day)
        self.days.setdefault(tab, []).extend(results)
        return tab

    def add_seen(self, profiles: list[Profile], matched_urls: set[str], day: date) -> None:
        for p in profiles:
            self.seen[p.url] = p.url in matched_urls

    def save_stats(self, stats: dict[str, QueryStats]) -> None:
        self.stats = dict(stats)

    def log_usage(self, at: datetime, day: date, source: str, queries: int, raw: int,
                  new: int, matched: int, apify_usd: float) -> None:
        self.usage.append(dict(at=at, day=day, source=source, queries=queries, raw=raw,
                               new=new, matched=matched, apify_usd=apify_usd))

    def requests_used(self, source: str, month: str) -> int:
        return self.quota.get((source, month), 0)

    def add_requests(self, source: str, month: str, n: int) -> None:
        self.quota[(source, month)] = self.requests_used(source, month) + n

    def url(self) -> str:
        return "(dry-run: in memory)"
