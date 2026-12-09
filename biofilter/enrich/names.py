"""First name → gender, from the offline `gender-guesser` dictionary (~40k names, GPLv3).

The dictionary knows per-country usage ("Janne" is male in Finland, female in Denmark;
"Kim" is male in Denmark), so the account's guessed country is used when known.
"""

from functools import lru_cache

from biofilter.core.gender import FEMALE, MALE

_COUNTRIES = {"DE": "germany", "NL": "the_netherlands", "SE": "sweden", "FI": "finland",
              "ES": "spain", "DK": "denmark", "CH": "swiss", "NO": "norway", "UK": "great_britain",
              "US": "usa", "FR": "france", "IT": "italy", "AT": "austria", "BE": "belgium",
              "CZ": "czech_republic", "AU": "great_britain"}


@lru_cache(maxsize=1)
def _detector():
    import gender_guesser.detector as gd
    return gd.Detector(case_sensitive=False)


def _label(g: str) -> str | None:
    if g in ("female", "mostly_female"):
        return FEMALE
    if g in ("male", "mostly_male"):
        return MALE
    return None


@lru_cache(maxsize=8192)
def name_gender(first_name: str, country: str = "") -> str | None:
    """FEMALE / MALE, or None for unisex ('andy') and unknown names. The country's own
    answer wins when it has one; otherwise the worldwide answer."""
    if c := _COUNTRIES.get(country):
        if g := _label(_detector().get_gender(first_name, c)):
            return g
    return _label(_detector().get_gender(first_name))
