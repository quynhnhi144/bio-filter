"""Guess whether an account is run by a woman, from name / username / bio.

A GUESS, never a fact, so it is conservative and shows its reasons:
  - signals add up: pronouns ±3, gendered words/emoji ±2, username tokens ±1,
    first name in the name dictionary ±1
  - FEMALE at score ≥ 1; MALE only at ≤ −2, so a first name alone (Alex, Sam, Lars)
    can never get an account dropped — it stays UNKNOWN and is kept
The name dictionary is injected (`name_gender`) so this module stays pure.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

FEMALE, MALE, UNKNOWN = "female", "male", "unknown"

# Composite phrases first: "girl dad" is a man, "boy mom" a woman.
_PHRASES = [
    (re.compile(r"\b(girl|boy|twin)\s*(dad|daddy)\b", re.I), -2, "dad"),
    (re.compile(r"\b(girl|boy|twin|dog|cat)\s*(mom|mum|mama)\b", re.I), 2, "mom"),
]
_PRONOUNS = [
    (re.compile(r"\bshe\s*[/|]\s*her\b|\bher\s*[/|]\s*hers\b|\(she\)", re.I), 3, "she/her"),
    (re.compile(r"\bhe\s*[/|]\s*him\b|\(he\)", re.I), -3, "he/him"),
]
_WORDS = [
    # English + the target markets' languages (DE, NL, SV, FI, ES, DA, FR, CS)
    (re.compile(r"\b(mom|mum|mama|mamma|momma|mommy|mother|wife|wifey|girl|girlie|woman|women|lady|"
                r"queen|sister|bride|fiancée|mompreneur|momfluencer|"
                r"mutter|frau|mädchen|moeder|vrouw|meisje|mor|fru|kvinna|tjej|flicka|kvinde|pige|hustru|"
                r"äiti|nainen|tyttö|vaimo|madre|mamá|mujer|chica|esposa|maman|femme|fille|"
                r"máma|maminka|žena|holka|dívka|manželka)\b", re.I), 2, None),
    # Not "far" (Danish father = English "so far"), "men" ("for women & men"), "kone" (Finnish: machine).
    (re.compile(r"\b(dad|daddy|father|husband|hubby|guy|dude|man|boyfriend|"
                r"vater|papa|ehemann|vader|pappa|isä|mies|padre|papá|marido|esposo|hombre|homme|"
                r"táta|tatínek|otec|manžel|muž)\b",
                re.I), -2, None),
    # Feminine job titles: German -in, Spanish -a ("Content Creatorin", "creadora de contenido")
    (re.compile(r"\b(creatorin|influencerin|bloggerin|fotografin|designerin|unternehmerin|gründerin|"
                r"texterin|expertin|trainerin|creadora|emprendedora|fotógrafa|diseñadora|"
                r"influenciadora|maquilladora|créatrice|entrepreneuse|"
                r"tvůrkyně|influencerka|blogerka|podnikatelka|fotografka)\b", re.I), 2, None),
    # Masculine forms only where the language has a separate feminine one (not English
    # "influencer"/"entrepreneur", French "photographe", which are both).
    (re.compile(r"\b(creador|emprendedor|fotógrafo|diseñador|influenciador|créateur|podnikatel|bloger)\b",
                re.I), -2, None),
]
_EMOJI = [
    (re.compile("👩|🙋‍♀️|💁‍♀️|🤰|👸|🧕|🙆‍♀️|🤷‍♀️|💆‍♀️|👰"), 2, "emoji nữ"),
    (re.compile("👨|🙋‍♂️|💁‍♂️|🧔|🤷‍♂️|🤵"), -2, "emoji nam"),
]
_USERNAME_TOKENS = [
    (re.compile(r"girl|lady|queen|mama|mommy|momma|wifey", re.I), 1, None),
    (re.compile(r"guy|dude|daddy", re.I), -1, None),
]
# First tokens of a display name that are not a first name.
_NOT_A_NAME = {"ugc", "the", "content", "creator", "beauty", "skincare", "official", "by", "with", "mr", "ms",
               "creadora", "creatorin", "contenido"}


@dataclass(frozen=True)
class GenderGuess:
    label: str            # FEMALE / MALE / UNKNOWN
    score: int
    reasons: list[str]


# Username glue around a name: "ugcbychrissy", "ugcwithkaytelynn", "anna.ugc.beauty"
_UGC_AFFIX = re.compile(r"^(ugc)?(with|by)?|(ugc\w*|creates?|creator|creative)$")


def first_name(profile) -> str:
    """'Jenni | UGC | Digital…' → 'jenni'; else 'charlotte.ugc' → 'charlotte'."""
    return next(iter(name_candidates(profile)), "")


def name_candidates(profile) -> list[str]:
    """Tokens that may be a first name, best first: display-name words, then username
    parts with the "ugc/with/by" glue stripped."""
    out: list[str] = []
    for text, splitter in ((profile.name, r"[^A-Za-zÀ-ÿ]+"), (profile.username, r"[._\-\d]+")):
        for token in re.split(splitter, text or ""):
            t = token.strip().lower()
            if text is profile.username:
                t = _UGC_AFFIX.sub("", t)
            if len(t) >= 3 and t not in _NOT_A_NAME and t not in out:
                out.append(t)
    return out


def _lookup_name(profile, name_gender, country: str = "") -> tuple[str, str | None]:
    """First candidate the dictionary knows; failing that, the longest known name at the
    start of a glued-together username token ("thereseravn" → "therese")."""
    def look(name):
        return name_gender(name, country) if country else name_gender(name)

    candidates = name_candidates(profile)
    for name in candidates:
        if g := look(name):
            return name, g
    for token in candidates:  # ≥ 5 letters, or "adamska" reads as "Adam"
        for end in range(len(token) - 1, 4, -1):
            if g := look(token[:end]):
                return token[:end], g
    return "", None


def guess_gender(profile, name_gender: Callable[..., str | None] | None = None,
                 country: str = "") -> GenderGuess:
    """`country`: the guessed country code, so names are read the local way."""
    text = f"{profile.name}\n{profile.bio}"
    score, reasons = 0, []

    def add(points: int, reason: str) -> None:
        nonlocal score
        score += points
        reasons.append(reason)

    for pattern, points, label in _PHRASES + _PRONOUNS:
        if m := pattern.search(text):
            add(points, label or m.group(0).lower())
            text = pattern.sub(" ", text)  # don't count "girl" again in "girl dad"
    for pattern, points, _ in _WORDS:
        if m := pattern.search(text):
            add(points, m.group(0).lower())
    for pattern, points, label in _EMOJI:
        if pattern.search(text):
            add(points, label)
    for pattern, points, _ in _USERNAME_TOKENS:
        if m := pattern.search(profile.username or ""):
            add(points, f"username: {m.group(0).lower()}")

    if name_gender:
        name, g = _lookup_name(profile, name_gender, country)
        if g == FEMALE:
            add(1, f"tên {name.capitalize()}")
        elif g == MALE:
            add(-1, f"tên {name.capitalize()} (nam)")

    label = FEMALE if score >= 1 else MALE if score <= -2 else UNKNOWN
    return GenderGuess(label, score, reasons)


def keep(guess: GenderGuess, mode: str) -> bool:
    """mode: 'not_male' (default: women + unknown), 'female' (women only), 'off'."""
    if mode == "female":
        return guess.label == FEMALE
    if mode == "not_male":
        return guess.label != MALE
    return True
