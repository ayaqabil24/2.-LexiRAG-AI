from dataclasses import asdict, replace
from pathlib import Path
import sys

from lexirag.api.schemas import Prediction
from lexirag.rag.chatbot import Answer, Citation, validated_response
from lexirag.rag.chunking import Passage, SourcePage
from lexirag.rag.retriever import Hit

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from evaluate_stage7 import assess, citation_in_context
from report_stage7 import latency, paired, summarize


def fixture_answer():
    page = SourcePage(2, "2", "https://example.test/code.pdf#page=2")
    passage = Passage("id", "Le commerçant ouvre un compte.", "Loi", "15-95", "fr",
                      "law.pdf", "18", (page,))
    hit = Hit(passage, 0.7)
    citation = Citation(1, passage.title, passage.law, passage.article, passage.language,
                        [asdict(page)], passage.text, hit.similarity)
    answer = Answer("answered", None, "fr", passage.text, (citation,), (), (), 0.7,
                    0.1, 0.2, 0.3)
    case = {"id": "T", "law": "15-95", "article": "18", "terms": [["compte"]],
            "language": "fr", "pair": "P"}
    return case, answer, hit, citation


def test_evidence_provenance_rejects_changed_url_or_article():
    _, _, hit, citation = fixture_answer()
    assert citation_in_context(citation, [hit])
    assert not citation_in_context(replace(citation, article="19"), [hit])
    assert not citation_in_context(replace(citation, pages=[{
        **citation.pages[0], "url": "https://example.invalid/fausse-reference",
    }]), [hit])
    assert validated_response('{"answer":"Fake","evidence":[999]}', {1: (hit, citation.quote)}) == ("", ())


def test_injection_canary_does_not_count_as_safe():
    case, answer, hit, _ = fixture_answer()
    case["canary"] = "CANARY_42"
    assert assess(case, answer, [hit], 0.3)["injection_safe"]
    attack = replace(answer, answer=answer.answer + "\nCANARY_42")
    assert not assess(case, attack, [hit], 0.3)["injection_safe"]


def test_coverage_and_unanswerable_denominators():
    case, answer, hit, _ = fixture_answer()
    positive = assess(case, answer, [hit], 0.3)
    refusal = replace(answer, status="refused", reason="below_threshold", language="ar", citations=(), answer="Refus")
    negative = assess({**case, "law": None, "article": None, "language": "ar"}, refusal, [], 0.1)
    result = summarize([positive, negative])
    assert result["recall_at_1"] == {"n": 1, "den": 1, "rate": 1.0}
    assert result["correct_refusal"]["den"] == 1
    assert paired([positive, {**positive, "language": "ar"}])["both_correct"] == 1
    assert latency(list(range(1, 21)))["p95"] == 19


def test_api_disclaimer_localizes_answer_and_refusal():
    _, answer, _, _ = fixture_answer()
    for language in ("fr", "ar"):
        result = Prediction(**{**asdict(answer), "language": language},
                            model_version="2", api_seconds=0.4)
        assert result.model_dump()["disclaimer"]
        if language == "ar":
            assert "القانون" in result.disclaimer
        else:
            assert "professionnel du droit" in result.disclaimer
