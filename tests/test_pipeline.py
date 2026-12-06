from datetime import datetime

from biofilter.core.links import INSTAGRAM
from biofilter.models import Profile
from biofilter.run import execute
from biofilter.sources.fake import SAMPLE, FakeSource
from biofilter.store import MemoryStore


def run(store, sources, day, graph=None):
    return execute(store=store, match_keywords=["UGC"], all_queries=["UGC creator", "UGC food"],
                   queries_per_run=2, search_sources=sources, apify=None, graph=graph,
                   now=datetime(2026, 11, day, 9, 0))


def test_first_run_writes_only_matches_but_remembers_everything():
    store = MemoryStore()
    s = run(store, [FakeSource()], 1)
    assert s.tab == "01-11-2026"
    # sample: jenni, silje, mia (UGC in bio link) match; anna, lars don't
    assert sorted(p.username for p, _ in s.matched) == ["mia.creates", "silje.h.olesen_ugc", "ugcbyjennikonen"]
    assert len(store.seen) == 5  # non-matches too, so we never pay to re-check them
    assert sum(store.seen.values()) == 3


def test_second_day_has_no_duplicates():
    store = MemoryStore()
    run(store, [FakeSource()], 1)
    extra = Profile(INSTAGRAM, "new.ugc.girl", "New", "UGC creator")
    s = run(store, [FakeSource(SAMPLE + [extra])], 2)
    assert [p.username for p, _ in s.matched] == ["new.ugc.girl"]
    assert store.days["02-11-2026"][0][0].username == "new.ugc.girl"


def test_broken_source_is_noted_not_fatal():
    class Broken:
        name = "broken"

        def search(self, q):
            raise RuntimeError("boom")

    s = run(MemoryStore(), [Broken(), FakeSource()], 1)
    assert len(s.matched) == 3
    assert any("broken" in n for n in s.notes)


def test_graph_enrichment_fills_bio_link_before_matching():
    plain = Profile(INSTAGRAM, "quiet.creator", "Q", "Content creator")

    class Graph:
        def enrich(self, p):
            p.bio_link = "https://quiet-ugc.com"
            p.enriched = True
            return True

    s = run(MemoryStore(), [FakeSource([plain])], 1, graph=Graph())
    assert s.enriched == 1
    assert s.matched[0][1] == ["bio_link"]


def test_query_stats_updated():
    store = MemoryStore()
    run(store, [FakeSource()], 1)
    assert store.stats["UGC creator"].runs == 1
    assert store.stats["UGC creator"].new_hits == 3   # first query to surface them gets credit


# --- fallback chain: Searlo → Brave → Apify search ---------------------------

class Engine(FakeSource):
    """A search engine that runs out after `budget` queries."""

    def __init__(self, name, budget, profiles=None):
        super().__init__(profiles)
        self.name, self.budget, self.asked = name, budget, []
        self.exhausted, self.stop_reason = False, ""

    def search(self, q):
        if len(self.asked) >= self.budget:
            self.exhausted, self.stop_reason = True, "hết credit"
            return []
        self.asked.append(q)
        return super().search(q)


class FakeApifySearch:
    name = "apify"

    def __init__(self):
        self.asked = []

    def collect(self, queries, today, spent):
        from biofilter.sources.apify import ApifyResult
        self.asked = list(queries)
        return ApifyResult([Profile(INSTAGRAM, "apify.ugc", "A | UGC", "UGC creator 🇩🇰")], 0.01, "apify ok")


def chain(searlo, brave, apify, always=False):
    return execute(store=MemoryStore(), match_keywords=["UGC"], all_queries=["q1", "q2", "q3"], queries_per_run=3,
                   search_sources=[searlo, brave], apify=apify, graph=None, now=datetime(2026, 12, 6, 9),
                   apify_search_always=always)


def test_brave_untouched_while_searlo_has_credit():
    searlo, brave, apify = Engine("searlo", 10), Engine("brave", 10), FakeApifySearch()
    chain(searlo, brave, apify)
    assert searlo.asked == ["q1", "q2", "q3"] and brave.asked == [] and apify.asked == []


def test_brave_takes_over_the_queries_searlo_could_not_serve():
    searlo, brave, apify = Engine("searlo", 1), Engine("brave", 10), FakeApifySearch()
    chain(searlo, brave, apify)
    assert searlo.asked == ["q1"] and brave.asked == ["q2", "q3"] and apify.asked == []


def test_apify_search_is_the_last_fallback():
    searlo, brave, apify = Engine("searlo", 0), Engine("brave", 1), FakeApifySearch()
    s = chain(searlo, brave, apify)
    assert brave.asked == ["q1"] and apify.asked == ["q2", "q3"]
    assert "apify.ugc" in [p.username for p, _ in s.matched]
    assert any("chuyển sang Apify tự tìm" in n for n in s.notes)


def test_apify_search_every_run_when_configured():
    searlo, brave, apify = Engine("searlo", 10), Engine("brave", 10), FakeApifySearch()
    chain(searlo, brave, apify, always=True)
    assert apify.asked == ["q1", "q2", "q3"]
