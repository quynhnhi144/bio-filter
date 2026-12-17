import csv

from biofilter.core.locale import TARGET_COUNTRIES
from biofilter.store.settings_tab import CATALOG, COUNTRY_HEADER, catalog_rows

VIETNAMESE = set("ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")


def _english(text: str) -> bool:
    return not (set(text.lower()) & VIETNAMESE)


def test_catalog_covers_the_world_and_current_markets():
    rows = list(csv.DictReader(CATALOG.open(encoding="utf-8")))
    codes = {r["Code"] for r in rows}
    assert len(rows) > 200 and set(TARGET_COUNTRIES) <= codes
    it = next(r for r in rows if r["Code"] == "IT")
    assert it["Languages"] == "Italian" and "Milano" in it["Cities"] and it["Phone"] == "+39"
    assert next(r for r in rows if r["Code"] == "GB")["Domain"] == ".uk"


def test_enabled_countries_come_first_and_ticked():
    rows = catalog_rows(["FR", "DE"])
    assert [r[1] for r in rows[:2]] == ["FR", "DE"] and rows[0][0] is True
    assert rows[2][0] is False and len(rows[0]) == len(COUNTRY_HEADER)


def test_settings_labels_are_english():
    from biofilter.store import settings_tab as s
    assert all(_english(x) for x in [s.TITLE, s.HOW_TO, *COUNTRY_HEADER] + [g[0] for g in s.GENERAL]
               + [g[3] for g in s.GENERAL])


def test_upgrade_adds_missing_settings_under_the_last_one():
    from biofilter.store.settings_tab import COUNTRY_HEADER, GENERAL, OLD_HELP, settings_upgrade

    old = [["Bio Filter Settings", "", "", "how"]]
    for label, value, _, help_ in GENERAL[:-1]:   # a tab made before "Exclude agencies"
        old.append([label, "", value, OLD_HELP.get(label, [help_])[0]])
    grid = old + [[], COUNTRY_HEADER, ["TRUE", "DE", "Germany"]]
    at, missing, stale = settings_upgrade(grid)
    assert at == len(GENERAL)                        # right under "Locale filter" (0-based row 5 → 6)
    assert [m[0] for m in missing] == ["Exclude agencies"]
    assert [row for row, _ in stale] == [4]          # Gender filter help still the old text


def test_upgrade_leaves_current_or_user_edited_tabs_alone():
    from biofilter.store.settings_tab import COUNTRY_HEADER, GENERAL, settings_upgrade

    current = [["t"]] + [[label, "", value, help_] for label, value, _, help_ in GENERAL] + [[], COUNTRY_HEADER]
    assert settings_upgrade(current) is None
    current[4][3] = "my own note about gender"       # the user's text is not replaced
    assert settings_upgrade(current) is None
