from dataclasses import dataclass, fields

from biofilter.core.links import profile_url


@dataclass
class Profile:
    platform: str
    username: str
    name: str = ""
    bio: str = ""
    bio_link: str = ""
    email: str = ""
    source: str = ""   # which adapter found it: brave / apify / ig_graph / fake
    query: str = ""    # the search phrase that surfaced it (drives query stats)
    enriched: bool = False
    gender: str = ""           # core.gender label, set after keyword matching
    gender_reasons: str = ""
    country: str = ""          # core.locale: target country code / other country code / ""
    language: str = ""         # ISO code of the bio's language
    locale_reasons: str = ""

    @property
    def url(self) -> str:
        return profile_url(self.platform, self.username)

    def fill_from(self, other: "Profile") -> None:
        """Keep what we have; take the other copy's values only for fields still empty."""
        for f in fields(self):
            if f.type is str and not getattr(self, f.name) and getattr(other, f.name):
                setattr(self, f.name, getattr(other, f.name))
