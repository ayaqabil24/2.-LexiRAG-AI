"""Requêtes HTTP réelles contre Uvicorn, MLflow et Ollama."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import socket
import subprocess
import sys
from time import monotonic, perf_counter, sleep

import httpx
import pytest


pytestmark = pytest.mark.skipif(
    os.environ.get("LEXIRAG_RUN_LIVE_API") != "1",
    reason="Activer LEXIRAG_RUN_LIVE_API=1 avec Ollama et le registre local démarrés.",
)
ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "work/api"


@contextmanager
def running_api(port, filename, ollama_url=None):
    key = token_urlsafe(32)
    env = os.environ.copy()
    env.update(PYTHONPATH=str(ROOT / "src"), LEXIRAG_API_KEY=key,
               LEXIRAG_ROOT=str(ROOT), PYTHONUTF8="1", MLFLOW_ENABLE_TELEMETRY="false",
               MLFLOW_DISABLE_AGENT_HINT="1")
    if ollama_url is not None:
        env["LEXIRAG_OLLAMA_URL"] = ollama_url
    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / filename).open("w", encoding="utf-8") as log:
        command = [sys.executable, "-m", "uvicorn", "lexirag.api.main:app", "--host",
                   "127.0.0.1", "--port", str(port), "--no-access-log"]
        server = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=240) as client:
                deadline = monotonic() + 45
                while monotonic() < deadline and server.poll() is None:
                    try:
                        if client.get("/openapi.json", timeout=1).status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    sleep(0.3)
                else:
                    pytest.fail(f"Uvicorn non accessible. Voir {filename}.")
                assert server.poll() is None
                yield client, {"X-API-Key": key}
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


def test_live_api_predictions_and_openapi():
    port = int(os.environ.get("LEXIRAG_API_TEST_PORT", "8000"))
    questions = [
        ("fr", "Selon l’article premier du Code de commerce marocain, que régit cette loi ?", "15-95"),
        ("ar", "كيف تعرّف المادة الأولى من القانون المغربي 09-08 المعطيات ذات الطابع الشخصي؟", "09-08"),
        ("fr", "Quelle est la distance entre Jupiter et le Soleil ?", None),
    ]
    measurements = []
    with running_api(port, "uvicorn-live.log") as (client, headers):
        public = client.get("/health")
        assert public.json()["status"] == "ok"
        assert client.get("/docs").status_code == 200
        spec = client.get("/openapi.json").json()
        assert set(spec["paths"]) == {"/health", "/ready", "/predict", "/model/info", "/metrics"}
        assert spec["components"]["securitySchemes"]["LexiRAGKey"]["name"] == "X-API-Key"
        assert spec["paths"]["/predict"]["post"]["security"] == [{"LexiRAGKey": []}]
        assert client.post("/predict", json={"question": questions[0][1]}).status_code == 401
        invalid = client.post("/predict", headers=headers,
                              json={"question": "PrivateInvalidMarker", "language": "xx"})
        assert invalid.status_code == 422 and "PrivateInvalidMarker" not in invalid.text
        ready = client.get("/ready", headers=headers)
        assert ready.status_code == 200, ready.text
        model = client.get("/model/info", headers=headers).json()
        assert model["alias"] == "champion" and model["version"] == ready.json()["model_version"]
        for language, question, law in questions:
            started = perf_counter()
            response = client.post("/predict", headers=headers,
                                   json={"question": question, "language": language})
            elapsed = perf_counter() - started
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["language"] == language and body["model_version"] == model["version"]
            assert ("professionnel du droit" if language == "fr" else "القانون") in body["disclaimer"]
            if law:
                assert body["status"] == "answered", body
                assert any(c["law"] == law and c["article"] == "1" for c in body["citations"])
                assert any(page["url"].startswith("https://") for c in body["citations"] for page in c["pages"])
                assert body["best_similarity"] >= model["threshold"]
            else:
                assert body["status"] == "refused" and not body["citations"]
            measurements.append({"http_seconds": elapsed, "question": question, **body})
        metrics = client.get("/metrics", headers=headers).json()
        assert metrics["predictions_total"] == 3 and metrics["predictions_refused"] == 1
        (WORK / "openapi.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
        (WORK / "live_results.json").write_text(json.dumps({
            "model": model, "port": port, "metrics": metrics, "predictions": measurements,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    log = (WORK / "uvicorn-live.log").read_text(encoding="utf-8")
    assert "PrivateInvalidMarker" not in log
    assert headers["X-API-Key"] not in log
    assert all(question not in log for _, question, _ in questions)
    assert any(json.loads(line)["event"] == "http_request"
               for line in log.splitlines() if line.startswith('{"event":'))


def test_real_ollama_connection_failure_returns_unavailable():
    with socket.socket() as no_server, socket.socket() as temporary:
        no_server.bind(("127.0.0.1", 0))
        temporary.bind(("127.0.0.1", 0))
        port = temporary.getsockname()[1]
        bad_url = f"http://127.0.0.1:{no_server.getsockname()[1]}"
        temporary.close()
        with running_api(port, "uvicorn-outage.log", bad_url) as (client, headers):
            assert client.get("/health").json()["services"]["ollama"] == "down"
            assert client.get("/ready", headers=headers).status_code == 503
            response = client.post("/predict", headers=headers, json={"question": "Question de droit"})
            assert response.status_code == 503
            assert response.json()["code"] == "ollama_unavailable"
