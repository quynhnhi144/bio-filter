"""First name → gender, from the offline `gender-guesser` dictionary (~40k names, GPLv3)."""

from functools import lru_cache

from biofilter.core.gender import FEMALE, MALE


@lru_cache(maxsize=1)
def _detector():
    import gender_guesser.detector as gd
    return gd.Detector(case_sensitive=False)


@lru_cache(maxsize=4096)
def name_gender(first_name: str) -> str | None:
    """FEMALE / MALE, or None for unisex ('andy') and unknown names."""
    g = _detector().get_gender(first_name)
    if g in ("female", "mostly_female"):
        return FEMALE
    if g in ("male", "mostly_male"):
        return MALE
    return None
