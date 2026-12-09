import json

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from lexirag.api.main import create_app
from lexirag.api.runtime import Settings, Unavailable
from lexirag.api.schemas import Health, Prediction, Question


KEY = "test-" + "a" * 32
HEADERS = {"X-API-Key": KEY}


class FakeRuntime:
    def __init__(self, settings):
        self.failure = False

    def close(self):
        pass

    def health(self):
        return Health(status="ok", services={"api": "up"})

    def predict(self, question):
        if self.failure:
            raise Unavailable("ollama")
        return Prediction(status="refused", reason="below_threshold", language="fr",
                          answer="Sources insuffisantes.", citations=[], notes=[], retrieved=[],
                          best_similarity=0.22, retrieval_seconds=0.01, generation_seconds=0,
                          total_seconds=0.01, api_seconds=0.02, model_version="2")


@pytest.fixture
def client(tmp_path):
    settings = Settings(SecretStr(KEY), "sqlite://", "http://127.0.0.1:1234", tmp_path)
    with TestClient(create_app(settings, FakeRuntime)) as test:
        yield test


def test_key_required_and_invalid_input_is_redacted(client, capsys):
    question = {"question": "PrivateMarker", "language": "unknown"}
    missing = client.post("/predict", json={"question": "example"})
    wrong = client.get("/metrics", headers={"X-API-Key": "wrong"})
    invalid = client.post("/predict", json=question, headers=HEADERS)
    assert missing.status_code == wrong.status_code == 401
    assert invalid.status_code == 422
    assert "PrivateMarker" not in invalid.text
    assert "PrivateMarker" not in capsys.readouterr().err
    assert len(invalid.headers["X-Request-ID"]) == 32


def test_outage_and_metrics(client):
    result = client.post("/predict", json={"question": "Exemple"}, headers=HEADERS)
    assert result.json()["status"] == "refused"
    client.app.state.runtime.failure = True
    failed = client.post("/predict", json={"question": "Exemple"}, headers=HEADERS)
    assert failed.status_code == 503
    assert failed.json()["code"] == "ollama_unavailable"
    metrics = client.get("/metrics", headers=HEADERS).json()
    assert metrics["predictions_refused"] == 1
    assert metrics["requests_by_status"]["503"] == 1


def test_invalid_shape_and_missing_key_configuration(monkeypatch):
    monkeypatch.delenv("LEXIRAG_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="LEXIRAG_API_KEY"):
        Settings.from_env()
    for payload in ({"question": " "}, {"question": "x" * 1001},
                    {"question": "x", "extra": "x"}, {"question": 4}):
        with pytest.raises(ValidationError):
            Question.model_validate(payload)


def test_output_requires_evidence(client):
    response = client.post("/predict", json={"question": "Exemple"}, headers=HEADERS)
    payload = json.loads(response.text)
    payload.update(status="answered", reason=None)
    with pytest.raises(ValidationError, match="citation"):
        Prediction.model_validate(payload)


def test_model_runtime_refreshes_champion_without_serving_stale_model(monkeypatch):
    from threading import Lock
    from types import SimpleNamespace

    from lexirag.api import runtime

    engine = runtime.ModelRuntime.__new__(runtime.ModelRuntime)
    engine._model = engine._info = None
    engine._lock = Lock()
    version = "1"
    loaded = []
    generator_digest = "a" * 64
    embedding_digest = "b" * 64
    config = {"generator": runtime.GENERATOR, "generator_digest": generator_digest,
              "embedding_digest": embedding_digest, "corpus_sha256": "c" * 64,
              "threshold": 0.48, "top_k": 1}
    monkeypatch.setattr(engine, "_resolve", lambda: version)
    monkeypatch.setattr(engine, "_check_index", lambda: None)
    monkeypatch.setattr(engine, "_ollama_models", lambda: {
        runtime.GENERATOR: generator_digest, runtime.EMBEDDING_MODEL: embedding_digest,
    })

    def load(uri, suppress_warnings):
        loaded.append(uri)
        return SimpleNamespace(metadata=SimpleNamespace(flavors={"python_function": {"config": config}}))

    monkeypatch.setattr(runtime, "load_model", load)
    assert engine.info().version == engine.info().version == "1"
    version = "2"
    assert engine.info().version == "2"
    assert loaded == ["models:/LexiRAG-AI/1", "models:/LexiRAG-AI/2"]

    def unavailable():
        raise Unavailable("mlflow")

    monkeypatch.setattr(engine, "_resolve", unavailable)
    with pytest.raises(Unavailable, match="mlflow"):
        engine.info()


def test_prometheus_exposition_is_authenticated_and_does_not_expose_text(client):
    private_question = "MonitoringPrivateMarker"
    assert client.get("/metrics?format=prometheus").status_code == 401
    response = client.post("/predict", json={"question": private_question}, headers=HEADERS)
    assert response.status_code == 200
    exposition = client.get("/metrics?format=prometheus", headers=HEADERS)
    assert exposition.headers["Content-Type"].startswith("text/plain")
    assert 'lexirag_predictions_total{language="fr",outcome="refused"} 1.0' in exposition.text
    assert 'lexirag_similarity_shifted_count{language="fr"} 1.0' in exposition.text
    assert 'lexirag_prediction_seconds_count{language="fr",outcome="refused"} 1.0' in exposition.text
    assert all(value not in exposition.text for value in (private_question, KEY, response.json()["answer"]))
