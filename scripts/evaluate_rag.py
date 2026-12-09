"""Exécute les huit questions de validation sur l'index local et consigne les temps."""

import argparse
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lexirag.rag.chatbot import CHAT_MODEL, create_chatbot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index-dir", type=Path, default=ROOT / "artifacts/chroma/lexirag")
    parser.add_argument("--cases", type=Path, default=ROOT / "evaluation/rag_smoke_questions.json")
    parser.add_argument("--output", type=Path, default=ROOT / "evaluation/rag_smoke_results.json")
    parser.add_argument("--csv-output", type=Path)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--threshold", type=float, default=0.48)
    parser.add_argument("--top-k", type=int, default=4)
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    chatbot = create_chatbot(args.index_dir, args.base_url, args.threshold, args.top_k)
    results = []
    for case in cases:
        result = chatbot.ask(case["question"])
        links_match = any(
            citation.law == case.get("expected_law")
            and citation.article == case.get("expected_article")
            for citation in result.citations
        )
        verified_text = " ".join([result.answer, *(note.text for note in result.notes)])
        terms_match = all(term.casefold() in verified_text.casefold()
                          for term in case.get("expected_answer_terms", []))
        passed = result.status == case["expected_status"] and (
            result.status == "refused" or (links_match and terms_match)
        )
        results.append({**case, **asdict(result), "passed": passed})
        score = f"{result.best_similarity:.3f}" if result.best_similarity is not None else "-"
        print(f"{case['id']}: {result.status}, {result.total_seconds:.2f} s, "
              f"score {score}, contrôle {'OK' if passed else 'ÉCHEC'}", flush=True)
    report = {
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "generation_model": CHAT_MODEL,
        "index": chatbot.retriever.manifest,
        "threshold": args.threshold, "top_k": args.top_k,
        "results": results,
    }
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    csv_output = args.csv_output or args.output.with_suffix(".csv")
    column_names = (
        "id", "question", "language", "answer", "status", "reason", "citations",
        "notes", "best_similarity", "retrieved", "retrieval_seconds",
        "generation_seconds", "total_seconds", "expected_status", "passed",
    )
    with csv_output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=column_names)
        writer.writeheader()
        for row in results:
            exported = {key: row[key] for key in column_names}
            for key in ("citations", "notes", "retrieved"):
                exported[key] = json.dumps(exported[key], ensure_ascii=False)
            writer.writerow(exported)
    return int(not all(row["passed"] for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
