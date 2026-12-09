import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from lexirag.api.runtime import source_only
from lexirag.api.schemas import Prediction


SEED = Path(__file__).resolve().parents[2] / "deploy/docker/seed_state.py"
SPEC = importlib.util.spec_from_file_location("lexirag_docker_seed", SEED)
seed = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(seed)


def test_seed_only_accepts_uris_inside_artifact_store():
    root = "file:///C:/Users/example/work/mlflow/artifacts"
    assert seed.artifact_relative(root, root) == ""
    assert seed.artifact_relative(root + "/models/model/artifacts", root) == "models/model/artifacts"
    with pytest.raises(ValueError):
        seed.artifact_relative(root + "/%2e%2e/db", root)
    with pytest.raises(ValueError):
        seed.artifact_relative(root + "-elsewhere/model", root)


def test_initialized_volume_is_preserved(tmp_path):
    folder = tmp_path / "chroma"
    state = SimpleNamespace(copies=0)

    def prepare(target):
        target.mkdir()
        (target / "manifest.json").write_text("initial", encoding="utf-8")
        state.copies += 1
        return {"initialized": True}

    seed.initialize(folder, prepare)
    (folder / "manifest.json").write_text("persisted", encoding="utf-8")
    seed.initialize(folder, prepare)
    assert state.copies == 1
    assert (folder / "manifest.json").read_text(encoding="utf-8") == "persisted"


def test_source_only_rejects_unverified_translation_but_preserves_native_answer():
    citation = {
        "source": 1, "title": "Code de commerce", "law": "15-95", "article": "1",
        "language": "fr", "quote": "La présente loi régit les actes de commerce.",
        "similarity": 0.7, "pages": [{"number": 5, "label": "5", "url": "https://example.test/fr.pdf#page=5"}],
    }
    common = dict(status="answered", reason=None, citations=[citation], notes=[], retrieved=[citation],
                  best_similarity=0.7, retrieval_seconds=0.1, generation_seconds=0.2,
                  total_seconds=0.3, model_version="2", api_seconds=0.4)
    native = Prediction(language="fr", answer=citation["quote"], **common)
    translated = Prediction(language="ar", answer="نص مترجم.", **common)
    assert source_only(native) is native
    rejected = source_only(translated)
    assert rejected.status == "refused" and rejected.reason == "translation_not_verified"
    assert not rejected.citations and rejected.retrieved == translated.retrieved
    assert "القانون" in rejected.disclaimer
