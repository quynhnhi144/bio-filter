"""Discovery adapters: each turns a search phrase into candidate `Profile`s.

Adding a source = one module exposing `name` and `search(query) -> list[Profile]`.
A source that fails is logged and skipped; the run carries on with the others.
"""
