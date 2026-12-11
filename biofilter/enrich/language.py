"""Bio language detection with `lingua` (offline, Apache-2.0, accurate on short text).

The detector always knows a base set of languages: near neighbours (Norwegian, Italian,
Slovak…) are included on purpose so that, say, a Norwegian bio isn't forced into "Danish".
Languages enabled in the Settings tab are added on top (`language_detector`).
"""

from functools import lru_cache

BASE = ("en", "de", "nl", "sv", "fi", "es", "da", "nb", "fr", "it", "pt", "pl", "cs", "sk")
# lingua name → how the Sheet shows it (everything else: "Italian" from ITALIAN)
_DISPLAY = {"BOKMAL": "Norwegian", "NYNORSK": "Norwegian", "SLOVENE": "Slovenian", "SOTHO": "Sotho"}
# also accepted when typed into the Sheet
_ALIASES = {"norwegian bokmål": "nb", "norwegian nynorsk": "nb", "nynorsk": "nb", "bokmål": "nb",
            "bokmal": "nb", "slovene": "sl", "māori": "mi", "farsi": "fa", "filipino": "tl",
            "swiss german": "de", "flemish": "nl"}


def _code(lang) -> str:
    code = lang.iso_code_639_1.name.lower()
    return "nb" if code == "nn" else code      # Bokmål + Nynorsk → one "Norwegian"


@lru_cache(maxsize=1)
def language_names() -> dict[str, str]:
    """ISO code → display name, for every language lingua can detect."""
    from lingua import Language
    return {_code(lang): _DISPLAY.get(lang.name, lang.name.title()) for lang in Language.all()}


def parse_language(text: str) -> str:
    """"Italian" / "italian" / "it" → "it"; "" if lingua can't detect that language."""
    t = (text or "").strip().lower()
    names = language_names()
    if t in names:
        return t
    if t in _ALIASES:
        return _ALIASES[t]
    return next((code for code, name in names.items() if name.lower() == t), "")


@lru_cache(maxsize=8)
def _detector(codes: frozenset[str]):
    from lingua import IsoCode639_1, Language, LanguageDetectorBuilder
    langs = set()
    for c in codes:
        for iso in (["nb", "nn"] if c == "nb" else [c]):
            langs.add(Language.from_iso_code_639_1(getattr(IsoCode639_1, iso.upper())))
    return LanguageDetectorBuilder.from_languages(*langs).build()


@lru_cache(maxsize=8)
def language_detector(extra: frozenset[str] = frozenset()):
    """A cached `detect(text) -> [(iso code, confidence), …]` over BASE + `extra`."""
    detector = _detector(frozenset(BASE) | {c for c in extra if c in language_names()})

    @lru_cache(maxsize=4096)
    def _detect(text: str) -> tuple[tuple[str, float], ...]:
        merged: dict[str, float] = {}
        for c in detector.compute_language_confidence_values(text):
            code = _code(c.language)
            merged[code] = merged.get(code, 0.0) + c.value
        return tuple(sorted(merged.items(), key=lambda kv: -kv[1]))

    return lambda text: list(_detect(text))


def detect_language(text: str) -> list[tuple[str, float]]:
    """[(iso code, confidence), …] best first, over the base languages."""
    return language_detector()(text)
