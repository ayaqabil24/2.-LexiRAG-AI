"""Recherche vectorielle des passages juridiques avec seuil cosinus."""

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import unicodedata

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


LAW_NUMBER = re.compile(
    r"(?:\bloi(?:\s+marocaine)?(?:\s*n[°o]\s*)?|القانون(?:\s+المغربي)?(?:\s+رقم)?)"
    r"\s+(\d{2}\s*[-–.]\s*\d{2})(?!\d)", re.I
)


def field_text(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(re.sub(r"\bmarocain(?:e|es|s)?\b", "", value).split())


def requested_law(question, laws):
    query = field_text(question)
    supplied_numbers = {re.sub(r"\s+", "", part).replace("–", "-").replace(".", "-")
                        for part in LAW_NUMBER.findall(question)}
    selected = set()
    for law, title in laws:
        label = field_text(title).removeprefix("dahir formant ")
        if label.startswith("constitution "):
            label = "constitution"
        if law in supplied_numbers or re.search(rf"(?<!\w){re.escape(label)}(?!\w)", query):
            selected.add(law)
    return next(iter(selected)) if len(selected) == 1 else None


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


_QUERY_SNAPSHOTS: list[TemporaryDirectory] = []


def open_query_index(index: Path):
    """Ouvre Chroma sur une copie locale afin de préserver la sortie DVC."""
    if not (index / "manifest.json").is_file():
        raise FileNotFoundError(f"Index absent ou incomplet : {index}. Exécuter dvc repro.")
    work = Path(__file__).resolve().parents[3] / "work" / "rag"
    work.mkdir(parents=True, exist_ok=True)
    directory = TemporaryDirectory(prefix="query-index-", dir=work, ignore_cleanup_errors=True)
    try:
        snapshot = Path(directory.name) / "chroma"
        shutil.copytree(index, snapshot)
        collection, manifest = open_index(snapshot)
    except Exception:
        directory.cleanup()
        raise
    _QUERY_SNAPSHOTS.append(directory)
    return collection, manifest


class Retriever:
    def __init__(self, index: Path, base_url: str, threshold: float, top_k: int):
        if not -1.0 <= threshold <= 1.0:
            raise ValueError("Le seuil cosinus doit être compris entre -1 et 1.")
        if not 1 <= top_k <= 8:
            raise ValueError("top-k doit être compris entre 1 et 8.")
        self.threshold = threshold
        self.top_k = top_k
        self.collection, self.manifest = open_query_index(index)
        self.laws = {(meta["law"], meta["title"]) for meta in self.collection.get(include=["metadatas"])["metadatas"]}
        self.client = Client(host=base_url, timeout=120)
        if model_digest(self.client) != self.manifest["embedding_digest"]:
            raise ValueError("BGE-M3 ne correspond pas au modèle utilisé pour l'index.")

    def search(self, question: str) -> SearchResult:
        vector = embed(self.client, [question], keep_alive=0)[0]
        refs = {"article": requested_article(question), "law": requested_law(question, self.laws)}
        filters = [{field: value} for field, value in refs.items() if value is not None]
        where = {"$and": filters} if len(filters) > 1 else next(iter(filters), None)
        raw = self.collection.query(
            query_embeddings=[vector],
            n_results=min(self.top_k, self.manifest["passages"]),
            include=["documents", "metadatas", "distances"],
            where=where,
        )
        return filter_hits(raw, self.threshold, self.top_k)
