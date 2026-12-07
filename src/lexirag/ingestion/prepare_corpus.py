"""Prépare le corpus PDF par page, avec contrôle d'intégrité et repérage OCR."""

import argparse
import csv
from hashlib import file_digest
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unicodedata

from pypdf import PdfReader


ARTICLE = re.compile(
    r"(?im)^[^\S\n]*(?:articles?\b|art\.|المادة|الفصل)[^\S\n]*"
    r"(?:premi[eè]r(?:e)?\b|الأولى|الأول|\d+(?:[ \t]*[-–.][ \t]*\d+)*"
    r"(?:er\b|[ \t]+(?:bis|ter|quater)\b)?)"
    r"|^[^\S\n]*\d+(?:[ \t]*[-–.][ \t]*\d+)*[ \t]+(?:المادة|الفصل)(?=\s|$)"
)
MIN_IMAGE_PAGE_LETTERS = 40
METADATA_FIELDS = {
    "file", "title", "law_number", "language", "publication_date", "official_url",
    "collected_on", "license", "edition", "download_url", "sha256", "bytes", "pdf_pages",
}


def clean_text(text: str) -> str:
    """Retire les contrôles et espaces parasites en gardant la structure des lignes."""
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = "".join(
        char for char in text if char in "\n\t" or unicodedata.category(char) != "Cc"
    )
    text = "\n".join(re.sub(r"[^\S\n]+", " ", line).strip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def article_headings(text: str) -> list[str]:
    """Relève les intitulés repérés en début de ligne, tels qu'extraits."""
    return [match.group().strip() for match in ARTICLE.finditer(text)]


def load_metadata(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not METADATA_FIELDS.issubset(reader.fieldnames or []):
            raise ValueError(f"Colonnes manquantes dans {path}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"Métadonnées vides : {path}")
    names = [row["file"] for row in rows]
    if len(names) != len(set(names)) or any(
        not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.pdf", name or "") for name in names
    ):
        raise ValueError("Noms de PDF invalides ou en double dans les métadonnées")
    return sorted(rows, key=lambda row: row["file"])


def suspect_encoding(text: str) -> bool:
    unusual = sum(
        char == "\ufffd" or (char not in "\n\r\t" and unicodedata.category(char) == "Cc")
        for char in text
    )
    return unusual >= 3 or "(cid:" in text


def page_status(text: str, has_images: bool, encoding_warning: bool = False) -> str:
    letters = sum(char.isalpha() for char in text)
    if has_images and (letters < MIN_IMAGE_PAGE_LETTERS or encoding_warning):
        return "ocr_candidate"
    if encoding_warning:
        return "encoding_review"
    if not text:
        return "no_text"
    return "text"


def prepare(raw_dir: Path, metadata_path: Path, output_dir: Path) -> dict:
    metadata = load_metadata(metadata_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    summaries = []
    with TemporaryDirectory(prefix=".prepare-", dir=output_dir) as temporary:
        staging = Path(temporary)
        with (staging / "pages.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
            for row in metadata:
                pdf = raw_dir / row["file"]
                with pdf.open("rb") as source:
                    checksum = file_digest(source, "sha256").hexdigest()
                    if checksum != row["sha256"] or source.tell() != int(row["bytes"]):
                        raise ValueError(f"Intégrité invalide : {pdf}")
                    source.seek(0)
                    reader = PdfReader(source)
                    if len(reader.pages) != int(row["pdf_pages"]):
                        raise ValueError(f"Nombre de pages invalide : {pdf}")
                    summary = {
                        "file": row["file"], "pages": len(reader.pages),
                        "text_pages": 0, "article_headings": 0,
                        "ocr_candidate_pages": [], "no_text_pages": [],
                        "encoding_review_pages": [], "encoding_warning_pages": [],
                    }
                    labels = reader.page_labels
                    for number, page in enumerate(reader.pages, start=1):
                        extracted = page.extract_text() or ""
                        encoding_warning = suspect_encoding(extracted)
                        text = clean_text(extracted)
                        status = page_status(text, bool(page.images.keys()), encoding_warning)
                        if encoding_warning:
                            summary["encoding_warning_pages"].append(number)
                        headings = article_headings(text)
                        summary["article_headings"] += len(headings)
                        if status == "text":
                            summary["text_pages"] += 1
                        else:
                            summary[f"{status}_pages"].append(number)
                        record = {
                            **row,
                            "page": number,
                            "pdf_page_label": labels[number - 1],
                            "source_page_url": f"{row['official_url']}#page={number}",
                            "article_headings": headings,
                            "status": status,
                            "encoding_warning": encoding_warning,
                            "text": text,
                        }
                        stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                    summaries.append(summary)
        report = {
            "documents": len(summaries),
            "pages": sum(row["pages"] for row in summaries),
            "text_pages": sum(row["text_pages"] for row in summaries),
            "ocr_candidate_pages": sum(len(row["ocr_candidate_pages"]) for row in summaries),
            "no_text_pages": sum(len(row["no_text_pages"]) for row in summaries),
            "encoding_review_pages": sum(len(row["encoding_review_pages"]) for row in summaries),
            "encoding_warning_pages": sum(len(row["encoding_warning_pages"]) for row in summaries),
            "article_headings": sum(row["article_headings"] for row in summaries),
            "documents_detail": summaries,
        }
        (staging / "quality_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n",
        )
        for name in ("pages.jsonl", "quality_report.json"):
            (staging / name).replace(output_dir / name)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--metadata", type=Path, default=Path("data/metadata.csv"))
    parser.add_argument("--output", type=Path, default=Path("data/processed"))
    args = parser.parse_args()
    report = prepare(args.raw, args.metadata, args.output)
    print(f"{report['documents']} documents et {report['pages']} pages traités.")


if __name__ == "__main__":
    main()
