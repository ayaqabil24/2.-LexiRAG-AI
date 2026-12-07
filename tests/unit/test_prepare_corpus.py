import csv
from hashlib import sha256
import json

import pytest
from pypdf import PdfWriter

from lexirag.ingestion.prepare_corpus import (
    METADATA_FIELDS,
    article_headings,
    clean_text,
    page_status,
    prepare,
    suspect_encoding,
)


def test_cleaning_preserves_article_numbers_and_original_references():
    text = "  Article\u00a0 2-1\r\n\r\n\r\nBO n° 46, p. 78.\x00\n  Art. 5 bis — suite"
    cleaned = clean_text(text)
    assert cleaned == "Article 2-1\n\nBO n° 46, p. 78.\nArt. 5 bis — suite"
    assert article_headings(cleaned) == ["Article 2-1", "Art. 5 bis"]
    assert article_headings("Voir article 3.\nالمادة ١٢\n2 المادة\nArticle premier") == [
        "المادة ١٢", "2 المادة", "Article premier",
    ]


@pytest.mark.parametrize(
    ("text", "has_images", "status"),
    [
        ("", False, "no_text"),
        ("", True, "ocr_candidate"),
        ("123", True, "ocr_candidate"),
        ("Article premier", False, "text"),
        ("Texte suffisamment long pour une page illustrée", True, "text"),
    ],
)
def test_image_page_classification(text, has_images, status):
    assert page_status(text, has_images) == status


@pytest.fixture
def blank_corpus(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    pdf = raw / "fixture.pdf"
    writer = PdfWriter()
    writer.add_blank_page(72, 72)
    writer.add_blank_page(72, 72)
    writer.write(pdf)
    row = dict.fromkeys(METADATA_FIELDS, "")
    row.update(
        file=pdf.name, official_url="https://example.invalid/fixture.pdf",
        sha256=sha256(pdf.read_bytes()).hexdigest(), bytes=pdf.stat().st_size,
        pdf_pages=2,
    )
    metadata = tmp_path / "metadata.csv"
    with metadata.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=sorted(row))
        writer.writeheader()
        writer.writerow(row)
    return raw, pdf, metadata, tmp_path / "processed"


def test_preparation_keeps_empty_pages_and_reproduces_identical_files(blank_corpus):
    raw, _, metadata, output = blank_corpus
    report = prepare(raw, metadata, output)
    pages = output / "pages.jsonl"
    first_run = pages.read_bytes()
    records = [json.loads(line) for line in first_run.decode("utf-8").splitlines()]
    assert [record["page"] for record in records] == [1, 2]
    assert records[1]["pdf_page_label"] == "2"
    assert records[1]["source_page_url"] == "https://example.invalid/fixture.pdf#page=2"
    assert report["documents_detail"][0]["no_text_pages"] == [1, 2]
    assert prepare(raw, metadata, output) == report
    assert pages.read_bytes() == first_run


def test_preparation_rejects_modified_pdf_without_replacing_outputs(blank_corpus):
    raw, pdf, metadata, output = blank_corpus
    prepare(raw, metadata, output)
    report = output / "quality_report.json"
    original = report.read_bytes()
    with pdf.open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="Intégrité invalide"):
        prepare(raw, metadata, output)
    assert report.read_bytes() == original



def test_broken_font_maps_are_flagged_before_cleaning():
    extracted = "5R\x03\x03\x03DXPH"
    assert suspect_encoding(extracted)
    assert page_status(clean_text(extracted), has_images=True, encoding_warning=True) == "ocr_candidate"
    assert page_status(clean_text(extracted), has_images=False, encoding_warning=True) == "encoding_review"
    assert not suspect_encoding("Article 5\nTexte accentué\t\uf02d")
