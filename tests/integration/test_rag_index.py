import json
from pathlib import Path

import pytest

from lexirag.rag.chunking import read_passages
from lexirag.rag.retriever import open_query_index


ROOT = Path(__file__).resolve().parents[2]


def test_persisted_index_matches_all_unique_eligible_passages():
    index = ROOT / "artifacts/chroma/lexirag"
    if not (index / "manifest.json").is_file():
        pytest.skip("Construire l'index local avec dvc repro index_articles")
    source = ROOT / "data/processed/pages.jsonl"
    passages, duplicates = read_passages(source)
    before = (index / "chroma.sqlite3").read_bytes()
    collection, manifest = open_query_index(index)
    assert manifest["passages"] == len(passages) == collection.count()
    assert manifest["duplicates_removed"] == duplicates
    assert set(collection.get(include=[])["ids"]) == {passage.id for passage in passages}

    target = next(
        passage for passage in passages
        if passage.filename == "code-travail.pdf" and passage.article == "143"
    )
    saved = collection.get(ids=[target.id], include=["embeddings", "metadatas"])
    assert len(saved["embeddings"][0]) == 1024
    assert saved["metadatas"][0]["article"] == "143"
    assert [page["number"] for page in json.loads(saved["metadatas"][0]["pages"])] == [
        page.number for page in target.pages
    ]
    assert (index / "chroma.sqlite3").read_bytes() == before
