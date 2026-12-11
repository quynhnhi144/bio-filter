"""First name → gender, from the offline `gender-guesser` dictionary (~40k names, GPLv3).

The dictionary knows per-country usage ("Janne" is male in Finland, female in Denmark;
"Kim" is male in Denmark), so the account's guessed country is used when known.
"""

from functools import lru_cache

from biofilter.core.gender import FEMALE, MALE

# ISO code → the dictionary's country (it covers Europe, the Middle East and big Asian
# markets; former colonies and neighbours borrow the closest naming tradition).
_COUNTRIES = {
    "GB": "great_britain", "IE": "ireland", "US": "usa", "IT": "italy", "MT": "malta", "PT": "portugal",
    "ES": "spain", "FR": "france", "BE": "belgium", "LU": "luxembourg", "NL": "the_netherlands",
    "DE": "germany", "AT": "austria", "CH": "swiss", "LI": "swiss", "IS": "iceland", "DK": "denmark",
    "NO": "norway", "SE": "sweden", "FI": "finland", "EE": "estonia", "LV": "latvia", "LT": "lithuania",
    "PL": "poland", "CZ": "czech_republic", "SK": "slovakia", "HU": "hungary", "RO": "romania",
    "BG": "bulgaria", "BA": "bosniaand", "HR": "croatia", "XK": "kosovo", "MK": "macedonia",
    "ME": "montenegro", "RS": "serbia", "SI": "slovenia", "AL": "albania", "GR": "greece", "CY": "greece",
    "RU": "russia", "BY": "belarus", "MD": "moldova", "UA": "ukraine", "AM": "armenia", "AZ": "azerbaijan",
    "GE": "georgia", "KZ": "the_stans", "UZ": "the_stans", "TM": "the_stans", "KG": "the_stans",
    "TJ": "the_stans", "TR": "turkey", "IL": "israel", "CN": "china", "TW": "china", "HK": "china",
    "MO": "china", "SG": "china", "IN": "india", "PK": "india", "BD": "india", "LK": "india", "NP": "india",
    "JP": "japan", "KR": "korea", "VN": "vietnam",
    # English-speaking: British or American naming
    "AU": "great_britain", "NZ": "great_britain", "ZA": "great_britain", "CA": "usa",
    # Arabic-speaking
    **{c: "arabia" for c in ("SA", "AE", "QA", "KW", "BH", "OM", "YE", "JO", "LB", "SY", "IQ", "EG",
                              "LY", "TN", "DZ", "MA", "PS", "SD")},
    # Latin America: Spanish / Portuguese naming
    **{c: "spain" for c in ("MX", "AR", "CO", "CL", "PE", "VE", "EC", "BO", "PY", "UY", "CR", "PA",
                             "GT", "HN", "SV", "NI", "DO", "CU", "PR")},
    "BR": "portugal", "AO": "portugal", "MZ": "portugal",
}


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
