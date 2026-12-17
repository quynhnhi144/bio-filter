"""The "Settings" tab: what non-coders can change without touching code.

Layout (all English, like everything in the Sheet):
  row 1     title + how to use
  rows 2-7  general settings: label · value (dropdown) · what it does
  row 9     header of the country catalog (found by its "Enabled"/"Code" cells, not its number)
  row 10+   one row per country (config/countries.csv); tick "Enabled" to target it

Budget caps and API keys are deliberately NOT here: they stay in GitHub Secrets.
"""

import csv
from functools import lru_cache
from pathlib import Path

SETTINGS_TAB = "Settings"


def _catalog_path() -> Path:
    """config/countries.csv: from the working directory (GitHub Actions runs in the repo and
    installs the package non-editable, so __file__ is in site-packages), else next to the code."""
    for path in (Path.cwd() / "config" / "countries.csv",
                 Path(__file__).resolve().parents[2] / "config" / "countries.csv"):
        if path.is_file():
            return path
    raise FileNotFoundError("config/countries.csv not found: run from the repository folder")


CATALOG = _catalog_path()

TITLE = "Bio Filter Settings"
HOW_TO = ("Tick Enabled to target a country. Every cell can be edited (comma-separated lists). "
          "Changes apply from the next run. API keys and budget limits are not here.")
# (label, default, allowed values or None for free text, help)
GENERAL = [
    ("Match keywords", "UGC", None,
     "Keep an account only if one of these words (comma-separated) is in its name, username, bio or bio link."),
    ("Platforms", "Instagram, TikTok", ["Instagram, TikTok", "Instagram", "TikTok"], "Where to search."),
    ("Keywords per run", "6", [str(n) for n in range(1, 11)],
     "Search keywords used per run. Each uses about 1 of the 500 monthly Searlo requests."),
    ("Gender filter", "off", ["off", "not_male", "female", "not_female", "male"],
     "off = keep everyone (Gender column only) · not_male = women + unknown · female = women only · "
     "not_female = men + unknown · male = men only."),
    ("Locale filter", "on", ["on", "off"],
     "on = drop accounts clearly outside the enabled countries and languages · off = keep all."),
    ("Exclude agencies", "on", ["on", "off"],
     "on = drop agencies and creator platforms (\"UGC Agency\", \"we connect brands & creators\") · "
     "off = keep them. Creators who only mention their agency are kept."),
]
# Help texts written by older versions: replaced on upgrade (anything else was the user's).
OLD_HELP = {"Gender filter": ["off = keep everyone (Gender column only) · not_male = women + unknown · "
                              "female = women only."]}
HEADER_ROW = 2 + len(GENERAL) + 1   # 9
COUNTRY_HEADER = ["Enabled", "Code", "Country", "Languages", "Country words", "Cities", "Phone",
                  "Domain", "Search keywords", "Notes"]
WIDTHS = {"Enabled": 70, "Code": 55, "Country": 150, "Languages": 150, "Country words": 260,
          "Cities": 260, "Phone": 65, "Domain": 70, "Search keywords": 300, "Notes": 320}
CENTERED = {"Enabled", "Code", "Phone", "Domain"}
ENABLED_BG = "#D9EAD3"
HEADER_BG = "#D9D9D9"
LABEL_BG = "#EFEFEF"
VALUE_BG = "#FFF2CC"


@lru_cache(maxsize=1)
def _catalog_names() -> dict[str, str]:
    with CATALOG.open(encoding="utf-8") as fh:
        return {r["Code"]: r["Country"] for r in csv.DictReader(fh)}


def country_name(code: str) -> str:
    """"IT" → "Italy" for any catalog country; the code itself if unknown."""
    if not code:
        return ""
    try:
        return _catalog_names().get(code, code)
    except OSError:
        return code


def catalog_rows(enabled: list[str], path: Path = CATALOG) -> list[list]:
    """Sheet rows for the catalog: enabled countries first (in `enabled` order), then A–Z."""
    with path.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    order = {c: i for i, c in enumerate(enabled)}
    rows.sort(key=lambda r: (r["Code"] not in order, order.get(r["Code"], 0), r["Country"]))
    return [[r["Code"] in order] + [r[h] for h in COUNTRY_HEADER[1:]] for r in rows]


def _rgb(hex_color: str) -> dict:
    h = hex_color.lstrip("#")
    return {k: int(h[i:i + 2], 16) / 255 for k, i in (("red", 0), ("green", 2), ("blue", 4))}


def write_settings_tab(book, enabled: list[str]) -> None:
    """Create (or rebuild) the Settings tab with the catalog and the general settings."""
    import gspread

    rows = catalog_rows(enabled)
    n_rows, n_cols = HEADER_ROW + len(rows), len(COUNTRY_HEADER)
    try:
        ws = book.worksheet(SETTINGS_TAB)
        ws.clear()
        book.batch_update({"requests": [{"setBasicFilter": {"filter": {"range": {"sheetId": ws.id}}}},
                                        {"clearBasicFilter": {"sheetId": ws.id}}]})
        ws.resize(rows=n_rows, cols=n_cols)
    except gspread.WorksheetNotFound:
        ws = book.add_worksheet(SETTINGS_TAB, rows=n_rows, cols=n_cols)
        # new tab: right after the Approved tab (or first). An existing tab stays wherever
        # the user put it; day tabs are always inserted after both pinned tabs.
        titles = [w.title for w in book.worksheets()]
        want = 1 if titles and titles[0] == "Approved UGC Users" else 0
        if titles.index(SETTINGS_TAB) != want:
            ws.update_index(want)

    top = [[TITLE, "", "", HOW_TO]] + [[label, "", value, help_] for label, value, _, help_ in GENERAL] + [[]]
    ws.update(values=top + [COUNTRY_HEADER] + rows, range_name="A1", value_input_option="RAW")

    sid = ws.id

    def rng(r0, r1, c0, c1):
        return {"sheetId": sid, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": c0, "endColumnIndex": c1}

    def fmt(r, fields, **f):
        return {"repeatCell": {"range": r, "cell": {"userEnteredFormat": f}, "fields": fields}}

    table = rng(HEADER_ROW - 1, n_rows, 0, n_cols)
    line = {"style": "SOLID", "colorStyle": {"rgbColor": {}}}
    req = [
        {"updateSheetProperties": {"properties": {"sheetId": sid, "tabColorStyle": {"rgbColor": _rgb("#6D9EEB")},
                                                  "gridProperties": {"frozenRowCount": HEADER_ROW,
                                                                     "frozenColumnCount": 3}},
                                   "fields": "tabColorStyle,gridProperties(frozenRowCount,frozenColumnCount)"}},
        # title row: A1:C1 title, D1:J1 how to use
        {"mergeCells": {"range": rng(0, 1, 0, 3), "mergeType": "MERGE_ALL"}},
        {"mergeCells": {"range": rng(0, 1, 3, n_cols), "mergeType": "MERGE_ALL"}},
        fmt(rng(0, 1, 0, 3), "userEnteredFormat(textFormat,verticalAlignment)",
            textFormat={"bold": True, "fontSize": 14}, verticalAlignment="MIDDLE"),
        fmt(rng(0, 1, 3, n_cols), "userEnteredFormat(textFormat,wrapStrategy,verticalAlignment)",
            textFormat={"italic": True, "foregroundColor": _rgb("#666666")}, wrapStrategy="WRAP",
            verticalAlignment="MIDDLE"),
        {"updateDimensionProperties": {"range": {"sheetId": sid, "dimension": "ROWS", "startIndex": 0, "endIndex": 1},
                                       "properties": {"pixelSize": 36}, "fields": "pixelSize"}},
        # catalog: clip long lists so every country stays one line; click a cell to read it all
        fmt(table, "userEnteredFormat(verticalAlignment,horizontalAlignment,wrapStrategy)",
            verticalAlignment="MIDDLE", horizontalAlignment="LEFT", wrapStrategy="CLIP"),
        fmt(rng(HEADER_ROW - 1, HEADER_ROW, 0, n_cols), "userEnteredFormat(textFormat,backgroundColor)",
            textFormat={"bold": True}, backgroundColor=_rgb(HEADER_BG)),
        {"updateBorders": {"range": table, **{s: line for s in
                           ("top", "bottom", "left", "right", "innerHorizontal", "innerVertical")}}},
        {"setDataValidation": {"range": rng(HEADER_ROW, n_rows, 0, 1),
                               "rule": {"condition": {"type": "BOOLEAN"}, "strict": True}}},
        {"addConditionalFormatRule": {"index": 0, "rule": {
            "ranges": [rng(HEADER_ROW, n_rows, 0, n_cols)],
            "booleanRule": {"condition": {"type": "CUSTOM_FORMULA",
                                          "values": [{"userEnteredValue": f"=$A{HEADER_ROW + 1}=TRUE"}]},
                            "format": {"backgroundColor": _rgb(ENABLED_BG), "textFormat": {"bold": True}}}}}},
        {"setBasicFilter": {"filter": {"range": table}}},
    ]
    for i, name in enumerate(COUNTRY_HEADER):
        if name in CENTERED:
            req.append(fmt(rng(HEADER_ROW - 1, n_rows, i, i + 1), "userEnteredFormat.horizontalAlignment",
                           horizontalAlignment="CENTER"))
        req.append({"updateDimensionProperties": {
            "range": {"sheetId": sid, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1},
            "properties": {"pixelSize": WIDTHS[name]}, "fields": "pixelSize"}})
    req += _general_requests(sid, list(zip(range(1, 1 + len(GENERAL)), GENERAL)), n_cols)
    book.batch_update({"requests": req})


def _general_requests(sid: int, placed: list[tuple[int, tuple]], n_cols: int) -> list[dict]:
    """Format general settings rows, given as (0-based sheet row, GENERAL entry): label A:B
    (grey, bold) · value C (yellow, dropdown) · help D:J (grey text)."""
    def rng(r0, r1, c0, c1):
        return {"sheetId": sid, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": c0, "endColumnIndex": c1}

    def fmt(r, fields, **f):
        return {"repeatCell": {"range": r, "cell": {"userEnteredFormat": f}, "fields": fields}}

    line = {"style": "SOLID", "colorStyle": {"rgbColor": {}}}
    req = []
    for r, (_, _, allowed, _) in placed:
        req += [
            {"mergeCells": {"range": rng(r, r + 1, 0, 2), "mergeType": "MERGE_ALL"}},
            {"mergeCells": {"range": rng(r, r + 1, 3, n_cols), "mergeType": "MERGE_ALL"}},
            fmt(rng(r, r + 1, 0, 2), "userEnteredFormat(textFormat,backgroundColor,verticalAlignment)",
                textFormat={"bold": True}, backgroundColor=_rgb(LABEL_BG), verticalAlignment="MIDDLE"),
            fmt(rng(r, r + 1, 2, 3), "userEnteredFormat(backgroundColor,horizontalAlignment,verticalAlignment)",
                backgroundColor=_rgb(VALUE_BG), horizontalAlignment="CENTER", verticalAlignment="MIDDLE"),
            fmt(rng(r, r + 1, 3, n_cols), "userEnteredFormat(textFormat,verticalAlignment)",
                textFormat={"foregroundColor": _rgb("#666666")}, verticalAlignment="MIDDLE"),
            {"updateBorders": {"range": rng(r, r + 1, 0, 3), **{s: line for s in ("top", "bottom", "left", "right")}}},
        ]
        if allowed:
            req.append({"setDataValidation": {"range": rng(r, r + 1, 2, 3), "rule": {
                "condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": v} for v in allowed]},
                "strict": True, "showCustomUi": True}}})
    return req


def settings_upgrade(grid: list[list[str]]) -> tuple[int, list[tuple], list[tuple[int, str]]] | None:
    """What an existing tab lacks, from its values: (0-based row to insert new settings at,
    missing GENERAL entries, [(row, new help)] for help texts still an older version's).
    None if it is up to date (or has no catalog header to anchor on)."""
    header = next((i for i, r in enumerate(grid) if "Enabled" in r and "Code" in r), None)
    if header is None:
        return None
    labels = {r[0].strip(): i for i, r in enumerate(grid[:header]) if r and r[0].strip()}
    missing = [g for g in GENERAL if g[0] not in labels]
    stale = [(labels[g[0]], g[3]) for g in GENERAL
             if g[0] in labels and len(grid[labels[g[0]]]) > 3
             and grid[labels[g[0]]][3].strip() in OLD_HELP.get(g[0], [])]
    if not missing and not stale:
        return None
    known = [labels[g[0]] for g in GENERAL if g[0] in labels]
    return (max(known) + 1 if known else 1), missing, stale


def upgrade_settings_tab(book, grid: list[list[str]]) -> bool:
    """Bring an existing tab up to date without rebuilding it: insert the general settings
    it lacks under the last one, replace help texts still an older version's, refresh the
    dropdowns. The user's values and the country catalog are untouched. True if changed."""
    plan = settings_upgrade(grid)
    if plan is None:
        return False
    at, missing, stale = plan
    ws = book.worksheet(SETTINGS_TAB)
    sid, n_cols = ws.id, max(len(COUNTRY_HEADER), ws.col_count)
    if missing:
        book.batch_update({"requests": [{"insertDimension": {
            "range": {"sheetId": sid, "dimension": "ROWS", "startIndex": at, "endIndex": at + len(missing)},
            "inheritFromBefore": True}}]})
    shift = lambda row: row + len(missing) if row >= at else row   # noqa: E731 (rows below the insert moved)
    values = [{"range": f"A{at + 1 + k}:D{at + 1 + k}", "values": [[label, "", value, help_]]}
              for k, (label, value, _, help_) in enumerate(missing)]
    values += [{"range": f"D{shift(row) + 1}", "values": [[help_]]} for row, help_ in stale]
    ws.batch_update(values, value_input_option="RAW")

    header = next(i for i, r in enumerate(grid) if "Enabled" in r and "Code" in r)
    labels = {r[0].strip(): shift(i) for i, r in enumerate(grid[:header]) if r and r[0].strip()}
    labels.update({g[0]: at + k for k, g in enumerate(missing)})
    req = _general_requests(sid, [(labels[g[0]], g) for g in GENERAL], n_cols)
    req.append({"updateSheetProperties": {"properties": {"sheetId": sid, "gridProperties": {
        "frozenRowCount": shift(header) + 1}}, "fields": "gridProperties.frozenRowCount"}})
    book.batch_update({"requests": req})
    return True
