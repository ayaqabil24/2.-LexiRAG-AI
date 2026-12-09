import json
from types import SimpleNamespace
from dataclasses import replace

import pytest

from lexirag.rag.chatbot import Chatbot, evidence_units, language_of, validated_response
from lexirag.rag.chunking import MAX_CHARS, Passage, SourcePage, read_passages
from lexirag.rag.retriever import Hit, SearchResult, filter_hits, requested_article, requested_law


def row(page, text, status="text", filename="law.pdf"):
    return {
        "page": page, "file": filename, "text": text, "status": status,
        "pdf_page_label": str(page), "source_page_url": f"https://example.invalid/{filename}#page={page}",
        "title": "Loi de test", "law_number": "12-34", "language": "fr",
    }


def test_chunking_preserves_two_pages_and_does_not_cross_ocr_gap(tmp_path):
    rows = [
        row(1, "Préambule\nArticle premier\nLe contrat est conclu"),
        row(2, "dans les conditions prévues.\nArticle 2-1\nTexte suivant."),
        row(3, "Image", "ocr_candidate"),
        row(4, "Suite non attribuable.\nArticle 3\nDernier texte."),
        row(5, "Page à vérifier.", "encoding_review"),
    ]
    source = tmp_path / "pages.jsonl"
    source.write_text("\n".join(json.dumps(item) for item in rows), encoding="utf-8")
    passages, duplicates = read_passages(source)
    assert duplicates == 0
    assert [item.article for item in passages] == ["1", "2-1", "3"]
    assert [page.number for page in passages[0].pages] == [1, 2]
    assert "dans les conditions" in passages[0].text
    assert all("Suite non attribuable" not in passage.text for passage in passages)
    assert all(page.number not in {3, 5} for passage in passages for page in passage.pages)


def test_long_arabic_article_and_exact_deduplication(tmp_path):
    body = "2 المادة\n" + "نص قانوني طويل يتضمن أحكاما واضحة. " * 50
    source = tmp_path / "pages.jsonl"
    source.write_text("\n".join(json.dumps(row(1, body, filename=name))
                                for name in ("one.pdf", "two.pdf")), encoding="utf-8")
    passages, duplicates = read_passages(source)
    assert len(passages) >= 2
    assert duplicates == len(passages)
    assert all(p.article == "2" and len(p.text) <= MAX_CHARS for p in passages)
    assert len({p.id for p in passages}) == len(passages)


def sample_hit():
    passage = Passage("id", "Le contrat doit être signé par les deux parties.", "Titre",
                      "12-34", "fr", "test.pdf",
                      "2", (SourcePage(3, "18", "https://example.invalid/law#page=3"),))
    return Hit(passage, 0.74)


def test_cosine_threshold_is_inclusive():
    raw = {
        "ids": [["one", "two"]], "documents": [["article one", "article two"]],
        "distances": [[0.25, 0.65]], "metadatas": [[{
            "title": "Loi", "law": "12-34", "language": "fr", "filename": "law.pdf",
            "article": "4", "pages": "[]",
        }] * 2],
    }
    result = filter_hits(raw, 0.75, 2)
    assert result.best_similarity == 0.75
    assert [hit.passage.id for hit in result.hits] == ["one"]
    assert filter_hits(raw, 0.76, 2).hits == ()


@pytest.mark.parametrize("content", [
    "hors format",
    '{"answer":"Oui","evidence":[5]}',
    '{"answer":"Oui","evidence":["citation inventée"]}',
    '{"answer":"Oui","evidence":[true]}',
    '{"answer":"Oui","evidence":[]}',
])
def test_unverified_evidence_is_rejected(content):
    assert validated_response(content, evidence_units([sample_hit()])) == ("", ())


def test_citation_comes_from_passage_instead_of_model():
    answer, citations = validated_response(json.dumps({
        "answer": "La signature des deux parties est requise.",
        "evidence": [1],
    }), evidence_units([sample_hit()]))
    assert answer.startswith("La signature")
    assert citations[0].article == "2"
    assert citations[0].pages[0]["url"] == "https://example.invalid/law#page=3"


def test_low_similarity_refuses_without_generation():
    retriever = SimpleNamespace(search=lambda _: SearchResult((), 0.23))

    def unexpected(_):
        pytest.fail("La génération ne doit pas être appelée.")

    result = Chatbot(retriever, SimpleNamespace(invoke=unexpected)).ask("ما عاصمة الصين؟")
    assert result.status == "refused"
    assert result.reason == "below_threshold"
    assert result.language == "ar" and result.generation_seconds == 0
    assert language_of("Quel est le numéro de la loi 09-08 ?") == "fr"

def test_requested_article_matches_single_explicit_reference():
    assert requested_article("Que prévoit l’article 143 du Code du travail ?") == "143"
    assert requested_article("كيف تعرّف المادة الأولى المعطيات؟") == "1"
    assert requested_article("Comparer article 2 et article 3") is None


def test_explicit_foreign_law_refuses_before_retrieval():
    def unexpected(_):
        pytest.fail("Aucune recherche pour une juridiction étrangère explicite.")

    result = Chatbot(SimpleNamespace(search=unexpected), None).ask(
        "Quelle est la durée du congé de maternité au Canada selon le droit canadien ?"
    )
    assert result.status == "refused" and result.reason == "outside_jurisdiction"
    assert result.best_similarity is None


def test_generation_uses_verified_original_in_requested_language():
    hit = sample_hit()
    retriever = SimpleNamespace(search=lambda _: SearchResult((hit,), hit.similarity))
    model = SimpleNamespace(invoke=lambda _: SimpleNamespace(
        content='{"answer":"","evidence":[1]}'
    ))
    result = Chatbot(retriever, model).ask("Qui doit signer le contrat ?")
    assert result.status == "answered"
    assert result.answer == result.citations[0].quote == hit.passage.text


def test_requested_law_uses_the_actual_index_titles():
    laws = {
        ("15-95", "Code de commerce"),
        ("09-08", "Protection des personnes physiques"),
        ("1-11-91", "Constitution marocaine de 2011"),
    }
    assert requested_law("Voit-on ce cas dans le Code de commerce marocain ?", laws) == "15-95"
    assert requested_law("كيف تعرّف المادة الأولى من القانون المغربي 09-08 المعطيات؟", laws) == "09-08"
    assert requested_law("Comparer le Code de commerce à la Constitution", laws) is None


def test_source_note_preserves_adala_quote_and_links_to_bulletin():
    hit = sample_hit()
    passage = replace(hit.passage, law="Dahir du 12 août 1913 (sans numéro)",
                      text="Une cause liste de s'obliger.")
    retriever = SimpleNamespace(search=lambda _: SearchResult((Hit(passage, 0.74),), 0.74))
    model = SimpleNamespace(invoke=lambda _: SimpleNamespace(
        content='{"answer":"","evidence":[1]}'
    ))
    result = Chatbot(retriever, model).ask("Que prévoit le texte ?")
    assert "cause liste" in result.citations[0].quote
    assert "cause licite" in result.notes[0].text
    assert "BO_6950_Fr.pdf#page=89" in result.notes[0].url
