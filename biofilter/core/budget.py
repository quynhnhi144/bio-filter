"""Apify spend rules: never pass the cycle cap, spread what's left evenly over the days."""

from datetime import date


def daily_allowance(
    cycle_cap_usd: float,
    cycle_used_usd: float,
    spent_today_usd: float,
    today: date,
    cycle_end: date,
) -> float:
    """USD still allowed today.

    Today's share is fixed from the balance as it stood this morning, so pressing the
    button five times in one day can't eat tomorrow's money. Skipped days roll over
    because the morning balance simply stays higher.
    """
    remaining = max(0.0, cycle_cap_usd - cycle_used_usd)
    days_left = max(1, (cycle_end - today).days + 1)  # today counts
    todays_share = (remaining + spent_today_usd) / days_left
    return max(0.0, min(remaining, todays_share - spent_today_usd))


def items_affordable(budget_usd: float, price_per_1000_usd: float) -> int:
    if budget_usd <= 0 or price_per_1000_usd <= 0:
        return 0
    return int(budget_usd / price_per_1000_usd * 1000)


def plan_calls(budget_usd: float, price_per_1000_usd: float, wanted_calls: int, min_items: int) -> tuple[int, int]:
    """(calls, items_per_call). Fewer, bigger calls beat many that return 2 results each."""
    total = items_affordable(budget_usd, price_per_1000_usd)
    calls = min(wanted_calls, total // min_items) if min_items > 0 else wanted_calls
    if calls <= 0:
        return 0, 0
    return calls, total // calls
