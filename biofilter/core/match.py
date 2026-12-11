"""Does an account carry the keyword? Checked in the four fields from the brief."""

import unicodedata
from collections.abc import Iterable

# Order matters only for how the "Khớp ở" column reads.
FIELDS = ("name", "username", "bio", "bio_link")


def matched_fields(profile, keywords: Iterable[str]) -> list[str]:
    """Names of the fields containing any keyword, case-insensitive.

    Plain substring on purpose: usernames glue words together ("ugcbyjennikonen",
    "silje.h.olesen_ugc"), so word boundaries would miss real hits. The cost is the
    odd false positive like "bugcatcher".
    """
    needles = [k.strip().casefold() for k in keywords if k.strip()]
    hits = []
    for field in FIELDS:
        # NFKC: fancy fonts count too ("𝐔𝐆𝐂 Creator" is "UGC Creator")
        value = unicodedata.normalize("NFKC", getattr(profile, field, "") or "").casefold()
        if value and any(n in value for n in needles):
            hits.append(field)
    return hits
