"""Délimitation des articles et préparation des passages indexables."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from lexirag.ingestion.prepare_corpus import ARTICLE


MAX_CHARS = 1200
OVERLAP_CHARS = 120
NUMBER = re.compile(r"\d+(?:[ \t]*[-–.][ \t]*\d+)*")
PAGE_NUMBER = re.compile(r"^\s*[-–]\s*\d+\s*[-–]\s*$", re.M)


@dataclass(frozen=True)
class SourcePage:
    number: int
    label: str
    url: str


@dataclass(frozen=True)
class Passage:
    id: str
    text: str
    title: str
    law: str
    language: str
    filename: str
    article: str
    pages: tuple[SourcePage, ...]


def article_number(heading: str) -> str:
    match = NUMBER.search(heading)
    if match:
        number = "".join(str(int(char)) if char.isdecimal() else char for char in match.group())
        number = re.sub(r"\s+", "", number).replace("–", "-")
        suffix = re.search(r"\b(bis|ter|quater)\s*$", heading, re.I)
        return f"{number} {suffix.group().lower()}" if suffix else number
    return "1"


def split_pages(records):
    """Émet les articles et leurs segments paginés dans l'ordre du PDF."""
    article = None
    segments = []
    filename = None
    previous_page = None
    for row in records:
        current_file = row["file"]
        page_number = row["page"]
        gap = previous_page is None or page_number != previous_page + 1
        if current_file != filename or gap or row["status"] != "text":
            if segments:
                yield article, segments
            article, segments = None, []
        filename, previous_page = current_file, page_number
        if row["status"] != "text":
            continue
        text = PAGE_NUMBER.sub("", row["text"])
        start = 0
        for heading in ARTICLE.finditer(text):
            leading = text[start:heading.start()].strip()
            if article is not None and leading:
                segments.append((row, leading))
            if segments:
                yield article, segments
            article = article_number(heading.group())
            segments = []
            start = heading.start()
        trailing = text[start:].strip()
        if article is not None and trailing:
            segments.append((row, trailing))
    if segments:
        yield article, segments


def chunks(article, segments):
    spans = []
    offset = 0
    for row, fragment in segments:
        spans.append((offset, offset + len(fragment), row))
        offset += len(fragment) + 1
    text = "\n".join(fragment for _, fragment in segments)
    start = 0
    while start < len(text):
        stop = min(start + MAX_CHARS, len(text))
        if stop < len(text):
            boundary = max(text.rfind("\n", start + MAX_CHARS // 2, stop),
                           text.rfind(" ", start + MAX_CHARS // 2, stop))
            if boundary > start:
                stop = boundary
        content = text[start:stop].strip()
        if content:
            pages = tuple(
                SourcePage(row["page"], row["pdf_page_label"], row["source_page_url"])
                for left, right, row in spans if left < stop and right > start
            )
            row = segments[0][0]
            canonical = " ".join(content.casefold().split())
            key = json.dumps([row["law_number"], row["language"], article, canonical],
                             ensure_ascii=False)
            yield Passage(sha256(key.encode()).hexdigest(), content, row["title"],
                          row["law_number"], row["language"], row["file"], article, pages)
        if stop == len(text):
            break
        next_start = max(start + 1, stop - OVERLAP_CHARS)
        while next_start < stop and not text[next_start - 1].isspace():
            next_start += 1
        start = next_start


def read_passages(path: Path) -> tuple[list[Passage], int]:
    seen = {}
    duplicates = 0
    with path.open(encoding="utf-8") as stream:
        for article, segments in split_pages(json.loads(line) for line in stream):
            for passage in chunks(article, segments):
                if passage.id in seen:
                    duplicates += 1
                else:
                    seen[passage.id] = passage
    return list(seen.values()), duplicates
