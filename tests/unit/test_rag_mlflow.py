import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from experiment_rag import score_retrieval
from registry_rag import compare, rollback


def test_grid_metrics_count_relevant_results_and_refusals():
    cases = [{"id": "a", "law": "65-99", "article": "143"},
             {"id": "b", "law": None, "article": None}]
    def match(score, article):
        return SimpleNamespace(similarity=score, passage=SimpleNamespace(law="65-99", article=article))
    pools = {"a": [match(0.7, "152"), match(0.65, "143")], "b": [match(0.42, "143")]}
    metrics, rows = score_retrieval(cases, pools, 0.48, 2)
    assert metrics["recall_at_k"] == 1
    assert metrics["mrr_at_k"] == 0.5
    assert metrics["refusal_rate"] == 1
    assert rows[0]["rank"] == 2


@pytest.mark.parametrize("status,passed,expected", [
    ("refused", True, True),
    ("answered", False, False),
])
def test_promotion_requires_refusal_and_non_regression(status, passed, expected):
    baseline = [{"id": "a", "split": "test", "law": "65-99", "status": "answered", "passed": True},
                {"id": "b", "split": "test", "law": None, "status": "refused", "passed": True}]
    challenger = [baseline[0], {**baseline[1], "status": status, "passed": passed}]
    report = {"baseline": {"rows": baseline, "metrics": {"test_median_seconds": 2}},
              "challenger": {"rows": challenger, "metrics": {"test_median_seconds": 1}}}
    assert compare(report) is expected


def test_rollback_swaps_champion_and_previous():
    versions = {"champion": "2", "previous": "1"}
    client = SimpleNamespace(
        get_model_version_by_alias=lambda _name, alias: SimpleNamespace(version=versions[alias]),
        set_registered_model_alias=lambda _name, alias, version: versions.update({alias: version}),
    )
    assert rollback(client) == {"before": "2", "after": "1"}
    assert versions == {"champion": "1", "previous": "2"}
