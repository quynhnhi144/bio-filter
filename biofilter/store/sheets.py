"""Google Sheets implementation of the store (see store/__init__.py for the tab layout).

The service account can't own files, so the user creates the Sheet and shares it
(Editor) with the service account's email; we only open it by id.
"""

from datetime import date, datetime

import gspread

from biofilter.core.links import INSTAGRAM
from biofilter.core.locale import TARGET_COUNTRIES
from biofilter.core.queries import QueryStats
from biofilter.models import Profile
from biofilter.store import day_tab_name

# Exactly the columns the user kept in the 03-12-2026 tab, in that order.
DAY_HEADER = ["Tên Account", "Username", "Nền tảng", "Link Account", "Bio", "Từ khoá tìm",
              "Gender", "Email", "Portfolio (link on Bio)", "Country"]
NA = "NA"
GENDER_LABELS = {"female": "Nữ", "male": "Nam", "unknown": "Chưa rõ"}
SEEN_HEADER = ["Link Account", "Nền tảng", "Username", "Khớp keyword", "Ngày gặp đầu tiên"]
KEYWORDS_HEADER = ["Từ khoá", "Số lần chạy", "Tổng UGC mới", "Lần chạy gần nhất", "Số lần liên tiếp không có mới"]
USAGE_HEADER = ["Thời gian", "Ngày", "Nguồn", "Số từ khoá", "Kết quả thô", "Mới (chưa có trong _seen)",
                "UGC mới", "Chi phí Apify (USD)"]
QUOTA_HEADER = ["Tháng", "Nguồn", "Lượt đã dùng"]

PLATFORM_LABELS = {INSTAGRAM: "Instagram", "tiktok": "TikTok"}
ISO = "%Y-%m-%d"


def day_row(p: Profile, fields: list[str]) -> list[str]:
    country = TARGET_COUNTRIES[p.country][0] if p.country in TARGET_COUNTRIES else p.country
    return [p.name or NA, p.username, PLATFORM_LABELS.get(p.platform, p.platform), p.url, p.bio or NA,
            p.query, GENDER_LABELS.get(p.gender, "Chưa rõ"), p.email or NA, p.bio_link or NA, country or NA]


class SheetStore:
    def __init__(self, service_account_info: dict, sheet_id: str):
        self.book = gspread.service_account_from_dict(service_account_info).open_by_key(sheet_id)

    def _tab(self, title: str, header: list[str], hidden: bool = False, index: int | None = None):
        try:
            return self.book.worksheet(title)
        except gspread.WorksheetNotFound:
            # 2 rows, not 1: Sheets refuses to freeze every row of a tab.
            ws = self.book.add_worksheet(title, rows=2, cols=len(header), index=index)
            ws.update(values=[header], range_name="A1")
            ws.freeze(rows=1)
            if hidden:
                ws.hide()
            return ws

    def load_seen(self) -> set[str]:
        return set(self._tab("_seen", SEEN_HEADER, hidden=True).col_values(1)[1:])

    def load_stats(self) -> dict[str, QueryStats]:
        rows = self._tab("_keywords", KEYWORDS_HEADER, hidden=True).get_all_values()[1:]
        stats = {}
        for q, runs, hits, last, streak, *_ in (r + [""] * 5 for r in rows):
            if q:
                stats[q] = QueryStats(
                    runs=int(runs or 0), new_hits=int(hits or 0), zero_streak=int(streak or 0),
                    last_run=datetime.strptime(last, ISO).date() if last else None,
                )
        return stats

    def spent_on(self, day: date) -> float:
        rows = self._tab("_usage", USAGE_HEADER, hidden=True).get_all_values()[1:]
        key = day.strftime(ISO)
        return sum(float(r[7] or 0) for r in rows if len(r) > 7 and r[1] == key)

    def write_day(self, day: date, results: list[tuple[Profile, list[str]]]) -> str:
        # Newest day first; a second run on the same day appends to that day's tab.
        tab = day_tab_name(day)
        ws = self._tab(tab, DAY_HEADER, index=0)
        if ws.row_values(1) != DAY_HEADER:  # a tab made before the columns changed
            ws.update(values=[DAY_HEADER], range_name="A1")
        if results:
            ws.append_rows([day_row(p, fields) for p, fields in results], value_input_option="RAW")
        return tab

    def add_seen(self, profiles: list[Profile], matched_urls: set[str], day: date) -> None:
        if profiles:
            self._tab("_seen", SEEN_HEADER, hidden=True).append_rows([
                [p.url, p.platform, p.username, "x" if p.url in matched_urls else "", day.strftime(ISO)]
                for p in profiles
            ], value_input_option="RAW")

    def save_stats(self, stats: dict[str, QueryStats]) -> None:
        ws = self._tab("_keywords", KEYWORDS_HEADER, hidden=True)
        rows = [[q, s.runs, s.new_hits, s.last_run.strftime(ISO) if s.last_run else "", s.zero_streak]
                for q, s in sorted(stats.items())]
        ws.clear()
        ws.update(values=[KEYWORDS_HEADER] + rows, range_name="A1")

    def log_usage(self, at: datetime, day: date, source: str, queries: int, raw: int,
                  new: int, matched: int, apify_usd: float) -> None:
        self._tab("_usage", USAGE_HEADER, hidden=True).append_row(
            [at.strftime("%Y-%m-%d %H:%M"), day.strftime(ISO), source, queries, raw, new, matched,
             round(apify_usd, 4)],
            value_input_option="RAW",
        )

    def _quota_row(self, source: str, month: str):
        ws = self._tab("_quota", QUOTA_HEADER, hidden=True)
        for i, r in enumerate(ws.get_all_values()[1:], start=2):
            if len(r) >= 3 and r[0] == month and r[1] == source:
                return ws, i, int(r[2] or 0)
        return ws, None, 0

    def requests_used(self, source: str, month: str) -> int:
        return self._quota_row(source, month)[2]

    def add_requests(self, source: str, month: str, n: int) -> None:
        ws, row, used = self._quota_row(source, month)
        if row:
            ws.update_cell(row, 3, used + n)
        else:
            ws.append_row([month, source, n], value_input_option="RAW")

    def url(self) -> str:
        return self.book.url
