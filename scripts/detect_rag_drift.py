"""Compare les signaux RAG agrégés à la référence annotée de l'étape 7."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]


def summarize(rows):
    if not rows:
        raise ValueError("La fenêtre ne contient aucune prédiction.")
    scores = {}
    for language in ("fr", "ar"):
        values = [row["best_similarity"] for row in rows
                  if row["language"] == language and row.get("best_similarity") is not None]
        scores[language] = {"count": len(values), "mean": mean(values) if values else None}
    latency = sorted(row.get("api_seconds", row.get("wall_seconds")) for row in rows)
    covered = [row for row in rows if row.get("covered") and "rank" in row]
    counts = Counter(row["language"] for row in rows)
    return {
        "count": len(rows),
        "ar_share": counts["ar"] / len(rows),
        "refusal_rate": sum(row["status"] == "refused" for row in rows) / len(rows),
        "p95_seconds": latency[ceil(0.95 * len(latency)) - 1],
        "similarity": scores,
        "recall_at_1_annotated": mean(row["rank"] == 1 for row in covered) if covered else None,
        "annotated_count": len(covered),
    }


def compare(reference, current, policy):
    result = {}
    for metric, changed in {
        "latency": current["p95_seconds"] > policy["p95_seconds"],
        "refusal": current["refusal_rate"] > policy["refusal_rate"],
        "language_mix": abs(current["ar_share"] - reference["ar_share"]) > policy["ar_share_delta"],
    }.items():
        result[metric] = changed if current["count"] >= policy["min_count"] else None
    for lang in ("fr", "ar"):
        scores = current["similarity"][lang]
        threshold = policy["similarity_floor"][lang]
        result[f"similarity_{lang}"] = scores["mean"] < threshold if scores["count"] >= policy["min_count"] else None
    annotated = current["recall_at_1_annotated"]
    anchor = reference["recall_at_1_annotated"]
    result["relevance_annotated"] = (anchor - annotated >= policy["recall_drop"]
                                     if anchor is not None and annotated is not None
                                     and current["annotated_count"] >= policy["min_count"] else None)
    return result


def audit_corpus(reviewed, as_of, max_days):
    manifest = ROOT / "artifacts/chroma/lexirag/manifest.json"
    return {
        "manifest_sha256": sha256(manifest.read_bytes()).hexdigest() if manifest.is_file() else None,
        "reviewed_on": reviewed.isoformat() if reviewed else None,
        "last_review_age_days": (as_of - reviewed).days if reviewed else None,
        "review_due": reviewed is None or (as_of - reviewed).days > max_days,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", type=Path)
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--reference", type=Path, default=ROOT / "evaluation/stage7/predictions.json")
    parser.add_argument("--policy", type=Path, default=ROOT / "deploy/monitoring/drift-policy.json")
    parser.add_argument("--reviewed-on", type=date.fromisoformat)
    args = parser.parse_args()
    if bool(args.current) == args.synthetic:
        parser.error("Indiquer exactement --current ou --synthetic.")
    if args.reviewed_on and args.reviewed_on > date.today():
        parser.error("La date de revue doit être passée ou actuelle.")
    policy = json.loads(args.policy.read_text(encoding="utf-8-sig"))
    reference = summarize([row for row in json.loads(args.reference.read_text(encoding="utf-8-sig"))
                           if row.get("split") == "test"])
    if args.synthetic:
        rows = [{"language": "ar", "best_similarity": 0.31, "status": "refused", "api_seconds": 120}
                for _ in range(25)]
    else:
        rows = json.loads(args.current.read_text(encoding="utf-8-sig"))
    current = summarize(rows)
    print(json.dumps({
        "origin": "synthetic" if args.synthetic else "observed",
        "reference": reference, "current": current, "signals": compare(reference, current, policy),
        "corpus": audit_corpus(args.reviewed_on, date.today(), policy["corpus_review_days"]),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
