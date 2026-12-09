"""Contrôle la pile Compose réelle et mesure les requêtes via HTTP."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from time import monotonic, perf_counter, sleep

import httpx


ROOT = Path(__file__).resolve().parents[2]
SERVICES = ("api", "mlflow", "ollama")
INDEX = "/app/artifacts/chroma/lexirag"
QUESTIONS = (
    ("fr", "Selon l’article premier du Code de commerce marocain, que régit cette loi ?", "15-95"),
    ("ar", "كيف تعرّف المادة الأولى من القانون المغربي 09-08 المعطيات ذات الطابع الشخصي؟", "09-08"),
    ("fr", "Quelle est la distance entre Jupiter et le Soleil ?", None),
    ("ar", "ما الإجراء البنكي أو البريدي المفروض على التاجر حسب المادة 18 من القانون 15-95؟", None),
)


def docker(*args):
    return subprocess.run(["docker", *args], cwd=ROOT, check=True, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300).stdout.strip()


def ready(client, headers):
    limit = monotonic() + 260
    while monotonic() < limit:
        try:
            response = client.get("/ready", headers=headers, timeout=45)
            if response.status_code == 200:
                return response.json()
        except httpx.HTTPError:
            pass
        sleep(2)
    raise RuntimeError("L’API conteneurisée n’est pas prête.")


def snapshot(client, headers):
    ids = {service: docker("compose", "ps", "-q", service) for service in SERVICES}
    assert all(ids.values())
    volumes = {}
    for service, identifier in ids.items():
        mounts = json.loads(docker("inspect", "--format", "{{json .Mounts}}", identifier))
        volumes[service] = {m["Name"]: {"target": m["Destination"], "writable": m["RW"]}
                            for m in mounts if m["Type"] == "volume"}
    assert len({key for service in volumes.values() for key in service}) == 3
    assert not next(iter(volumes["api"].values()))["writable"]
    info = client.get("/model/info", headers=headers).raise_for_status().json()
    code = (f"import hashlib,json,pathlib; "
            f"p=pathlib.Path('{INDEX}'); "
            "print(json.dumps({'manifest':json.loads((p/'manifest.json').read_text()),"
            "'sqlite_sha256':hashlib.sha256((p/'chroma.sqlite3').read_bytes()).hexdigest()}))")
    index = json.loads(docker("compose", "exec", "-T", "api", "python", "-c", code))
    models = docker("compose", "exec", "-T", "ollama", "ollama", "list")
    assert "qwen3:1.7b" in models and "bge-m3:latest" in models
    return {"model": info, "index": index, "volumes": volumes,
            "ollama_models": sorted([line.split()[:2] for line in models.splitlines()[1:]]), "containers": ids}


def predict(client, headers, case):
    language, question, law = case
    start = perf_counter()
    response = client.post("/predict", headers=headers, json={"question": question, "language": language})
    elapsed = perf_counter() - start
    response.raise_for_status()
    result = response.json()
    assert result["language"] == language and result["disclaimer"]
    if law:
        assert result["status"] == "answered", result
        assert any(c["law"] == law and c["article"] == "1" for c in result["citations"])
    else:
        assert result["status"] == "refused" and not result["citations"], result
        if language == "ar":
            assert result["reason"] in {"translation_not_verified", "evidence_not_verified"}
    return {"question": question, "http_seconds": elapsed, **result}


def statistics(identifiers):
    return [json.loads(line) for line in docker("stats", "--no-stream", "--format", "{{json .}}",
                                               *identifiers).splitlines()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "work/docker/validation.json")
    args = parser.parse_args()
    headers = {"X-API-Key": os.environ["LEXIRAG_API_KEY"]}
    port = int(os.environ.get("LEXIRAG_API_PORT", "8000"))
    host_manifest = json.loads((ROOT / "artifacts/chroma/lexirag/manifest.json").read_text(encoding="utf-8"))
    host_hash = sha256((ROOT / "artifacts/chroma/lexirag/chroma.sqlite3").read_bytes()).hexdigest()
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=230, trust_env=False) as client:
        ready(client, headers)
        assert client.get("/health").raise_for_status().json()["status"] == "ok"
        assert client.get("/docs").status_code == 200
        assert "/predict" in client.get("/openapi.json").raise_for_status().json()["paths"]
        assert client.get("/model/info").status_code == 401
        assert client.post("/predict", headers=headers, json={"question": " "}).status_code == 422
        before = snapshot(client, headers)
        assert before["model"]["alias"] == "champion"
        assert before["index"]["manifest"] == host_manifest and before["index"]["sqlite_sha256"] == host_hash
        predictions = []
        identifiers = list(before["containers"].values())
        active_stats = None
        with ThreadPoolExecutor(max_workers=1) as pool:
            for question in QUESTIONS:
                future = pool.submit(predict, client, headers, question)
                if question[0] == "ar" and question[2] is not None:
                    sleep(5)
                    if not future.done():
                        active_stats = {"case": "ar_answered", "containers": statistics(identifiers)}
                result = future.result()
                predictions.append(result)
                print(result["language"], result["status"], result["reason"],
                      round(result["http_seconds"], 2), flush=True)
        metrics = client.get("/metrics", headers=headers).raise_for_status().json()
        stats = statistics(identifiers)
        restart_started = perf_counter()
        docker("compose", "stop", "api")
        docker("compose", "restart", "mlflow", "ollama")
        docker("compose", "up", "-d", "--no-recreate", "--wait", "--wait-timeout", "260")
        ready(client, headers)
        restart_ready_seconds = perf_counter() - restart_started
        after = snapshot(client, headers)
        for field in ("model", "index", "volumes", "ollama_models", "containers"):
            assert before[field] == after[field], field
        restart_prediction = predict(client, headers, QUESTIONS[0])
        assert restart_prediction["model_version"] == before["model"]["version"]
        sizes = {}
        for identifier in after["containers"].values():
            image = docker("inspect", "--format", "{{.Config.Image}}", identifier)
            sizes[image] = int(docker("image", "inspect", "--format", "{{.Size}}", image))
        capture = docker("compose", "ps", "-a")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "engine": docker("version", "--format", "{{.Server.Os}} {{.Server.Version}}"),
        "compose": docker("compose", "version"), "api_port": port, "before": before,
        "after": after, "restart_ready_seconds": restart_ready_seconds, "predictions": predictions, "after_restart_prediction": restart_prediction,
        "metrics": metrics, "stats_in_request": active_stats, "stats_after_requests": stats, "image_sizes_bytes": sizes,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.output.parent / "compose-ps.txt").write_text(capture + "\n", encoding="utf-8")
    print(capture, flush=True)


if __name__ == "__main__":
    main()
