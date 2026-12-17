"""Google Sheets implementation of the store (see store/__init__.py for the tab layout).

The service account can't own files, so the user creates the Sheet and shares it
(Editor) with the service account's email; we only open it by id.
"""

from datetime import date, datetime

import gspread

from biofilter.core.links import INSTAGRAM
from biofilter.core.queries import QueryStats
from biofilter.models import Profile
from biofilter.store import day_tab_name
from biofilter.store.settings_tab import SETTINGS_TAB, country_name, upgrade_settings_tab, write_settings_tab

# Everything written to the Sheet is English (user rule). Columns as kept in the 03-12-2026 tab.
DAY_HEADER = ["Account Name", "Username", "Platform", "Link Account", "Bio", "Search Keyword",
              "Gender", "Email", "Portfolio (link on Bio)", "Country", "Status"]
# Status is set by hand in the Sheet; apps-script/Code.gs copies "Approved" rows to APPROVED_TAB.
STATUS_VALUES = ["New", "Discussing", "Approved"]   # Discussing: in talks with the account
LINK_COL = "Link Account"   # one per row, never empty: used to count filled rows
APPROVED_TAB = "Approved UGC Users"
PINNED_TABS = (APPROVED_TAB, "Settings")   # always the first tabs, in this order
# Status colours (background, text): light red / blue / green, readable in the dropdown chip.
STATUS_COLORS = {"New": ("#F4CCCC", "#990000"), "Discussing": ("#CFE2F3", "#1155CC"),
                 "Approved": ("#D9EAD3", "#274E13")}


# Layout copied from the user's own formatting of the 06-12-2026 tab: thin borders, vertical
# middle, wrapped text, these column widths. Short categorical columns are centred.
COLUMN_WIDTHS = {"Account Name": 114, "Link Account": 185, "Bio": 262}
DEFAULT_WIDTH = 100
CENTERED = {"Platform", "Gender", "Country", "Status", "Approved At", "From Tab"}


def _rgb(hex_color: str) -> dict:
    h = hex_color.lstrip("#")
    return {k: int(h[i:i + 2], 16) / 255 for k, i in (("red", 0), ("green", 2), ("blue", 4))}
NA = "NA"
GENDER_LABELS = {"female": "Female", "male": "Male", "unknown": "Unknown"}
SEEN_HEADER = ["Link Account", "Platform", "Username", "Matched Keyword", "First Seen"]
KEYWORDS_HEADER = ["Keyword", "Runs", "New UGC Total", "Last Run", "Runs Without New In A Row"]
USAGE_HEADER = ["Time", "Date", "Source", "Keywords", "Raw Results", "New (not in _seen)",
                "New UGC", "Apify Cost (USD)"]
QUOTA_HEADER = ["Month", "Source", "Requests Used"]

PLATFORM_LABELS = {INSTAGRAM: "Instagram", "tiktok": "TikTok"}
ISO = "%Y-%m-%d"


def day_row(p: Profile, fields: list[str]) -> list[str]:
    country = country_name(p.country)
    return [p.name or NA, p.username, PLATFORM_LABELS.get(p.platform, p.platform), p.url, p.bio or NA,
            p.query, GENDER_LABELS.get(p.gender, GENDER_LABELS["unknown"]), p.email or NA, p.bio_link or NA, country or NA,
            STATUS_VALUES[0]]


def merge_header(existing: list[str]) -> tuple[list[str], list[str]]:
    """Columns are found by NAME, so the user may reorder them or add their own anywhere.
    Returns (header to use, our columns that are missing and get appended at the end)."""
    current = [h.strip() for h in existing]
    while current and not current[-1]:
        current.pop()
    if not current:
        return list(DAY_HEADER), list(DAY_HEADER)
    missing = [h for h in DAY_HEADER if h not in current]
    return current + missing, missing


def row_for(header: list[str], p: Profile, fields: list[str]) -> list[str]:
    """`day_row` laid out under `header`; the user's own columns stay empty."""
    values = dict(zip(DAY_HEADER, day_row(p, fields)))
    return [values.get(h, "") for h in header]


def _col_letter(index0: int) -> str:
    return gspread.utils.rowcol_to_a1(1, index0 + 1)[:-1]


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

    def settings_grid(self, default_enabled: list[str]) -> list[list[str]]:
        """The Settings tab as strings; created with the catalog the first time."""
        try:
            ws = self.book.worksheet(SETTINGS_TAB)
        except gspread.WorksheetNotFound:
            write_settings_tab(self.book, default_enabled)
            ws = self.book.worksheet(SETTINGS_TAB)
        grid = ws.get_all_values()
        # a newer version's settings rows (e.g. "Exclude agencies"): added in place
        if upgrade_settings_tab(self.book, grid):
            grid = ws.get_all_values()
        return grid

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
        # Pinned tabs (Approved, Settings) stay in front; the newest day goes right after them.
        titles = [w.title for w in self.book.worksheets()]
        pinned = next((i for i, t in enumerate(titles) if t not in PINNED_TABS), len(titles))
        ws = self._tab(tab, DAY_HEADER, index=pinned)
        header = self.ensure_columns(ws)
        if results:
            ws.append_rows([row_for(header, p, fields) for p, fields in results],
                           value_input_option="RAW", table_range="A1")
        self.ensure_status(ws, header)
        self.format_tab(ws)
        return tab

    def ensure_columns(self, ws) -> list[str]:
        """Never rewrite or reorder the user's header: only append our missing columns."""
        existing = ws.row_values(1)
        header, missing = merge_header(existing)
        if missing:
            if ws.col_count < len(header):
                ws.add_cols(len(header) - ws.col_count)
            start = len(header) - len(missing)
            ws.update(values=[missing], range_name=f"{_col_letter(start)}1")
        return header

    def _filled_rows(self, ws, header: list[str]) -> int:
        """Header + data rows, counted on the Link column (wherever it is now)."""
        return max(len(ws.col_values(header.index(LINK_COL) + 1)), 1)

    def _without_filter(self, ws, change) -> None:
        """Sheets silently ignores formatting inside an active filter's range. Lift the
        filter, apply `change`, then put it back with the same criteria over all columns."""
        meta = self.book.fetch_sheet_metadata({"fields": "sheets(properties(sheetId),basicFilter)"})
        bf = next((sh.get("basicFilter") for sh in meta["sheets"] if sh["properties"]["sheetId"] == ws.id), None)
        if bf:
            self.book.batch_update({"requests": [{"clearBasicFilter": {"sheetId": ws.id}}]})
        try:
            change()
        finally:
            if bf:
                spec = {k: v for k, v in bf.items() if k in ("filterSpecs", "sortSpecs")}
                self.book.batch_update({"requests": [{"setBasicFilter": {"filter": {
                    "range": {"sheetId": ws.id, "startRowIndex": 0, "startColumnIndex": 0,
                              "endColumnIndex": ws.col_count}, **spec}}}]})

    def format_tab(self, ws) -> None:
        """Borders, alignment, wrapping and column widths for every filled row."""
        header = [h.strip() for h in ws.row_values(1)]
        rows = self._filled_rows(ws, header) if LINK_COL in header else max(len(ws.col_values(1)), 1)
        cols = len(header)
        sid = ws.id
        grid = {"sheetId": sid, "startRowIndex": 0, "endRowIndex": rows, "startColumnIndex": 0, "endColumnIndex": cols}
        line = {"style": "SOLID", "colorStyle": {"rgbColor": {}}}
        requests = [
            {"repeatCell": {"range": grid, "cell": {"userEnteredFormat": {
                "verticalAlignment": "MIDDLE", "horizontalAlignment": "LEFT", "wrapStrategy": "WRAP"}},
                "fields": "userEnteredFormat(verticalAlignment,horizontalAlignment,wrapStrategy)"}},
            {"updateBorders": {"range": grid, **{side: line for side in
                ("top", "bottom", "left", "right", "innerHorizontal", "innerVertical")}}},
        ]
        for i, name in enumerate(header):
            if name in CENTERED:
                requests.append({"repeatCell": {"range": {**grid, "startColumnIndex": i, "endColumnIndex": i + 1},
                                                "cell": {"userEnteredFormat": {"horizontalAlignment": "CENTER"}},
                                                "fields": "userEnteredFormat.horizontalAlignment"}})
            requests.append({"updateDimensionProperties": {
                "range": {"sheetId": sid, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1},
                "properties": {"pixelSize": COLUMN_WIDTHS.get(name, DEFAULT_WIDTH)}, "fields": "pixelSize"}})
        self._without_filter(ws, lambda: self.book.batch_update({"requests": requests}))

    def ensure_status(self, ws, header: list[str] | None = None) -> None:
        """"New" in empty Status cells of filled rows, plus the New/Discussing/Approved
        dropdown and colours, on the Status column wherever the user has moved it."""
        header = header or self.ensure_columns(ws)
        idx = header.index("Status")                    # 0-based
        rows = self._filled_rows(ws, header)            # header + data rows
        status = ws.col_values(idx + 1)[1:rows]
        status += [""] * (rows - 1 - len(status))
        if "" in status:
            col = _col_letter(idx)
            ws.update(values=[[v or STATUS_VALUES[0]] for v in status],
                      range_name=f"{col}2:{col}{rows}", value_input_option="RAW")
        self._color_status(ws, idx)
        self._without_filter(ws, lambda: self.book.batch_update({"requests": [{"setDataValidation": {
            "range": {"sheetId": ws.id, "startRowIndex": 1,
                      "startColumnIndex": idx, "endColumnIndex": idx + 1},
            "rule": {"condition": {"type": "ONE_OF_LIST",
                                   "values": [{"userEnteredValue": v} for v in STATUS_VALUES]},
                     "strict": True, "showCustomUi": True},
        }}]}))

    def _color_status(self, ws, idx: int) -> None:
        """One conditional-format rule per status on the Status column. Our old rules are
        replaced, so re-running never piles up duplicates; the user's own rules are kept."""
        meta = self.book.fetch_sheet_metadata({"fields": "sheets(properties(sheetId),conditionalFormats)"})
        rules = next((sh.get("conditionalFormats", []) for sh in meta["sheets"]
                      if sh["properties"]["sheetId"] == ws.id), [])

        def ours(rule) -> bool:
            cond = rule.get("booleanRule", {}).get("condition", {})
            # any column: if the user moved Status, the old rule moved with it or went stale
            return cond.get("type") == "TEXT_EQ" and \
                cond.get("values", [{}])[0].get("userEnteredValue") in STATUS_COLORS

        requests = [{"deleteConditionalFormatRule": {"sheetId": ws.id, "index": i}}
                    for i in reversed(range(len(rules))) if ours(rules[i])]
        status_range = {"sheetId": ws.id, "startRowIndex": 1,
                        "startColumnIndex": idx, "endColumnIndex": idx + 1}
        for value, (bg, fg) in STATUS_COLORS.items():
            requests.append({"addConditionalFormatRule": {"index": 0, "rule": {
                "ranges": [status_range],
                "booleanRule": {"condition": {"type": "TEXT_EQ", "values": [{"userEnteredValue": value}]},
                                "format": {"backgroundColor": _rgb(bg),
                                           "textFormat": {"foregroundColor": _rgb(fg), "bold": True}}}}}})
        self.book.batch_update({"requests": requests})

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
