from datetime import datetime

from biofilter.core.links import INSTAGRAM
from biofilter.models import Profile
from biofilter.run import execute
from biofilter.sources.fake import FakeSource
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
    s = run(store, [FakeSource(), FakeSource([extra])], 2)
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
