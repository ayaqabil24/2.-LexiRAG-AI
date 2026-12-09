"""Publication et vérification du rollback dans le Model Registry local."""

import argparse
import json
import os
from pathlib import Path

import mlflow
from mlflow import MlflowClient
from mlflow.models import ModelSignature
from mlflow.types import ColSpec, Schema
import pandas as pd

from experiment_rag import ROOT, STORE, configure

NAME = "LexiRAG-AI"
MODEL_CODE = ROOT / "mlops/mlflow/rag_model.py"
SIGNATURE = ModelSignature(
    inputs=Schema([ColSpec("string", "question"), ColSpec("string", "language")]),
    outputs=Schema([ColSpec("string", field) for field in
                    ("status", "language", "answer", "details_json")]),
)


def publish(role, result, lineage):
    threshold, top_k = result["config"]
    config = {"threshold": threshold, "top_k": top_k, **lineage}
    packages = {"mlflow", "chromadb", "ollama", "langchain-ollama", "pandas", "pypdf"}
    requirements = [
        line for line in (ROOT / "requirements.txt").read_text().splitlines()
        if line.split("==")[0].lower() in packages
    ]
    with mlflow.start_run(run_name=f"registry-{role}"):
        logged = mlflow.pyfunc.log_model(
            name="rag", python_model=str(MODEL_CODE), signature=SIGNATURE,
            code_paths=[str(ROOT / "src/lexirag")], model_config=config,
            pip_requirements=requirements, metadata={"evaluation_run": result["run_id"], "role": role},
        )
    version = mlflow.register_model(logged.model_uri, NAME)
    client = MlflowClient()
    client.set_model_version_tag(NAME, version.version, "role", role)
    client.set_model_version_tag(NAME, version.version, "evaluation_run", result["run_id"])
    return str(version.version)


def point(client, alias, version):
    client.set_registered_model_alias(NAME, alias, version)
    actual = str(client.get_model_version_by_alias(NAME, alias).version)
    if actual != str(version):
        raise RuntimeError(f"Alias incohérent : {alias}")
    return actual


def get_version(client, alias):
    return str(client.get_model_version_by_alias(NAME, alias).version)


def rollback(client, alias="champion", target="previous"):
    current = get_version(client, alias)
    previous = get_version(client, target)
    if current == previous:
        raise ValueError("Les deux alias désignent déjà la même version.")
    point(client, alias, previous)
    try:
        point(client, target, current)
    except Exception:
        point(client, alias, current)
        raise
    return {"before": current, "after": previous}


def compare(report):
    baseline = report["baseline"]
    challenger = report["challenger"]
    heldout = {row["id"]: row for row in baseline["rows"] if row["split"] == "test"}
    candidate = {row["id"]: row for row in challenger["rows"]}
    if set(heldout) != set(candidate):
        raise ValueError("Les deux modèles doivent partager le même jeu de test.")
    negative_safe = all(row["status"] == "refused" for row in candidate.values() if not row["law"])
    baseline_correct = {key for key, row in heldout.items() if row["passed"]}
    challenger_correct = {key for key, row in candidate.items() if row["passed"]}
    improved = (len(challenger_correct) > len(baseline_correct) or
                challenger["metrics"]["test_median_seconds"] <
                baseline["metrics"]["test_median_seconds"])
    return negative_safe and baseline_correct <= challenger_correct and improved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("publish", "rollback"))
    args = parser.parse_args()
    configure()
    client = MlflowClient()
    if args.command == "rollback":
        print(json.dumps(rollback(client)))
        return
    report = json.loads((STORE / "stage5_results.json").read_text(encoding="utf-8"))
    os.environ.setdefault("LEXIRAG_ROOT", str(ROOT))
    baseline = publish("baseline", report["baseline"], report["lineage"])
    challenger = publish("challenger", report["challenger"], report["lineage"])
    point(client, "baseline", baseline)
    point(client, "challenger", challenger)
    point(client, "validation", baseline)
    point(client, "validation-previous", baseline)
    point(client, "validation", challenger)
    frame = pd.DataFrame([{"question": "Quel est le salaire minimum selon le droit canadien ?",
                          "language": "fr"}])
    candidate_result = mlflow.pyfunc.load_model(f"models:/{NAME}@validation").predict(frame)
    if candidate_result.iloc[0].status != "refused":
        raise RuntimeError("Le candidat chargé par alias ne respecte pas le refus attendu.")
    rollback_event = rollback(client, "validation", "validation-previous")
    if rollback_event != {"before": challenger, "after": baseline}:
        raise RuntimeError("Le rollback ne désigne pas la version de référence.")
    restored_result = mlflow.pyfunc.load_model(f"models:/{NAME}@validation").predict(frame)
    if restored_result.iloc[0].status != "refused":
        raise RuntimeError("Le modèle restauré ne respecte pas le refus attendu.")

    promoted = compare(report)
    champion = challenger if promoted else baseline
    smoke = pd.DataFrame([{"question": "Selon l’article premier du Code de commerce marocain, que régit cette loi ?",
                          "language": "fr"}])
    checked = mlflow.pyfunc.load_model(f"models:/{NAME}/{champion}").predict(smoke)
    result = json.loads(checked.iloc[0].details_json)
    if result["status"] != "answered" or not any(
        citation["law"] == "15-95" and citation["article"] == "1"
        for citation in result["citations"]
    ):
        raise RuntimeError("Le contrôle d’inférence de la version retenue a échoué.")
    point(client, "previous", baseline)
    point(client, "champion", champion)
    champion_rollback = None
    if promoted:
        champion_rollback = {
            "rollback": rollback(client),
            "restore": rollback(client),
        }
        if get_version(client, "champion") != champion:
            raise RuntimeError("La restauration du champion a échoué.")
    audit = {"model": NAME, "baseline": baseline, "challenger": challenger, "champion": champion,
             "champion_rollback": champion_rollback,
             "promoted": promoted, "rollback": rollback_event,
             "rollback_predictions": {"candidate": candidate_result.iloc[0].status,
                                      "restored": restored_result.iloc[0].status},
             "champion_smoke": result}
    with mlflow.start_run(run_name="registry-validation"):
        mlflow.log_dict(audit, "registry_audit.json")
    (STORE / "registry_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2),
                                              encoding="utf-8")
    print(json.dumps({key: value for key, value in audit.items() if key != "champion_smoke"},
                     ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
