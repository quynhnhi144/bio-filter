"""Build config/countries.csv: every country with its languages, names, cities, phone and domain.

Run once (or when refreshing the data); the CSV is committed and fills the Settings tab.

    pip install babel phonenumbers
    curl -LO https://download.geonames.org/export/dump/cities15000.zip && unzip cities15000.zip
    # optional, local city names (Roma, not Rome): per-country alternate names
    #   https://download.geonames.org/export/dump/alternatenames/<CC>.zip  → <dir>/<CC>.txt
    python -m tools.build_country_catalog cities15000.txt [alternatenames-dir]

Sources: Unicode CLDR via `babel` (country names in each language, official languages),
Google `phonenumbers` (calling codes), GeoNames cities15000 (CC BY 4.0, largest cities).
The ten markets the tool already targets keep their hand-written words, cities and keywords.
"""

import csv
import sys
from collections import defaultdict
from pathlib import Path

import phonenumbers
from babel import Locale
from babel.languages import get_official_languages
from biofilter.core import locale as loc
from biofilter.enrich.language import language_names

OUT = Path(__file__).resolve().parent.parent / "config" / "countries.csv"
HEADER = ["Code", "Country", "Languages", "Country words", "Cities", "Phone", "Domain",
          "Search keywords", "Notes"]
# Country names are also listed in these languages: bios often say where they live in
# English or a big neighbour's language ("based in Allemagne", "aus Spanien").
NAME_LANGUAGES = ["en", "de", "fr", "es", "nl", "sv", "da", "fi", "it", "pt", "pl", "cs"]
NOT_COUNTRIES = {"EU", "EZ", "UN", "ZZ", "QO", "XA", "XB", "AQ"}
MAX_CITIES = 10
MAX_WORDS = 14

# Keywords the tool already uses, per market (config/search_queries.txt before the Settings tab).
EXISTING_KEYWORDS = {
    "DE": ["UGC Deutschland", "UGC Creatorin", "UGC Content Creator Deutschland", "UGC Berlin",
           "UGC München", "UGC Hamburg"],
    "CH": ["UGC Schweiz", "UGC Zürich"],
    "NL": ["UGC Nederland", "UGC maker", "UGC creator Amsterdam", "UGC Rotterdam"],
    "SE": ["UGC Sverige", "UGC skapare", "UGC kreatör", "UGC Stockholm"],
    "FI": ["UGC Suomi", "ugc sisällöntuottaja", "UGC Helsinki"],
    "ES": ["UGC España", "creadora de contenido UGC", "UGC Madrid", "UGC Barcelona"],
    "DK": ["UGC Danmark", "UGC indholdsskaber", "UGC portfølge", "UGC København"],
    "FR": ["UGC France", "créatrice de contenu UGC", "UGC Paris", "UGC Lyon"],
    "CZ": ["UGC Česko", "UGC tvůrkyně", "UGC Praha", "UGC Brno"],
    "AU": ["UGC Australia", "UGC creator Sydney", "UGC creator Melbourne", "UGC Brisbane"],
}

EN = Locale("en")
LANG_NAMES = language_names()           # what the tool can detect, as the Sheet shows it
DETECTABLE = set(LANG_NAMES)
DICTIONARY = Path("/usr/share/dict/words")


def common_words() -> set[str]:
    """Everyday English words ("nice", "male", "split", "reading"): a city or country name
    spelled like one would match half the bios on Instagram, so it's left out."""
    if not DICTIONARY.is_file():
        return set()
    return {w.strip() for w in DICTIONARY.open(encoding="utf-8") if w.strip() and w[0].islower()}


COMMON = common_words()


def safe(words: list[str], keep: list[str]) -> list[str]:
    """Drop generated names that are common words or too short; hand-written ones stay."""
    hand = {k.lower() for k in keep}
    return [w for w in words if w.lower() in hand or (len(w) >= 4 and w.lower() not in COMMON)]


def cap(x: str) -> str:
    """"gold coast" → "Gold Coast" (hand-written lists are lower case); keep anything mixed-case."""
    return x.title() if x.islower() else x


def dedup(items, limit, capitalise=True):
    seen, out = set(), []
    for x in items:
        x = (x or "").strip()
        x = cap(x) if capitalise else x
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out[:limit]


def local_names(alt_dir: Path | None, cc: str, ids: set[str], langs: list[str]) -> dict[str, str]:
    """geonameid → the city's name in the country's own language (preferred name first)."""
    path = alt_dir / f"{cc}.txt" if alt_dir else None
    if not path or not path.is_file():
        return {}
    best: dict[str, tuple[int, str]] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            f = line.rstrip("\n").split("\t")
            if len(f) < 4 or f[1] not in ids or f[2] not in langs:
                continue
            rank = (langs.index(f[2]) * 2) + (0 if len(f) > 4 and f[4] == "1" else 1)
            if f[1] not in best or rank < best[f[1]][0]:
                best[f[1]] = (rank, f[3])
    return {gid: name for gid, (_, name) in best.items()}


def load_cities(path: str, alt_dir: Path | None) -> dict[str, list[str]]:
    by_country = defaultdict(list)
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            f = line.rstrip("\n").split("\t")
            gid, name, ascii_name, cc, pop = f[0], f[1], f[2], f[8], int(f[14] or 0)
            by_country[cc].append((pop, gid, name, ascii_name))
    out = {}
    for cc, rows in by_country.items():
        top = sorted(rows, reverse=True)[:MAX_CITIES]
        langs = [lang for lang in languages(cc) if lang != "en"]
        local = local_names(alt_dir, cc, {r[1] for r in top}, langs) if langs else {}
        names = []
        for _, gid, name, ascii_name in top:
            names += [local.get(gid, ""), name, ascii_name]   # "Milano", "Milan"; "Zürich", "Zurich"
        out[cc] = dedup(names, MAX_CITIES + 6)
    return out


def languages(code: str) -> list[str]:
    return [lang.split("_")[0] for lang in get_official_languages(code, de_facto=True)]


def country_words(code: str, langs: list[str]) -> list[str]:
    words = []
    for lang in langs + NAME_LANGUAGES:
        try:
            words.append(Locale.parse(lang).territories.get(code))
        except Exception:   # a language CLDR has no locale for
            continue
    hand = loc._COUNTRY_WORDS.get(code, []) + loc._DEMONYMS.get(code, [])
    return dedup(safe([w for w in words if w] + hand, hand), MAX_WORDS)


def main(cities_file: str, alt_dir: str = "") -> None:
    cities = load_cities(cities_file, Path(alt_dir) if alt_dir else None)
    rows = []
    for code, name in EN.territories.items():
        if len(code) != 2 or not code.isalpha() or code in NOT_COUNTRIES:
            continue
        phone = phonenumbers.country_code_for_region(code)
        if not phone:
            continue
        langs = languages(code)
        if code in loc.TARGET_COUNTRIES:   # the languages agreed for the original markets
            detectable = list(loc.TARGET_COUNTRIES[code][1])
        else:
            detectable = dedup([lang for lang in langs if lang in DETECTABLE], 3, capitalise=False)
        words = country_words(code, langs)
        hand_cities = loc._CITIES.get(code, [])
        city_list = dedup(safe(hand_cities + cities.get(code, []), hand_cities), MAX_CITIES + 6)
        native = words[0] if words else name
        keywords = EXISTING_KEYWORDS.get(code) or dedup(
            [f"UGC {native}", f"UGC creator {city_list[0]}" if city_list else "",
             f"UGC {city_list[1]}" if len(city_list) > 1 else ""], 3)
        if code in loc.TARGET_COUNTRIES and not detectable:
            note = "English bios can't tell this country apart: matched by country signals only"
        elif not detectable:
            note = "Language not detectable: matched by country signals only"
        elif detectable == ["en"]:
            note = "English bios can't tell this country apart: matched by country signals only"
        else:
            note = ""
        rows.append([code, name, ", ".join(dict.fromkeys(LANG_NAMES.get(lang, lang) for lang in detectable)),
                     ", ".join(words), ", ".join(city_list), f"+{phone}",
                     ".uk" if code == "GB" else f".{code.lower()}", ", ".join(keywords), note])
    rows.sort(key=lambda r: r[1])
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(rows)
    print(f"{len(rows)} countries → {OUT}")


if __name__ == "__main__":
    main(*(sys.argv[1:] or ["cities15000.txt"]))
