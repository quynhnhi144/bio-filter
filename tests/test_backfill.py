from biofilter.backfill import cell_updates, rows_to_fill
from biofilter.core.links import INSTAGRAM, TIKTOK
from biofilter.models import Profile

HEADER = ["Account Name", "Username", "Platform", "Link Account", "Bio", "Search Keyword",
          "Gender", "Email", "Portfolio (link on Bio)", "Country", "Status"]
SINA = ["Sina 🌟 UGC Creator & SMM", "sina_ugc", "TikTok", "https://www.tiktok.com/@sina_ugc",
        "fulltime ugc creator 💌 content@sinaweitzel.com", "q", "Female", "content@sinaweitzel.com", "NA", "Germany", "Discussing"]
NADIA = ["Germany (Leipzig)", "ugc.withnadia", "Instagram", "https://www.instagram.com/ugc.withnadia/",
         "NA", "q", "Female", "NA", "NA", "Germany", "New"]
DONE = ["Luisa", "ugc.withluisa", "TikTok", "x", "bio", "q", "Female", "m@x.com", "https://x.site", "Germany", "New"]


def test_only_rows_missing_portfolio_or_email_of_the_platform():
    rows = rows_to_fill([HEADER, SINA, NADIA, DONE], {TIKTOK})
    assert [(n, p.username) for n, p in rows] == [(2, "sina_ugc")]
    assert len(rows_to_fill([HEADER, SINA, NADIA, DONE], {TIKTOK, INSTAGRAM})) == 2


def test_fills_only_na_cells_never_status_or_hand_edits():
    real = Profile(TIKTOK, "sina_ugc", "Sina (new name)", "a different bio",
                   "https://l.instagram.com/?u=https%3A%2F%2Fwww.wonderlink.de%2F%40sinaweitzel&e=x", enriched=True)
    assert cell_updates(HEADER, SINA, 2, real) == [{"range": "I2", "values": [["https://www.wonderlink.de/@sinaweitzel"]]}]


def test_email_from_the_real_bio_when_the_field_is_empty():
    real = Profile(INSTAGRAM, "ugc.withnadia", "Nadia | UGC", "💌 collabs@withnadia.com", "https://x.io", enriched=True)
    got = {u["range"]: u["values"][0][0] for u in cell_updates(HEADER, NADIA, 3, real)}
    assert got == {"I3": "https://x.io", "H3": "collabs@withnadia.com", "E3": "💌 collabs@withnadia.com"}
