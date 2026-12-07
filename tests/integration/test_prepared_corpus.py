import csv
import json
from pathlib import Path

import pytest


DATA = Path(__file__).resolve().parents[2] / "data"


def test_prepared_corpus_preserves_provenance_and_page_order():
    pages_path = DATA / "processed" / "pages.jsonl"
    report_path = DATA / "processed" / "quality_report.json"
    if not pages_path.is_file() or not report_path.is_file():
        pytest.skip("Exécuter dvc repro pour préparer le corpus local")

    with (DATA / "metadata.csv").open(encoding="utf-8", newline="") as stream:
        metadata = {row["file"]: row for row in csv.DictReader(stream)}
    with pages_path.open(encoding="utf-8") as stream:
        pages = [json.loads(line) for line in stream]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert len(pages) == report["pages"]
    assert len({row["sha256"] for row in metadata.values()}) == report["documents"]
    assert set(metadata) == {page["file"] for page in pages}

    by_file = {name: [] for name in metadata}
    for page in pages:
        by_file[page["file"]].append(page)
        row = metadata[page["file"]]
        assert page["sha256"] == row["sha256"]
        assert page["source_page_url"] == f"{row['official_url']}#page={page['page']}"
    for name, records in by_file.items():
        assert [page["page"] for page in records] == list(
            range(1, int(metadata[name]["pdf_pages"]) + 1)
        )

    assert any(
        "Article 10" in page["article_headings"] for page in by_file["constitution-2011-adala.pdf"]
    )
    assert any("2 المادة" in page["article_headings"] for page in by_file["loi-31-08-ar.pdf"])
    assert all(page["status"] == "ocr_candidate" for page in by_file["constitution-2011-bo.pdf"])
    for status in ("text", "ocr_candidate", "no_text", "encoding_review"):
        assert sum(page["status"] == status for page in pages) == report[f"{status}_pages"]
