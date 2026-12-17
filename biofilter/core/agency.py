"""Tell agencies (and creator platforms) apart from individual creators. Pure: no I/O.

What agency accounts in the Sheet had in common, and individual creators didn't:
  - "agency" in the account's own name or username ("UGECE Agency", @tellntagency)
  - speaking as a company: "we help brands", "somos", "vi driver", "propojujeme"
  - talking about creators as their supply: "+2.500 creators", "find UGC creators for
    your brand", "creators & brands", "join as a creator"
  - a plural "creators" as their own name ("Real Creators", "UGC Creadores")

Creators often mention an agency without being one: "mgmt: nina@neonmgmt.com",
"owner: @sokolova_agency", "CEO @loulou | Agencia RRSS", "trabajo en agencia". So
e-mails, links and @handles are removed first, and an agency word in the bio alone is
not enough: dropping needs two signals (a name/username agency word counts as two).
"""

import re
import unicodedata
from dataclasses import dataclass

# agency in the languages of the target markets and their neighbours
_AGENCY = (r"agency|agencies|agencia|agência|agenzia|agentur|agentuur|agence|agentura|agentury|"
           r"agencja|ag[eé]ncia|byr[åa]n?|bureau|toimisto|mainostoimisto|ugc[- ]?bureau")
_AGENCY_RE = re.compile(rf"(?<![a-z])(?:{_AGENCY})(?![a-z])", re.I)
_AGENCY_IN_HANDLE = re.compile(r"agency|agencia|agentur|agence|agentuur|agentura|agenzia", re.I)
# a business label in the account's name: platforms and networks of creators
_BUSINESS_NAME = re.compile(r"\b(?:platform|plataforma|platforma|plateforme|plattform|marketplace|network|"
                            r"netzwerk|netwerk|n[äa]tverk|netværk|verkosto)\b|-n[äa]tverk\b", re.I)
# "Social Media & UGC Management" as the name: an agency, or a creator who also manages
# socials, so only one point
_MANAGEMENT_NAME = re.compile(r"\b(?:management|mgmt)\b", re.I)

# a company speaking ("we" + a business verb), per language
_WE = re.compile(r"\b(?:"
                 r"we\s+(?:help|create|connect|match|make|are\s+(?:a|an|the)|work\s+with|offer|produce|bring|"
                 r"manage|deliver|build|scale)|speak\s+with\s+us|contact\s+us|our\s+(?:creators|clients|team|talents?)|"
                 r"somos|creamos|ayudamos|conectamos|nuestr[oa]s\s+(?:creador|creator|clientes)|"
                 r"wir\s+(?:helfen|sind|verbinden|erstellen|produzieren)|unsere\s+(?:creator|kunden)|"
                 r"nous\s+(?:aidons|sommes|créons|connectons|accompagnons)|nos\s+(?:créat|creators|clients)|"
                 r"wij\s+(?:helpen|zijn|maken|verbinden|koppelen)|onze\s+(?:creators|klanten)|"
                 r"vi\s+(?:hjælper|hjälper|driver|er\s+(?:et|en)|är\s+(?:ett|en)|skaber|skapar|forbinder|kopplar)|"
                 r"autamme|yhdistämme|olemme|pomáháme|propojujeme|tvoříme|jsme|spojujeme"
                 r")\b", re.I)

_CREATORS = r"(?:ugc[\s-]*)?(?:creators|creadores|creadoras|créateurs|créatrices|creatori|kreatörer|kreatører|" \
            r"tvůrci|tvůrce|tvůrců|influencers|talents)"
_BRANDS = r"(?:brands|marcas|merken|marques|marken|firmy|značky|varumärken|brändit|aziende|bedrijven|empresas|" \
          r"företag|virksomheder|unternehmen|entreprises|yritykset)"
_RECRUIT = re.compile(
    rf"\d[\d.,]*\s*k?\+?\s*{_CREATORS}\b|"                                   # "+2.500 creators"
    rf"\b(?:find|vind|finde|encuentra|trouvez|hitta|find)\s+(?:\w+\s+){{0,2}}{_CREATORS}\b|"   # "find UGC creators"
    rf"\b{_CREATORS}\s*(?:&|and|y|et|og|och|en|und|a|e)\s*{_BRANDS}\b|"      # "creators & brands"
    rf"\b{_BRANDS}\s*(?:&|and|y|et|og|och|en|und|a|e)\s*{_CREATORS}\b|"
    rf"\b(?:for|voor|para|pour|für|för|pro)\s+{_CREATORS}\b|"               # "platform for creators"
    r"\b(?:regístrate|registrate|hazte|join|apply|sign\s+up|meld\s+je\s+aan|bewirb\s+dich|inscris-toi)\b"
    r"[^.!\n]{0,25}\b(?:creator|creador|créat|kreatör)|"
    r"\b(?:hiring|scouting|casting|recruit\w*|we're\s+looking\s+for)\b[^.!\n]{0,30}\bcreator|"
    r"\b(?:partner|partenaire|socio)\s+(?:för|for|voor|für|pour|para|til)\b|"           # "UGC partner för ..."
    r"\b(?:recruitment|rekrytering|reclutamiento|recrutement)\b|"
    r"\b(?:platform|plataforma|platforma|plateforme|marketplace)\b", re.I)

# "Real Creators", "UGC CREADORES": plural creators as the account's name (not a duo)
_PLURAL_NAME = re.compile(rf"\b{_CREATORS}\b", re.I)
_DUO = re.compile(r"&|\+|\b(?:and|y|et|og|och|und|en|duo|couple|twins|sisters|family)\b", re.I)

_STRIP = re.compile(r"\S+@\S+|https?://\S+|www\.\S+|\b\S+\.(?:com|co|net|io|nl|de|es|fr|dk|se|fi|cz|ch|at|au)\S*|@[\w.]+",
                    re.I)

THRESHOLD = 2


@dataclass(frozen=True)
class AgencyGuess:
    is_agency: bool
    reasons: tuple[str, ...]


def _plain(text: str) -> str:
    return _STRIP.sub(" ", unicodedata.normalize("NFKC", text or ""))


def guess_agency(profile) -> AgencyGuess:
    """Score an account; `is_agency` needs THRESHOLD points (see module docstring)."""
    name = _plain(profile.name)
    bio = _plain(profile.bio)
    score, reasons = 0, []
    if _AGENCY_RE.search(name) or _AGENCY_IN_HANDLE.search(profile.username or ""):
        score += 2
        reasons.append("agency in name")
    elif m := _BUSINESS_NAME.search(name):
        score += 2
        reasons.append(f"'{m.group(0)}' in name")
    elif m := _AGENCY_RE.search(bio):
        score += 1
        reasons.append(f"'{m.group(0)}' in bio")
    text = f"{name} {bio}"
    if m := _WE.search(text):
        score += 1
        reasons.append(f"'{m.group(0)}'")
    if _MANAGEMENT_NAME.search(name):
        score += 1
        reasons.append("management in name")
    # up to two different ones: "800+ kreatörer" and "UGC partner för marknadsavdelningar"
    found = list(dict.fromkeys(m.group(0).strip().lower() for m in _RECRUIT.finditer(text)))[:2]
    score += len(found)
    reasons += [f"'{f}'" for f in found]
    # the name part before "|" etc. is the account's own label
    label = re.split(r"[|•·\-–—:]", name, maxsplit=1)[0]
    if _PLURAL_NAME.search(label) and not _DUO.search(label):
        score += 1
        reasons.append("plural creators as name")
    return AgencyGuess(score >= THRESHOLD, tuple(reasons))
