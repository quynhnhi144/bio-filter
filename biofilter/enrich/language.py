"""Bio language detection with `lingua` (offline, Apache-2.0, accurate on short text).

Near neighbours (Norwegian, Italian, Slovak…) are included on purpose: without them a
Norwegian bio would be forced into "Danish" and a Portuguese one into "Spanish", a Slovak one into "Czech".
"""

from functools import lru_cache

_CODES = {
    "ENGLISH": "en", "GERMAN": "de", "DUTCH": "nl", "SWEDISH": "sv", "FINNISH": "fi", "SPANISH": "es",
    "DANISH": "da", "BOKMAL": "nb", "NYNORSK": "nb", "FRENCH": "fr", "ITALIAN": "it", "PORTUGUESE": "pt",
    "POLISH": "pl", "CZECH": "cs", "SLOVAK": "sk",
}


@lru_cache(maxsize=1)
def _detector():
    from lingua import Language, LanguageDetectorBuilder
    return LanguageDetectorBuilder.from_languages(*(getattr(Language, n) for n in _CODES)).build()


@lru_cache(maxsize=4096)
def _detect(text: str) -> tuple[tuple[str, float], ...]:
    merged: dict[str, float] = {}
    for c in _detector().compute_language_confidence_values(text):
        code = _CODES[c.language.name]
        merged[code] = merged.get(code, 0.0) + c.value  # Bokmål + Nynorsk → Norwegian
    return tuple(sorted(merged.items(), key=lambda kv: -kv[1]))


def detect_language(text: str) -> list[tuple[str, float]]:
    """[(iso code, confidence), …] best first."""
    return list(_detect(text))
