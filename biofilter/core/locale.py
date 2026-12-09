"""Guess an account's country and the language of its bio, and whether it is a target.

Country signals (any one is enough; reasons are kept for the Sheet):
  flag emoji · country name (English + local languages) · demonym ("Danish", "dansk")
  · big cities · phone prefix · TLD of the bio link / e-mail · country name in the username
Language: an injected detector (`detect`, see enrich/language.py) on the cleaned bio.

Keep rule (agreed with the user):
  target country OR target language → keep
  neither, but a clear other country / other non-English language → drop
  nothing known (short or truncated bio) → keep, columns say NA
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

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
    "FR": ["paris", "lyon", "marseille", "toulouse", "bordeaux", "nantes", "lille", "nice", "strasbourg",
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
    "UK": ["united kingdom", "england", "london", "scotland", "manchester"],
    "IE": ["ireland", "dublin"], "CA": ["canada", "toronto", "vancouver"],
    "NZ": ["new zealand", "auckland", "wellington"], "NO": ["norway", "norge", "oslo", "bergen"],
    "IT": ["italy", "italia", "milano", "milan"], "SK": ["slovakia", "slovensko", "bratislava"],
    "PT": ["portugal", "lisbon", "lisboa"], "PL": ["poland", "polska"],
    "AT": ["austria", "österreich", "wien", "vienna"], "BE": ["belgium", "belgië", "brussels"],
}
_OTHER_PHONES = {"US": "1", "UK": "44", "NO": "47", "IT": "39", "AT": "43", "BE": "32", "NZ": "64",
                 "SK": "421"}
_OTHER_TLDS = {"uk": "UK", "no": "NO", "it": "IT", "pt": "PT", "pl": "PL", "at": "AT",
               "be": "BE", "ca": "CA", "ie": "IE", "us": "US", "nz": "NZ", "sk": "SK"}

_FLAG = re.compile("[\U0001F1E6-\U0001F1FF]{2}")


def _flag_code(flag: str) -> str:
    code = "".join(chr(ord(c) - 0x1F1E6 + ord("A")) for c in flag)
    return "UK" if code == "GB" else code


def _word(words: list[str]) -> re.Pattern:
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(w) for w in words) + r")(?!\w)", re.I)


def _phone(codes: dict[str, str]) -> dict[str, re.Pattern]:
    return {c: re.compile(rf"(?<![\w+])(?:\+|00){p}(?=[\s\d(])") for c, p in codes.items()}


_TARGET_RULES = [(c, kind, _word(words)) for kind, table in
                 (("tên nước", _COUNTRY_WORDS), ("quốc tịch", _DEMONYMS), ("thành phố", _CITIES))
                 for c, words in table.items()]
_TARGET_PHONES = _phone(_PHONES)
_OTHER_RULES = [(c, _word(words)) for c, words in _OTHER_WORDS.items()]
_OTHER_PHONE_RULES = _phone(_OTHER_PHONES)


def _tld(link_or_email: str) -> str:
    host = re.sub(r"^[a-z]+://", "", (link_or_email or "").lower()).split("@")[-1]
    host = re.split(r"[/?#:]", host)[0]
    return host.rsplit(".", 1)[-1] if "." in host else ""


@dataclass
class LocaleGuess:
    country: str = ""           # target country code if any, else the other country found, else ""
    language: str = ""          # ISO code of the bio's language, "" if too short / unclear
    target: bool | None = None  # True keep · False clearly elsewhere · None unknown (kept)
    reasons: list[str] = field(default_factory=list)

    @property
    def country_name(self) -> str:
        return TARGET_COUNTRIES[self.country][0] if self.country in TARGET_COUNTRIES else self.country

    @property
    def language_name(self) -> str:
        return LANGUAGE_NAMES.get(self.language, self.language)


def guess_country(text: str, username: str = "", links: tuple[str, ...] = ()) -> tuple[str, list[str], str]:
    """→ (target country code or "", reasons, other country code or "")."""
    hits: dict[str, list[str]] = {}

    def hit(code: str, reason: str) -> None:
        hits.setdefault(code, []).append(reason)

    for flag in _FLAG.findall(text):
        hit(_flag_code(flag), f"cờ {flag}")
    for code, kind, pattern in _TARGET_RULES:
        if m := pattern.search(text):
            hit(code, f"{kind} {m.group(0)}")
    for code, pattern in _TARGET_PHONES.items():
        if pattern.search(text):
            hit(code, f"số +{_PHONES[code]}")
    user = (username or "").lower()
    for code, words in _COUNTRY_WORDS.items():
        if w := next((w for w in words if len(w) >= 5 and w in user), None):
            hit(code, f"username có {w}")
    for link in links:
        tld = _tld(link)
        if code := next((c for c, t in _TLDS.items() if t == tld), None):
            hit(code, f"tên miền .{tld}")
        elif tld in _OTHER_TLDS:
            hit(_OTHER_TLDS[tld], f"tên miền .{tld}")
    for code, pattern in _OTHER_RULES:
        if m := pattern.search(text):
            hit(code, m.group(0))
    for code, pattern in _OTHER_PHONE_RULES.items():
        if pattern.search(text):
            hit(code, f"số +{_OTHER_PHONES[code]}")

    targets = [c for c in hits if c in TARGET_COUNTRIES]
    if targets:
        best = max(targets, key=lambda c: len(hits[c]))
        return best, hits[best], ""
    if hits:
        other = max(hits, key=lambda c: len(hits[c]))
        return "", hits[other], other
    return "", [], ""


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
            return code == "en" or bool(words & _FUNCTION_WORDS.get(code, set()))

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


def guess_locale(profile, detect=None, targets: list[str] | None = None) -> LocaleGuess:
    targets = targets or list(TARGET_COUNTRIES)
    wanted_langs = {lang for c in targets if c in TARGET_COUNTRIES for lang in TARGET_COUNTRIES[c][1]}
    text = f"{profile.name}\n{profile.bio}"
    country, reasons, other = guess_country(text, profile.username,
                                            tuple(x for x in (profile.bio_link, profile.email) if x))
    if country and country not in targets:  # a target-table country the user switched off
        country, other = "", country
    language = bio_language(profile.bio, detect, wanted_langs)

    g = LocaleGuess(country or other, language, None, list(reasons))
    if language:
        g.reasons.append(f"bio tiếng {LANGUAGE_NAMES.get(language, language)}")
    if country or language in wanted_langs:
        g.target = True
    elif other or (language and language != "en"):
        g.target = False
    return g
