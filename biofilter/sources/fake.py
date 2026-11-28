"""Offline source for `--dry-run` and tests: no keys, no network, no cost."""

from biofilter.core.links import INSTAGRAM, TIKTOK
from biofilter.models import Profile

SAMPLE = [
    Profile(INSTAGRAM, "ugcbyjennikonen", "Jenni | UGC | Digital Marketing Solutions",
            "Creating content around the World\nFinnish | English\nThailand | SOON Finland",
            "https://linktr.ee/jennikonen.ugc"),
    Profile(TIKTOK, "silje.h.olesen_ugc", "silje.h.olesen_UGC",
            "velkommen til mit UGC portfølge\nher poster jeg mit eget UGC content"),
    Profile(INSTAGRAM, "travelwithanna", "Anna", "Travel diaries from Lisbon"),
    Profile(INSTAGRAM, "mia.creates", "Mia", "Content creator", "https://mia-ugc.carrd.co"),
    Profile(TIKTOK, "foodie.lars", "Lars", "Food & coffee in Oslo"),
]


class FakeSource:
    name = "fake"

    def __init__(self, profiles: list[Profile] | None = None):
        self.profiles = profiles if profiles is not None else SAMPLE

    def search(self, query: str) -> list[Profile]:
        return [
            Profile(p.platform, p.username, p.name, p.bio, p.bio_link, source=self.name, query=query)
            for p in self.profiles
        ]
