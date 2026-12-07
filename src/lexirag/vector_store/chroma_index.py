"""Index Chroma et embeddings Ollama de LexiRAG."""

from dataclasses import asdict
from hashlib import file_digest, sha256
import json
import math
from pathlib import Path
import sqlite3

import chromadb
from ollama import Client

from lexirag.rag.chunking import Passage, SourcePage, read_passages


BASE_URL = "http://127.0.0.1:11434"
EMBED_MODEL = "bge-m3:latest"
COLLECTION = "legal_articles"
DIMENSIONS = 1024
BATCH_SIZE = 12
SCHEMA_VERSION = 1


def model_digest(client):
    for model in client.list().models:
        if model.model == EMBED_MODEL and model.digest:
            return model.digest
    raise RuntimeError(f"Modèle Ollama indisponible : {EMBED_MODEL}")


def embedding_input(passage):
    return f"{passage.title} | {passage.law} | Article {passage.article}\n{passage.text}"


def embed(client, inputs, *, keep_alive="5m"):
    vectors = client.embed(
        model=EMBED_MODEL, input=inputs, truncate=False, keep_alive=keep_alive
    ).embeddings
    if len(vectors) != len(inputs) or any(
        len(vector) != DIMENSIONS or any(not math.isfinite(x) for x in vector)
        for vector in vectors
    ):
        raise RuntimeError("Réponse d'embedding invalide")
    return vectors


def cached_embeddings(db, client, digest, inputs):
    keys = [sha256(f"{digest}\n{item}".encode()).hexdigest() for item in inputs]
    vectors = {}
    missing = {}
    for key, item in zip(keys, inputs):
        record = db.execute("SELECT vector FROM vectors WHERE key = ?", (key,)).fetchone()
        if record:
            vectors[key] = json.loads(record[0])
        else:
            missing[key] = item
    if missing:
        computed = embed(client, list(missing.values()))
        vectors.update(zip(missing, computed))
        db.executemany("INSERT OR REPLACE INTO vectors VALUES (?, ?)",
                       ((key, json.dumps(vectors[key])) for key in missing))
        db.commit()
    return [vectors[key] for key in keys], len(missing)


def build_index(pages: Path, index: Path, cache: Path, base_url, expected_digest):
    passages, duplicates = read_passages(pages)
    if not passages:
        raise ValueError("Aucun passage juridique indexable")
    ollama = Client(host=base_url, timeout=180)
    digest = model_digest(ollama)
    if digest != expected_digest:
        raise ValueError(f"Empreinte BGE-M3 inattendue : {digest}")
    with pages.open("rb") as source:
        corpus_hash = file_digest(source, "sha256").hexdigest()
    manifest = {
        "schema": SCHEMA_VERSION, "corpus_sha256": corpus_hash, "embedding_model": EMBED_MODEL,
        "embedding_digest": digest, "dimensions": DIMENSIONS, "passages": len(passages),
        "duplicates_removed": duplicates, "documents": len({item.filename for item in passages}),
    }
    marker = index / "manifest.json"
    if index.exists() and any(index.iterdir()):
        if marker.is_file() and json.loads(marker.read_text(encoding="utf-8")) == manifest:
            raise ValueError("Index déjà construit. Utiliser dvc repro --force pour le recréer.")
        raise ValueError(f"Utiliser un répertoire d'index vide : {index}")

    index.mkdir(parents=True, exist_ok=True)
    cache.parent.mkdir(parents=True, exist_ok=True)
    collection = chromadb.PersistentClient(path=str(index)).create_collection(
        COLLECTION, embedding_function=None, configuration={"hnsw": {"space": "cosine"}}
    )
    print(json.dumps(manifest, ensure_ascii=False), flush=True)
    db = sqlite3.connect(cache)
    computed = 0
    try:
        db.execute("CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, vector TEXT NOT NULL)")
        for start in range(0, len(passages), BATCH_SIZE):
            batch = passages[start:start + BATCH_SIZE]
            vectors, misses = cached_embeddings(db, ollama, digest, [embedding_input(p) for p in batch])
            computed += misses
            collection.add(
                ids=[p.id for p in batch],
                documents=[p.text for p in batch],
                embeddings=vectors,
                metadatas=[{
                    "title": p.title, "law": p.law, "language": p.language,
                    "filename": p.filename, "article": p.article,
                    "pages": json.dumps([asdict(page) for page in p.pages], ensure_ascii=False),
                } for p in batch],
            )
            if start == 0 or (start // BATCH_SIZE + 1) % 10 == 0:
                print(f"{start + len(batch)}/{len(passages)} passages", flush=True)
    finally:
        db.close()
    if collection.count() != len(passages):
        raise RuntimeError("Nombre de passages indexés incohérent")
    marker.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(passages)} passages indexés, {computed} embeddings calculés", flush=True)
    return manifest


def open_index(index: Path):
    marker = index / "manifest.json"
    if not marker.is_file():
        raise FileNotFoundError(f"Index absent ou incomplet : {index}. Exécuter dvc repro.")
    manifest = json.loads(marker.read_text(encoding="utf-8"))
    if manifest.get("schema") != SCHEMA_VERSION or manifest.get("embedding_model") != EMBED_MODEL:
        raise ValueError("Schéma ou modèle de l'index incompatible. Reconstruire avec DVC.")
    collection = chromadb.PersistentClient(path=str(index)).get_collection(
        COLLECTION, embedding_function=None
    )
    if collection.count() != manifest["passages"]:
        raise ValueError("Index incomplet. Reconstruire avec DVC.")
    return collection, manifest


def passage_from_hit(identifier, content, meta):
    return Passage(identifier, content, meta["title"], meta["law"], meta["language"],
                   meta["filename"], meta["article"],
                   tuple(SourcePage(**page) for page in json.loads(meta["pages"])))
