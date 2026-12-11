"""Guess an account's country and the language of its bio, and whether it is a target.

Country signals (any one is enough; reasons are kept for the Sheet):
  flag emoji · country name (English + local languages) · demonym ("Danish", "dansk")
  · big cities · phone prefix · TLD of the bio link / e-mail · country name in the username
Language: an injected detector (`detect`, see enrich/language.py) on the cleaned bio.

Which countries are targets comes from the Settings tab (one CountrySpec per catalog row,
see `LocaleRules`); the hand-written tables below are the built-in defaults.

Dropping needs strong evidence: a flag, a phone prefix, a real country domain, or one of
the curated "elsewhere" words. A catalog city or country name only ever KEEPS an account
(cities like "Nice" or names like "Jordan" are too ambiguous to drop anyone on).

Keep rule (agreed with the user):
  target country OR target language → keep
  neither, but a clear other country / other non-English language → drop
  nothing known (short or truncated bio) → keep, columns say NA
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache

# code → (display name, local language codes)
TARGET_COUNTRIES = {
    "DE": ("Germany", ("de",)),
    "NL": ("Netherlands", ("nl",)),
    "SE": ("Sweden", ("sv",)),
    "FI": ("Finland", ("fi", "sv")),
    "ES": ("Spain", ("es",)),
    "DK": ("Denmark", ("da",)),
    "CH": ("Switzerland", ("de",)),
    "FR": ("France", ("fr",)),
    "CZ": ("Czechia", ("cs",)),
    # English is everyone's second language, so it can't mark Australia: Australian accounts
    # are recognised by country signals (flag, city, +61, .com.au); plain English stays unknown.
    "AU": ("Australia", ()),
}
LANGUAGE_NAMES = {
    "en": "English", "de": "German", "nl": "Dutch", "sv": "Swedish", "fi": "Finnish", "es": "Spanish",
    "da": "Danish", "nb": "Norwegian", "fr": "French", "it": "Italian", "pt": "Portuguese", "pl": "Polish",
    "cs": "Czech", "sk": "Slovak",
}

_COUNTRY_WORDS = {
    "DE": ["germany", "deutschland", "alemania", "tyskland", "saksa", "duitsland", "allemagne"],
    "NL": ["netherlands", "nederland", "holland", "holanda", "países bajos", "nederländerna", "alankomaat"],
    "SE": ["sweden", "sverige", "suecia", "ruotsi", "zweden", "schweden"],
    "FI": ["finland", "suomi", "finlandia", "finnland"],
    "ES": ["spain", "españa", "espana", "spanien", "spanje", "espanja", "espagne"],
    "DK": ["denmark", "danmark", "dinamarca", "dänemark", "tanska", "denemarken"],
    "CH": ["switzerland", "schweiz", "suisse", "svizzera", "suiza", "zwitserland", "sveitsi"],
    "FR": ["france", "frankreich", "francia", "frankrijk", "frankrike", "ranska", "frankrig", "francie"],
    "CZ": ["czechia", "czech republic", "česko", "česká republika", "cesko", "tschechien", "chequia",
           "tsjechië", "tjeckien", "tšekki", "tjekkiet", "tchéquie"],
    "AU": ["australia", "australien", "australië", "australie", "australija"],
}
_DEMONYMS = {
    "DE": ["german", "deutsch", "deutsche", "alemana", "alemán"],
    "NL": ["dutch", "nederlandse", "nederlands"],
    "SE": ["swedish", "svensk", "svenska", "sueca"],
    "FI": ["finnish", "suomalainen", "finsk", "finska"],
    "ES": ["spanish", "español", "española", "spaniard"],
    "DK": ["danish", "dansk", "danske"],
    "CH": ["swiss", "schweizer", "schweizerin"],
    "FR": ["french", "française", "français", "francaise", "francais"],
    "CZ": ["czech", "česká", "český", "češka", "čech"],
    "AU": ["australian", "aussie", "aussies"],
}
_CITIES = {
    "DE": ["berlin", "münchen", "munich", "hamburg", "köln", "cologne", "frankfurt", "stuttgart",
           "düsseldorf", "leipzig", "dresden", "hannover", "nürnberg", "bremen"],
    "NL": ["amsterdam", "rotterdam", "utrecht", "den haag", "the hague", "eindhoven", "groningen", "haarlem"],
    "SE": ["stockholm", "göteborg", "gothenburg", "malmö", "uppsala"],
    "FI": ["helsinki", "tampere", "turku", "espoo", "oulu", "vantaa"],
    "ES": ["madrid", "barcelona", "valencia", "sevilla", "seville", "málaga", "malaga", "bilbao",
           "mallorca", "ibiza", "marbella", "alicante"],
    "DK": ["københavn", "copenhagen", "aarhus", "odense", "aalborg"],
    "CH": ["zürich", "zurich", "genève", "geneva", "basel", "bern", "lausanne", "luzern", "lucerne"],
    "FR": ["paris", "lyon", "marseille", "toulouse", "bordeaux", "nantes", "lille", "strasbourg",
           "montpellier", "rennes"],
    "CZ": ["praha", "prague", "prag", "brno", "ostrava", "plzeň", "plzen", "olomouc", "liberec"],
    "AU": ["sydney", "melbourne", "brisbane", "perth", "adelaide", "gold coast", "canberra", "byron bay",
           "hobart", "darwin"],
}
_PHONES = {"DE": "49", "NL": "31", "SE": "46", "FI": "358", "ES": "34", "DK": "45", "CH": "41",
           "FR": "33", "CZ": "420", "AU": "61"}
_TLDS = {"DE": "de", "NL": "nl", "SE": "se", "FI": "fi", "ES": "es", "DK": "dk", "CH": "ch",
         "FR": "fr", "CZ": "cz", "AU": "au"}

# A few strong "somewhere else" signals. Flags of any other country are detected generically.
_OTHER_WORDS = {
    "US": ["usa", "united states", "american", "new york", "nyc", "los angeles", "california", "texas",
           "florida", "miami", "chicago", "boston", "seattle", "atlanta", "san francisco", "san diego",
           "denver", "nashville", "dallas", "houston"],
    "GB": ["united kingdom", "england", "london", "scotland", "manchester"],
    "IE": ["ireland", "dublin"], "CA": ["canada", "toronto", "vancouver"],
    "NZ": ["new zealand", "auckland", "wellington"], "NO": ["norway", "norge", "oslo", "bergen"],
    "IT": ["italy", "italia", "milano", "milan"], "SK": ["slovakia", "slovensko", "bratislava"],
    "PT": ["portugal", "lisbon", "lisboa"], "PL": ["poland", "polska"],
    "AT": ["austria", "österreich", "wien", "vienna"], "BE": ["belgium", "belgië", "brussels"],
}
_OTHER_PHONES = {"US": "1", "GB": "44", "NO": "47", "IT": "39", "AT": "43", "BE": "32", "NZ": "64",
                 "SK": "421"}
_OTHER_TLDS = {"uk": "GB", "no": "NO", "it": "IT", "pt": "PT", "pl": "PL", "at": "AT",
               "be": "BE", "ca": "CA", "ie": "IE", "us": "US", "nz": "NZ", "sk": "SK"}

_FLAG = re.compile("[\U0001F1E6-\U0001F1FF]{2}")


def _flag_code(flag: str) -> str:
    code = "".join(chr(ord(c) - 0x1F1E6 + ord("A")) for c in flag)
    return code


@dataclass
class LocaleGuess:
    country: str = ""           # target country code if any, else the other country found, else ""
    language: str = ""          # ISO code of the bio's language, "" if too short / unclear
    target: bool | None = None  # True keep · False clearly elsewhere · None unknown (kept)
    reasons: list[str] = field(default_factory=list)


# Country-code domains that are really generic (link-in-bio and URL-shortener hosts live on
# them: linktr.ee, beacons.ai, hoo.be, bit.ly, solo.to…): they say nothing about a country.
GENERIC_TLDS = {"ai", "co", "io", "me", "tv", "ly", "to", "gg", "cc", "fm", "ws", "la", "sh", "st", "so",
                "ac", "am", "nu", "tk", "ml", "ga", "cf", "gq", "vc", "ms", "gl", "bz", "ag", "cx", "sc",
                "re", "im", "ee", "be", "link", "bio"}
LINK_HOSTS = ("linktr.ee", "hoo.be", "beacons.ai", "bio.site", "stan.store", "lnk.bio", "solo.to",
              "campsite.bio", "tap.bio", "bit.ly", "carrd.co", "msha.ke", "linkin.bio", "taplink.cc",
              "allmylinks.com", "komi.io", "snipfeed.co", "linkpop.com", "direct.me", "about.me",
              "mylinks.ai", "withkoji.com", "later.com", "shopmy.us", "liketk.it", "ltk.app")
# Calling codes several regions share: the region a bare "+1" most likely means.
MAIN_REGION = {"1": "US", "7": "RU", "44": "GB", "47": "NO", "61": "AU", "39": "IT", "358": "FI",
               "212": "MA", "590": "GP", "262": "RE", "599": "CW", "64": "NZ", "290": "SH", "672": "NF"}
MIN_WORD = 3


@dataclass(frozen=True)
class CountrySpec:
    """One row of the Settings catalog."""
    code: str
    name: str
    languages: tuple[str, ...] = ()   # ISO 639-1 codes
    words: tuple[str, ...] = ()       # country names in several languages, demonyms
    cities: tuple[str, ...] = ()
    phone: str = ""                   # digits, no "+"
    domain: str = ""                  # without the dot
    keywords: tuple[str, ...] = ()    # search keywords


def builtin_specs() -> list[CountrySpec]:
    """The ten markets as hand-written above (the defaults when there is no Settings tab)."""
    return [CountrySpec(code, name, langs,
                        tuple(_COUNTRY_WORDS.get(code, []) + _DEMONYMS.get(code, [])),
                        tuple(_CITIES.get(code, [])), _PHONES.get(code, ""), _TLDS.get(code, ""))
            for code, (name, langs) in TARGET_COUNTRIES.items()]


def _word(words: list[str]) -> re.Pattern:
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(w) for w in words) + r")(?!\w)", re.I)


def _tld(link_or_email: str) -> str:
    host = re.sub(r"^[a-z]+://", "", (link_or_email or "").lower()).split("@")[-1]
    host = re.split(r"[/?#:]", host)[0].removeprefix("www.")
    if any(host == h or host.endswith("." + h) for h in LINK_HOSTS):
        return ""
    return host.rsplit(".", 1)[-1] if "." in host else ""


class LocaleRules:
    """Country signals for a catalog with some countries enabled as targets."""

    def __init__(self, catalog: list[CountrySpec], enabled: list[str]):
        enabled_set = set(enabled)
        self.names = {s.code: s.name for s in catalog}
        self.languages = {s.code: s.languages for s in catalog}   # also for gendered words
        self.targets = [s for s in catalog if s.code in enabled_set]
        self.target_codes = [s.code for s in self.targets]
        # English can't mark a country: everyone writes it.
        self.wanted_langs = {lang for s in self.targets for lang in s.languages if lang != "en"}
        self.target_rules = []
        for s in self.targets:
            for kind, words in (("country word", s.words), ("city", s.cities)):
                words = [w for w in words if len(w) >= MIN_WORD]
                if words:
                    self.target_rules.append((s.code, kind, _word(words)))
        self.username_words = {s.code: [w.lower() for w in s.words if len(w) >= 5] for s in self.targets}
        self.target_tlds = {s.domain: s.code for s in self.targets if s.domain and s.domain not in GENERIC_TLDS}

        # "Somewhere else": strong signals of every other catalog country + curated words.
        others = [s for s in catalog if s.code not in enabled_set]
        self.other_tlds = {s.domain: s.code for s in others if s.domain and s.domain not in GENERIC_TLDS}
        self.other_tlds.update({t: c for t, c in _OTHER_TLDS.items() if c not in enabled_set})
        other_words = {c: list(w) for c, w in _OTHER_WORDS.items() if c not in enabled_set}
        for c in TARGET_COUNTRIES:   # the hand-written markets, when switched off
            if c not in enabled_set:
                other_words[c] = _COUNTRY_WORDS[c] + _DEMONYMS[c] + _CITIES[c]
        self.other_rules = [(c, _word(w)) for c, w in other_words.items() if w]

        # One phone pattern, longest calling code first; shared codes prefer a target.
        by_code: dict[str, list[str]] = {}
        for s in catalog:
            if s.phone:
                by_code.setdefault(s.phone, []).append(s.code)
        for c, p in _OTHER_PHONES.items():
            by_code.setdefault(p, []).append(c)
        self.phone_region = {}
        for digits, codes in by_code.items():
            target = next((c for c in codes if c in enabled_set), "")
            main = MAIN_REGION.get(digits)
            self.phone_region[digits] = target or (main if main in codes or not codes else sorted(codes)[0])
        alternatives = "|".join(sorted(by_code, key=len, reverse=True))
        self.phone = re.compile(rf"(?<![\w+])(?:\+|00)({alternatives})(?=[\s\d(])") if by_code else None

    def guess_country(self, text: str, username: str = "", links: tuple[str, ...] = ()) -> tuple[str, list[str], str]:
        """→ (target country code or "", reasons, other country code or "")."""
        hits: dict[str, list[str]] = {}

        def hit(code: str, reason: str) -> None:
            hits.setdefault(code, []).append(reason)

        for flag in _FLAG.findall(text):
            hit(_flag_code(flag), f"cờ {flag}")
        for code, kind, pattern in self.target_rules:
            if m := pattern.search(text):
                hit(code, f"{'tên nước' if kind == 'country word' else 'thành phố'} {m.group(0)}")
        if self.phone:
            for m in self.phone.finditer(text):
                hit(self.phone_region[m.group(1)], f"số +{m.group(1)}")
        user = (username or "").lower()
        for code, words in self.username_words.items():
            if w := next((w for w in words if w in user), None):
                hit(code, f"username có {w}")
        for link in links:
            tld = _tld(link)
            if code := self.target_tlds.get(tld) or self.other_tlds.get(tld):
                hit(code, f"tên miền .{tld}")
        for code, pattern in self.other_rules:
            if m := pattern.search(text):
                hit(code, m.group(0))

        targets = [c for c in hits if c in self.target_codes]
        if targets:
            best = max(targets, key=lambda c: len(hits[c]))
            return best, hits[best], ""
        if hits:
            other = max(hits, key=lambda c: len(hits[c]))
            return "", hits[other], other
        return "", [], ""


@lru_cache(maxsize=16)
def default_rules(targets: tuple[str, ...] = tuple(TARGET_COUNTRIES)) -> LocaleRules:
    return LocaleRules(builtin_specs(), list(targets))


def guess_country(text: str, username: str = "", links: tuple[str, ...] = ()) -> tuple[str, list[str], str]:
    return default_rules().guess_country(text, username, links)


# A language is only accepted if the text has at least one of its everyday words: a short
# English line ("Brand deals w/o the followers") can otherwise score 0.86 German.
_FUNCTION_WORDS = {
    "de": "ich und der die das für mit bin ist aus von ein eine mein meine zu auf nicht wir du dein deine "
          "bei über erstelle inhalte",
    "nl": "ik en het de een van voor mijn met je jouw ben uit wij op naar maak bij over",
    "sv": "jag och är för med mitt min ett att av på från till som din vi gör skapar hos",
    "fi": "ja olen on minä sinun kanssa että tai mun sisältöä teen sekä myös",
    "es": "y de el la los las en con para soy mi tu un una que por del creo",
    "da": "jeg og er for med mit min et at af på fra til som din vi her laver hos mor",
    "nb": "jeg og er for med mitt min et at av på fra til som din vi her lager hos",
    "fr": "je et le la les de des un une pour avec mon ma suis est du au créatrice contenu",
    "cs": "a je jsem se na v ve do pro s z k o to tvořím obsah moje můj tvůrkyně",
    "sk": "a je som sa na v vo do pre s z k o to tvorím obsah moja môj",
    "it": "io e il la le di un una per con mio mia sono è",
    "pt": "eu e o a os as de um uma para com meu minha sou é",
    "pl": "i w z na dla jestem moje mój się",
}
_FUNCTION_WORDS = {k: set(v.split()) for k, v in _FUNCTION_WORDS.items()}

# What the language detector should not see: links, handles, e-mails, emoji, the keyword.
_NOISE = re.compile(r"https?://\S+|www\.\S+|\S+@\S+|@[\w.]+|#\w+|\bugc\b|[^\w\s'’-]|\d+", re.I)
_SEGMENTS = re.compile(r"[\n|•·]+")
MIN_WORDS = 3
MIN_CONFIDENCE = 0.5
CLOSE_CALL = 0.2


def bio_language(bio: str, detect: Callable[[str], list[tuple[str, float]]] | None,
                 wanted: set[str]) -> str:
    """Language of the bio. A wanted language anywhere in it wins (bios mix English with the
    local language line by line); otherwise the language of the whole text. "" if unclear."""
    if not detect:
        return ""

    def lang(text: str) -> str:
        text = " ".join(_NOISE.sub(" ", text).split())
        if len(text.split()) < MIN_WORDS:
            return ""
        words = set(text.lower().split())

        def plausible(code: str) -> bool:
            # languages we have no word list for (enabled from the Settings tab) are trusted
            return code == "en" or code not in _FUNCTION_WORDS or bool(words & _FUNCTION_WORDS[code])

        best = [(c, v) for c, v in detect(text) if plausible(c)]
        if not best:
            return ""
        top = best[0][1]
        # Close calls go to the wanted language: Danish and Norwegian (or Dutch and German)
        # often differ by a word or two, and dropping on a coin flip loses real accounts.
        for code, conf in best:
            if code in wanted and conf >= CLOSE_CALL and conf >= 0.6 * top:
                return code
        return best[0][0] if top >= MIN_CONFIDENCE else ""

    segments = [s for s in _SEGMENTS.split(bio or "") if s.strip()]
    if len(segments) > 1:
        for s in segments:
            if (code := lang(s)) in wanted:
                return code
    return lang(bio or "")


def guess_locale(profile, detect=None, targets: list[str] | None = None,
                 rules: LocaleRules | None = None) -> LocaleGuess:
    """`rules` come from the Settings tab; without them, the built-in markets (`targets`)."""
    rules = rules or default_rules(tuple(targets or TARGET_COUNTRIES))
    wanted_langs = rules.wanted_langs
    text = f"{profile.name}\n{profile.bio}"
    country, reasons, other = rules.guess_country(text, profile.username,
                                                  tuple(x for x in (profile.bio_link, profile.email) if x))
    language = bio_language(profile.bio, detect, wanted_langs)

    g = LocaleGuess(country or other, language, None, list(reasons))
    if language:
        g.reasons.append(f"bio tiếng {LANGUAGE_NAMES.get(language, language)}")
    if country or language in wanted_langs:
        g.target = True
    elif other or (language and language != "en"):
        g.target = False
    return g
