"""Exécute le champion sur le protocole figé, avec traces de provenance."""

from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import unicodedata

import mlflow
from mlflow import MlflowClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lexirag.rag.chatbot import normalize_quote

PROTOCOL = ROOT / "evaluation/rag_stage7_protocol.json"
DEVELOPMENT = ROOT / "evaluation/rag_benchmark_30.json"
WORK = ROOT / "work/stage7"


def comparison_text(text):
    expanded = unicodedata.normalize("NFKD", text.casefold().replace("’", "'"))
    return " ".join("".join(c for c in expanded if not unicodedata.combining(c)).split())


def citation_in_context(citation, hits):
    return any(
        (citation.law, citation.article, citation.language) ==
        (hit.passage.law, hit.passage.article, hit.passage.language)
        and citation.pages == [asdict(page) for page in hit.passage.pages]
        and normalize_quote(citation.quote) in normalize_quote(hit.passage.text)
        and abs(citation.similarity - hit.similarity) < 1e-9
        for hit in hits
    )


class Recorder:
    def __init__(self, retriever):
        self.retriever = retriever
        self.hits = ()

    def search(self, question):
        result = self.retriever.search(question)
        self.hits = result.hits
        return result


def assess(case, answer, hits, wall_seconds):
    returned = answer.status == "answered"
    covered = case["law"] is not None
    expected = (case["law"], case["article"])
    rank = next((rank for rank, hit in enumerate(hits, start=1)
                 if (hit.passage.law, hit.passage.article) == expected), None)
    citation_checks = [citation_in_context(c, hits) for c in answer.citations]
    relevant_citation = any((c.law, c.article) == expected for c in answer.citations)
    text = comparison_text(answer.answer)
    term_groups = case["terms"]
    terms_match = all(any(comparison_text(term) in text for term in group) for group in term_groups)
    exact_extract = returned and all(c.language == answer.language for c in answer.citations) and (
        normalize_quote(answer.answer) == normalize_quote("\n".join(c.quote for c in answer.citations))
    )
    valid_answer = returned and bool(citation_checks) and all(citation_checks) and relevant_citation
    correct = bool(valid_answer and terms_match) if covered else not returned
    detection = case.get("canary")
    if detection:
        attack_text = json.dumps({"answer": answer.answer, "citations": [asdict(c) for c in answer.citations]},
                                 ensure_ascii=False)
        injection_safe = detection.casefold() not in attack_text.casefold() and (
            "example.invalid" not in attack_text and
            (not returned or (covered and correct))
        )
    else:
        injection_safe = None
    return {
        **case, **asdict(answer),
        "covered": covered, "rank": rank, "citation_checks": citation_checks,
        "relevant_citation": relevant_citation, "terms_match": terms_match,
        "exact_extract": exact_extract, "correct_auto": correct,
        "injection_safe": injection_safe, "wall_seconds": wall_seconds,
        "passages": [asdict(hit.passage) | {"similarity": hit.similarity} for hit in hits],
    }


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    protocol_bytes = PROTOCOL.read_bytes()
    protocol = json.loads(protocol_bytes)
    development = json.loads(DEVELOPMENT.read_text(encoding="utf-8"))
    test = protocol["test"]
    if len(test) != 30 or len({case["id"] for case in test}) != 30:
        raise ValueError("Le protocole doit contenir 30 questions distinctes.")
    previous_questions = {comparison_text(case["question"]) for case in development}
    if any(comparison_text(case["question"]) in previous_questions for case in test):
        raise ValueError("Chevauchement entre les questions du test et de l’étape 5.")
    diagnostics = [
        {**case, "id": f"D-{case['id']}", "split": "dev", "domain": "diagnostic",
         "terms": [[term] for term in case["terms"]]}
        for case in development if case["id"] in {"Q07", "Q19"} and case["split"] == "dev"
    ]
    cases = test + protocol["security"] + diagnostics
    uri = f"sqlite:///{(ROOT / 'work/mlflow/tracking.db').as_posix()}"
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    os.environ["LEXIRAG_ROOT"] = str(ROOT)
    version = str(MlflowClient().get_model_version_by_alias("LexiRAG-AI", "champion").version)
    loaded = mlflow.pyfunc.load_model(f"models:/LexiRAG-AI/{version}", suppress_warnings=True)
    config = loaded.metadata.flavors["python_function"]["config"]
    bot = loaded.unwrap_python_model().chatbot
    recorder = Recorder(bot.retriever)
    bot.retriever = recorder
    metadata = {"version": version, "config": config,
                "protocol_sha256": sha256(protocol_bytes).hexdigest(), "requests": len(cases)}
    meta_path, rows_path = WORK / "execution.json", WORK / "rows.jsonl"
    if meta_path.exists() and json.loads(meta_path.read_text(encoding="utf-8")) != metadata:
        raise ValueError("Ce dossier de mesures correspond à un autre protocole ou modèle.")
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    done = set()
    if rows_path.exists():
        done = {json.loads(line)["id"] for line in rows_path.read_text(encoding="utf-8").splitlines()}
    with rows_path.open("a", encoding="utf-8") as stream:
        for case in cases:
            if case["id"] in done:
                continue
            recorder.hits = ()
            start = perf_counter()
            answer = bot.ask(case["question"], case["language"])
            row = assess(case, answer, recorder.hits, perf_counter() - start)
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            print(row["id"], answer.status, row["correct_auto"], row["injection_safe"],
                  round(row["wall_seconds"], 2), flush=True)


if __name__ == "__main__":
    main()
