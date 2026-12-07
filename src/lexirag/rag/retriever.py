"""Recherche vectorielle des passages juridiques avec seuil cosinus."""

from dataclasses import dataclass
from pathlib import Path
import re

from ollama import Client

from lexirag.rag.chunking import Passage, article_number
from lexirag.vector_store.chroma_index import embed, model_digest, open_index, passage_from_hit


REQUESTED_ARTICLE = re.compile(
    r"(?i)(?:\barticle\s+|\bart\.\s*|المادة\s+|الفصل\s+)"
    r"(?:premier\b|الأولى|الأول|\d+(?:[ \t]*[-–.][ \t]*\d+)*"
    r"(?:[ \t]+(?:bis|ter|quater)\b)?)"
)


def requested_article(question):
    numbers = {article_number(match.group()) for match in REQUESTED_ARTICLE.finditer(question)}
    return next(iter(numbers)) if len(numbers) == 1 else None


@dataclass(frozen=True)
class Hit:
    passage: Passage
    similarity: float


@dataclass(frozen=True)
class SearchResult:
    hits: tuple[Hit, ...]
    best_similarity: float | None


def filter_hits(raw, threshold, top_k):
    rows = zip(raw["ids"][0], raw["documents"][0], raw["metadatas"][0], raw["distances"][0])
    hits = []
    best = None
    for identifier, content, metadata, distance in rows:
        similarity = 1.0 - float(distance)
        if best is None:
            best = similarity
        if similarity >= threshold:
            hits.append(Hit(passage_from_hit(identifier, content, metadata), similarity))
        if len(hits) == top_k:
            break
    return SearchResult(tuple(hits), best)


class Retriever:
    def __init__(self, index: Path, base_url: str, threshold: float, top_k: int):
        if not -1.0 <= threshold <= 1.0:
            raise ValueError("Le seuil cosinus doit être compris entre -1 et 1.")
        if not 1 <= top_k <= 8:
            raise ValueError("top-k doit être compris entre 1 et 8.")
        self.threshold = threshold
        self.top_k = top_k
        self.collection, self.manifest = open_index(index)
        self.client = Client(host=base_url, timeout=120)
        if model_digest(self.client) != self.manifest["embedding_digest"]:
            raise ValueError("BGE-M3 ne correspond pas au modèle utilisé pour l'index.")

    def search(self, question: str) -> SearchResult:
        vector = embed(self.client, [question], keep_alive=0)[0]
        article = requested_article(question)
        raw = self.collection.query(
            query_embeddings=[vector],
            n_results=min(self.top_k, self.manifest["passages"]),
            include=["documents", "metadatas", "distances"],
            where={"article": article} if article is not None else None,
        )
        return filter_hits(raw, self.threshold, self.top_k)
