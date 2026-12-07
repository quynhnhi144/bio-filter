"""User rule: everything the tool writes into the Google Sheet is English."""
from biofilter.core.links import INSTAGRAM
from biofilter.models import Profile
from biofilter.store import sheets

VIETNAMESE = set("ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")


def _english(text: str) -> bool:
    return not (set(text.lower()) & VIETNAMESE)


def test_headers_and_labels_are_english():
    for header in (sheets.DAY_HEADER, sheets.SEEN_HEADER, sheets.KEYWORDS_HEADER,
                   sheets.USAGE_HEADER, sheets.QUOTA_HEADER):
        assert all(_english(h) for h in header), header
    assert all(_english(v) for v in sheets.GENDER_LABELS.values())
    assert all(_english(v) for v in sheets.STATUS_VALUES)


def test_day_row_defaults_are_english():
    row = sheets.day_row(Profile(INSTAGRAM, "x", "", ""), [])
    assert row[sheets.DAY_HEADER.index("Gender")] == "Unknown"
    assert all(_english(c) for c in row)
