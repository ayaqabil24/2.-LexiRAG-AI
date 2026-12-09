"""Validation locale du profil de monitoring, avec interruption contrôlée de l'API."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
from time import monotonic, sleep, time

import httpx

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "work/stage10"
SERVICES = ("api", "web", "mlflow", "ollama", "prometheus", "blackbox", "grafana")
COMPOSE = ("compose", "--profile", "monitoring")


def docker(*args, source=None):
    return subprocess.run(["docker", *args], cwd=ROOT, input=source, capture_output=True,
                          check=True, text=True, encoding="utf-8", timeout=300).stdout.strip()


def query(client, expression, instant=None):
    params = {"query": expression}
    if instant is not None:
        params["time"] = instant
    payload = client.get("/api/v1/query", params=params).raise_for_status().json()
    if payload["status"] != "success":
        raise RuntimeError("Erreur de requête Prometheus")
    return payload["data"]["result"]


def wait_for(probe, seconds=90):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        try:
            if value := probe():
                return value
        except httpx.HTTPError:
            pass
        sleep(2)
    raise RuntimeError("Condition de validation non atteinte dans le délai.")


def states(prom):
    return {row["labels"]["alertname"]: row["state"]
            for row in prom.get("/api/v1/alerts").raise_for_status().json()["data"]["alerts"]}


def target_snapshot(prom):
    return {row["labels"].get("service", row["labels"]["job"]): row["health"]
            for row in prom.get("/api/v1/targets").raise_for_status().json()["data"]["activeTargets"]}


def write(name, data):
    path = OUTPUT / name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def live_stats():
    return [json.loads(row) for row in docker("stats", "--no-stream", "--format", "{{json .}}",
                                              *[f"lexirag-{service}-1" for service in SERVICES]).splitlines()]


def profile_generation(client, stamp):
    sleep(5)
    started = monotonic()
    response = client.get("/chat/status", timeout=45)
    duration = monotonic() - started
    response.raise_for_status()
    measurements = {"readiness_during_inference_seconds": duration, "readiness_http": response.status_code,
                    "container_stats": live_stats(), "elapsed_from_request_start": started - stamp}
    write("inference-profile.json", measurements)


def ollama_token_counts(since):
    logs = subprocess.run(["docker", "logs", "--since", since, "lexirag-ollama-1"],
                          cwd=ROOT, check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=30)
    durations = []
    for line in (logs.stdout + "\n" + logs.stderr).splitlines():
        match = re.search(r"\beval time\s*=\s*([\d.]+) ms\s*/\s*(\d+) tokens", line)
        if match and "prompt eval" not in line:
            durations.append({"eval_ms": float(match[1]), "generated_tokens": int(match[2])})
    return durations



def predictions():
    cases = [
        ("fr", "Selon le Code de commerce marocain, que régit cette loi ?", "15-95:1"),
        ("ar", "ما تعريف المعطيات ذات الطابع الشخصي وفق المادة الأولى من القانون 09-08؟", "09-08:1"),
        ("fr", "Quelle est la distance entre Jupiter et Neptune ?", None),
    ]
    rows = []
    measured_since = datetime.now(timezone.utc).isoformat()
    with httpx.Client(base_url=f"http://127.0.0.1:{os.getenv('LEXIRAG_WEB_PORT', '8080')}",
                      timeout=225, trust_env=False) as client:
        for index, (language, question, expected) in enumerate(cases * 2):
            started = monotonic()
            payload = {"question": question, "language": language}
            if index == 3:
                with ThreadPoolExecutor(max_workers=1) as executor:
                    auxiliary = executor.submit(profile_generation, client, started)
                    response = client.post("/chat/predict", json=payload)
                    elapsed = monotonic() - started
                    auxiliary.result()
            else:
                response = client.post("/chat/predict", json=payload)
                elapsed = monotonic() - started
            response.raise_for_status()
            data = response.json()
            citations = [f"{ref['law']}:{ref['article']}" for ref in data["citations"]]
            if expected:
                assert data["status"] == "answered" and expected in citations
            else:
                assert data["status"] == "refused" and not citations
            assert data["language"] == language and data["disclaimer"]
            row = {key: data[key] for key in ("language", "status", "reason", "model_version", "api_seconds",
                                             "retrieval_seconds", "generation_seconds", "best_similarity")}
            row.update(http_seconds=elapsed, citations=citations)
            rows.append(row)
            print(row, flush=True)
            write("after.json", rows)
    write("ollama-token-counts.json", ollama_token_counts(measured_since))
    return rows


def run():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    prometheus_port = os.getenv("LEXIRAG_PROMETHEUS_PORT", "9090")
    grafana_port = os.getenv("LEXIRAG_GRAFANA_PORT", "3000")
    password = (ROOT / "work/monitoring/grafana-password").read_text(encoding="ascii")
    with httpx.Client(base_url=f"http://127.0.0.1:{prometheus_port}", trust_env=False, timeout=15) as prom, \
            httpx.Client(base_url=f"http://127.0.0.1:{grafana_port}", auth=("admin", password),
                         trust_env=False, timeout=15) as graf:
        expected = {"lexirag-api", "api", "web", "mlflow", "ollama"}
        targets = wait_for(lambda: (snapshot if set(snapshot := target_snapshot(prom)) == expected
                                    and set(snapshot.values()) == {"up"} else None))
        service_query = 'probe_success{job="lexirag-probes"}'
        probes = wait_for(lambda: (rows if len(rows := query(prom, service_query)) == 4
                                   and all(item["value"][1] == "1" for item in rows) else None))
        dashboard = graf.get("/api/dashboards/uid/lexirag-monitoring").raise_for_status().json()["dashboard"]
        assert dashboard["title"] == "LexiRAG AI Monitoring"
        print("Cibles Prometheus et dashboard disponibles.", flush=True)
        predictions()
        queries = {
            "by_language": "sum by (language) (lexirag_predictions_total)",
            "refusals": 'sum(lexirag_predictions_total{outcome="refused"})',
            "similarity": "sum by (language) (lexirag_similarity_shifted_count)",
            "latency_count": "sum(lexirag_prediction_seconds_count)",
            "http": 'sum by (code) (lexirag_http_requests_total{route="/predict"})',
            "champion": "lexirag_champion_info",
            "corpus": "lexirag_corpus_info",
            "rss": "process_resident_memory_bytes",
            "cpu": "process_cpu_seconds_total",
        }
        wait_for(lambda: sum(float(r["value"][1]) for r in query(prom, queries["by_language"])) >= 6)
        collected = {name: query(prom, expression) for name, expression in queries.items()}
        assert collected["champion"][0]["metric"]["version"] == "2"
        assert collected["rss"] and collected["cpu"]
        write("collected.json", collected)

        alert = "LexiRAGAPIDown"
        alert_started = monotonic()
        docker(*COMPOSE, "stop", "api")
        try:
            wait_for(lambda: states(prom).get(alert) == "firing")
            firing_after = monotonic() - alert_started
            write("alert-firing.json", {"alert": alert, "state": "firing", "after_seconds": firing_after})
            print(f"Alerte active après {firing_after:.2f} s.", flush=True)
        finally:
            docker(*COMPOSE, "start", "api")
        restored_started = monotonic()
        wait_for(lambda: alert not in states(prom)
                 and any(row["value"][1] == "1" for row in query(prom, 'up{job="lexirag-api"}')))
        alarm = {"name": alert, "firing_after_seconds": firing_after,
                 "resolved_after_start_seconds": monotonic() - restored_started, "final": "inactive"}
        write("alert.json", alarm)
        print("Alerte revenue à l’état normal.", flush=True)

        historic_query = 'lexirag_predictions_total{language="ar",outcome="answered"}'
        evaluation_time = time() - 1
        history_expression = f"max_over_time({historic_query}[15m])"
        historical = query(prom, history_expression, evaluation_time)
        assert historical and float(historical[0]["value"][1]) >= 2
        docker(*COMPOSE, "restart", "prometheus", "grafana")
        wait_for(lambda: prom.get("/-/ready").status_code == 200)
        dashboard_after = wait_for(lambda: graf.get("/api/dashboards/uid/lexirag-monitoring").raise_for_status().json()["dashboard"])
        assert dashboard_after["id"] == dashboard["id"]
        assert query(prom, history_expression, evaluation_time) == historical
        print("Historique Prometheus et dashboard retrouvés après redémarrage.", flush=True)

        ids = {name: docker(*COMPOSE, "ps", "-q", name) for name in SERVICES}
        assert all(ids.values())
        stats = [json.loads(line) for line in docker("stats", "--no-stream", "--format", "{{json .}}",
                                                   *ids.values()).splitlines()]
        capture = docker(*COMPOSE, "ps", "-a")
        (OUTPUT / "compose-ps.txt").write_text("\n".join(line.rstrip() for line in capture.splitlines()) + "\n", encoding="utf-8")
        write("monitoring.json", {"executed_at": datetime.now(timezone.utc).isoformat(), "targets": targets,
                                 "probes": probes, "alert": alarm, "dashboard_panels": len(dashboard["panels"]),
                                 "dashboard_uid": dashboard["uid"], "persisted": True, "stats": stats})


if __name__ == "__main__":
    run()
