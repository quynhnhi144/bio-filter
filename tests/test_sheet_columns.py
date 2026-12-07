"""The user may reorder columns or add their own: we write by column NAME."""
from datetime import date

from biofilter.core.links import INSTAGRAM
from biofilter.models import Profile
from biofilter.store import sheets
from biofilter.store.sheets import DAY_HEADER, SheetStore, merge_header, row_for


def prof(u="mia.ugc"):
    p = Profile(INSTAGRAM, u, "Mia", "UGC creator")
    p.email, p.gender = "mia@x.com", "female"
    return p


def test_merge_header_keeps_user_order_and_columns():
    user = ["Status", "Notes", "Username", "Link Account"] + [h for h in DAY_HEADER
                                                            if h not in ("Status", "Username", "Link Account")]
    assert merge_header(user) == (user, [])
    assert merge_header([]) == (DAY_HEADER, DAY_HEADER)
    header, missing = merge_header(["Username", "Link Account", "Notes", " Status ", ""])
    assert header[:4] == ["Username", "Link Account", "Notes", "Status"]
    assert "Email" in missing and "Status" not in missing


def test_row_for_follows_header_and_leaves_user_columns_empty():
    header = ["Notes", "Email", "Link Account", "Status", "Gender"]
    row = row_for(header, prof(), ["bio"])
    assert row == ["", "mia@x.com", "https://www.instagram.com/mia.ugc/", "New", "Female"]


# --- write_day against an in-memory worksheet -------------------------------

class FakeWS:
    def __init__(self, title, rows):
        self.title, self.id, self.rows = title, 1, [list(r) for r in rows]

    @property
    def col_count(self):
        return max(len(r) for r in self.rows)

    def add_cols(self, n):
        for r in self.rows:
            r += [""] * n

    def row_values(self, n):
        r = self.rows[n - 1] if n <= len(self.rows) else []
        while r and r[-1] == "":
            r = r[:-1]
        return r

    def col_values(self, c):
        vals = [r[c - 1] if c - 1 < len(r) else "" for r in self.rows]
        while vals and vals[-1] == "":
            vals.pop()
        return vals

    def update(self, values, range_name, **_):
        import gspread.utils as u
        r0, c0 = u.a1_to_rowcol(range_name.split(":")[0])
        for i, line in enumerate(values):
            while len(self.rows) < r0 + i:
                self.rows.append([])
            row = self.rows[r0 + i - 1]
            for j, v in enumerate(line):
                row += [""] * (c0 + j - len(row))
                row[c0 + j - 1] = v

    def append_rows(self, rows, **_):
        self.rows += [list(r) for r in rows]


class Book:
    def __init__(self, ws):
        self.ws = ws

    def worksheets(self):
        return [self.ws]

    def worksheet(self, title):
        return self.ws

    def fetch_sheet_metadata(self, *_):
        return {"sheets": [{"properties": {"sheetId": 1}}]}

    def batch_update(self, *_):
        pass


def store_with(rows):
    st = SheetStore.__new__(SheetStore)
    st.book = Book(FakeWS("06-12-2026", rows))
    return st


def test_second_run_on_reordered_tab_writes_under_the_right_columns():
    header = ["Status", "Notes", "Link Account", "Username", "Email"]   # user moved/deleted/added columns
    st = store_with([header, ["Discussing", "call friday", "https://old", "old", "o@x.com"]])
    st.write_day(date(2026, 12, 6), [(prof(), ["bio"])])
    rows = st.book.ws.rows
    assert rows[0][:5] == header                                  # user's header untouched
    assert set(rows[0][5:]) == set(DAY_HEADER) - set(header)       # missing ones appended at the end
    assert rows[1][:5] == ["Discussing", "call friday", "https://old", "old", "o@x.com"]
    new = dict(zip(rows[0], rows[2]))
    assert new["Status"] == "New" and new["Notes"] == "" and new["Email"] == "mia@x.com"
    assert new["Username"] == "mia.ugc" and new["Gender"] == "Female"


def test_new_tab_gets_the_standard_header():
    st = store_with([[]])
    st.write_day(date(2026, 12, 6), [(prof(), ["bio"])])
    assert st.book.ws.rows[0] == DAY_HEADER
    assert dict(zip(DAY_HEADER, st.book.ws.rows[1]))["Status"] == "New"
