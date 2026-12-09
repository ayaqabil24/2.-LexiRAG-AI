from datetime import date
import json
from pathlib import Path

from scripts.detect_rag_drift import audit_corpus, compare, summarize


ROOT = Path(__file__).resolve().parents[2]
POLICY = json.loads((ROOT / "deploy/monitoring/drift-policy.json").read_text(encoding="utf-8-sig"))


def test_drift_requires_volume_and_annotations():
    baseline = summarize([{"language": "fr", "status": "answered", "best_similarity": 0.65,
                           "wall_seconds": 18, "covered": True, "rank": 1}] * 20)
    anomaly = {"language": "ar", "status": "refused", "best_similarity": 0.28, "api_seconds": 120}
    low_volume = compare(baseline, summarize([anomaly]), POLICY)
    assert all(value is None for value in low_volume.values())
    signals = compare(baseline, summarize([anomaly] * 24), POLICY)
    assert signals["latency"] and signals["refusal"] and signals["language_mix"]
    assert signals["similarity_ar"] and signals["relevance_annotated"] is None
    annotated = {**anomaly, "rank": None, "covered": True}
    assert compare(baseline, summarize([annotated] * 24), POLICY)["relevance_annotated"] is True


def test_corpus_review_age_is_explicit():
    assert audit_corpus(None, date(2026, 12, 9), 90)["review_due"]
    assert not audit_corpus(date(2026, 12, 1), date(2026, 12, 9), 90)["review_due"]
