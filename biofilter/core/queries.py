"""Which search phrases to run today.

Searching the same phrase daily returns the same top accounts — all duplicates after
a few days. So: least-recently-run first, and phrases that keep finding nothing new
take a rest.
"""

from dataclasses import dataclass, replace
from datetime import date


@dataclass(frozen=True)
class QueryStats:
    runs: int = 0
    new_hits: int = 0        # new matching accounts found, all time
    zero_streak: int = 0     # consecutive runs with no new match
    last_run: date | None = None

    @property
    def yield_per_run(self) -> float:
        return self.new_hits / self.runs if self.runs else 0.0


def load_queries(text: str) -> list[str]:
    seen, out = set(), []
    for line in text.splitlines():
        q = line.strip()
        if q and not q.startswith("#") and q.casefold() not in seen:
            seen.add(q.casefold())
            out.append(q)
    return out


def pick_queries(
    queries: list[str],
    stats: dict[str, QueryStats],
    today: date,
    limit: int,
    max_zero_streak: int = 3,
    rest_days: int = 14,
) -> list[str]:
    def resting(s: QueryStats) -> bool:
        return (
            s.zero_streak >= max_zero_streak
            and s.last_run is not None
            and (today - s.last_run).days < rest_days
        )

    eligible = [q for q in queries if not resting(stats.get(q, QueryStats()))]

    def key(q: str):
        s = stats.get(q, QueryStats())
        # never run → oldest run → best yield
        return (s.runs > 0, s.last_run or date.min, -s.yield_per_run)

    return sorted(eligible, key=key)[:limit]


def record_run(stats: QueryStats | None, new_hits: int, today: date) -> QueryStats:
    s = stats or QueryStats()
    return replace(
        s,
        runs=s.runs + 1,
        new_hits=s.new_hits + new_hits,
        zero_streak=0 if new_hits else s.zero_streak + 1,
        last_run=today,
    )
