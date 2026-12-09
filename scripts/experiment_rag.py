"""Recherche en grille et validation RAG locale avec suivi MLflow."""

import argparse
from dataclasses import asdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

import mlflow
from mlflow import MlflowClient
from ollama import Client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lexirag.rag.chatbot import CHAT_MODEL, create_chatbot, outside_jurisdiction

INDEX = ROOT / "artifacts/chroma/lexirag"
DATA = ROOT / "evaluation/rag_benchmark_30.json"
STORE = ROOT / "work/mlflow"
BASE = (0.48, 4)
URL = "http://127.0.0.1:11434"


def configure():
    STORE.mkdir(parents=True, exist_ok=True)
    uri = f"sqlite:///{(STORE / 'tracking.db').as_posix()}"
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    experiment = MlflowClient().get_experiment_by_name("LexiRAG-stage5")
    if experiment is None:
        mlflow.create_experiment("LexiRAG-stage5", (STORE / "artifacts").as_uri())
    mlflow.set_experiment("LexiRAG-stage5")


def matches(case, law, article):
    return (law, article) == (case["law"], case["article"])


def score_retrieval(cases, pools, threshold, top_k):
    rows = []
    for case in cases:
        hits = [h for h in pools[case["id"]] if h.similarity >= threshold][:top_k]
        rank = next((i for i, h in enumerate(hits, 1)
                     if matches(case, h.passage.law, h.passage.article)), None)
        rows.append({"id": case["id"], "rank": rank, "accepted": len(hits),
                     "scores": [h.similarity for h in hits],
                     "relevant": sum(matches(case, h.passage.law, h.passage.article) for h in hits)})
    positives = [row for case, row in zip(cases, rows) if case["law"]]
    negatives = [row for case, row in zip(cases, rows) if not case["law"]]
    return {
        "recall_at_k": sum(bool(row["rank"]) for row in positives) / len(positives),
        "mrr_at_k": sum(1 / row["rank"] for row in positives if row["rank"]) / len(positives),
        "refusal_rate": sum(not row["accepted"] for row in negatives) / len(negatives),
        "mean_context_passages": sum(row["accepted"] for row in rows) / len(rows),
    }, rows


def get_pools(cases, url):
    retriever = create_chatbot(INDEX, url, -1.0, 8).retriever
    pools = {}
    for case in cases:
        pools[case["id"]] = (() if outside_jurisdiction(case["question"])
                             else retriever.search(case["question"]).hits)
    return pools, retriever.manifest


def evaluate(cases, config, url, role, lineage):
    chatbot = create_chatbot(INDEX, url, *config)
    rows = []
    with mlflow.start_run(run_name=role) as run:
        mlflow.log_params({**lineage, "threshold": config[0], "top_k": config[1], "cases": len(cases)})
        mlflow.set_tags({"phase": "end_to_end", "role": role})
        for case in cases:
            answer = chatbot.ask(case["question"], case["language"])
            cited = any(matches(case, c.law, c.article) for c in answer.citations)
            obtained = " ".join([answer.answer, *(note.text for note in answer.notes)]).casefold()
            passed = (answer.status == "refused" if not case["law"] else
                      answer.status == "answered" and cited and
                      all(term.casefold() in obtained for term in case["terms"]))
            row = {**case, **asdict(answer), "passed": passed, "expected_citation_found": cited}
            rows.append(row)
            mlflow.log_dict(row, f"cases/{case['id']}.json")
            print(role, case["id"], answer.status, passed, round(answer.total_seconds, 2), flush=True)
        metrics = {"accuracy": sum(row["passed"] for row in rows) / len(rows),
                   "median_seconds": median(row["total_seconds"] for row in rows)}
        for split in {row["split"] for row in rows}:
            subset = [row for row in rows if row["split"] == split]
            metrics[f"{split}_accuracy"] = sum(row["passed"] for row in subset) / len(subset)
            metrics[f"{split}_median_seconds"] = median(row["total_seconds"] for row in subset)
        mlflow.log_metrics(metrics)
        mlflow.log_dict(rows, "answers.json")
    return {"run_id": run.info.run_id, "config": list(config), "metrics": metrics, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=URL)
    args = parser.parse_args()
    configure()
    cases = json.loads(DATA.read_text(encoding="utf-8"))
    assert len(cases) == len({case["id"] for case in cases}) == 30
    dev = [case for case in cases if case["split"] == "dev"]
    heldout = [case for case in cases if case["split"] == "test"]
    generation_digest = next(m.digest for m in Client(host=args.base_url).list().models
                             if m.model == CHAT_MODEL)
    start = perf_counter()
    pools, manifest = get_pools(dev, args.base_url)
    pool_seconds = perf_counter() - start
    lineage = {"dataset_sha256": sha256(DATA.read_bytes()).hexdigest(),
               "corpus_sha256": manifest["corpus_sha256"],
               "embedding_digest": manifest["embedding_digest"], "generator": CHAT_MODEL,
               "generator_digest": generation_digest}
    trials = []
    with mlflow.start_run(run_name="grid-search-dev") as parent:
        mlflow.set_tag("phase", "search")
        mlflow.log_params(lineage)
        mlflow.log_metric("candidate_pool_seconds", pool_seconds)
        mlflow.log_artifact(str(DATA))
        for threshold, top_k in product((0.40, 0.48, 0.55, 0.62), (1, 2, 4, 8)):
            metrics, rows = score_retrieval(dev, pools, threshold, top_k)
            with mlflow.start_run(run_name=f"cosine-{threshold}-k{top_k}", nested=True) as trial:
                mlflow.log_params({**lineage, "threshold": threshold, "top_k": top_k, "cases": len(dev)})
                mlflow.set_tags({"phase": "retrieval_grid", "split": "dev"})
                mlflow.log_metrics(metrics)
                mlflow.log_dict(rows, "retrieval.json")
            trials.append({"config": [threshold, top_k], **metrics, "run_id": trial.info.run_id})
        eligible = [trial for trial in trials if trial["refusal_rate"] == 1]
        if not eligible:
            eligible = trials
        selected = max(eligible, key=lambda r: (r["recall_at_k"], r["mrr_at_k"], r["refusal_rate"],
                                                -r["mean_context_passages"], r["config"][0]))
        alternatives = [trial for trial in eligible if tuple(trial["config"]) != BASE]
        if tuple(selected["config"]) == BASE and alternatives:
            selected = max(alternatives, key=lambda r: (r["recall_at_k"], r["mrr_at_k"],
                                                        -r["mean_context_passages"]))
        mlflow.log_dict({"trials": trials, "selected": selected}, "grid.json")
        print("Selected", selected, flush=True)
    report = {"search_run": parent.info.run_id, "lineage": lineage, "trials": trials,
              "selected": selected, "pool_seconds": pool_seconds}
    output = STORE / "stage5_results.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["baseline"] = evaluate(cases, BASE, args.base_url, "baseline-all30", lineage)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["challenger"] = evaluate(heldout, tuple(selected["config"]), args.base_url,
                                    "challenger-holdout", lineage)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
