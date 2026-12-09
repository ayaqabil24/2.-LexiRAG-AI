"""Test de rollback sur deux alias exclusivement réservés à l'exercice."""
import json
import os

import mlflow
from mlflow import MlflowClient
import pandas as pd

NAME = "LexiRAG-AI"
CANDIDATE_ALIAS = "stage10-exercise"
BACKUP_ALIAS = "stage10-exercise-previous"


def version(client, alias):
    return str(client.get_model_version_by_alias(NAME, alias).version)


def smoke(alias):
    model = mlflow.pyfunc.load_model(f"models:/{NAME}@{alias}")
    frame = pd.DataFrame([{"question": "Quel est le salaire minimum selon le droit canadien ?",
                           "language": "fr"}])
    result = str(model.predict(frame).iloc[0]["status"])
    if result != "refused":
        raise RuntimeError("Le modèle ne refuse pas le cas hors juridiction.")
    return result


def main():
    uri = os.environ["LEXIRAG_MLFLOW_URI"]
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    client = MlflowClient()
    champion = version(client, "champion")
    stable = version(client, "previous")
    existing = client.get_registered_model(NAME).aliases
    if champion == stable or CANDIDATE_ALIAS in existing or BACKUP_ALIAS in existing:
        raise RuntimeError("Exercice indisponible : alias d'essai occupé ou version stable identique.")
    owned = []
    try:
        for alias, target in ((CANDIDATE_ALIAS, champion), (BACKUP_ALIAS, stable)):
            client.set_registered_model_alias(NAME, alias, target)
            owned.append(alias)
        before = version(client, CANDIDATE_ALIAS)
        prior_prediction = smoke(CANDIDATE_ALIAS)
        client.set_registered_model_alias(NAME, CANDIDATE_ALIAS, version(client, BACKUP_ALIAS))
        after = version(client, CANDIDATE_ALIAS)
        restored_prediction = smoke(CANDIDATE_ALIAS)
        if (before, after) != (champion, stable) or version(client, "champion") != champion:
            raise RuntimeError("Rollback incohérent.")
    finally:
        for alias in owned:
            client.delete_registered_model_alias(NAME, alias)
    if set(owned) & set(client.get_registered_model(NAME).aliases):
        raise RuntimeError("Les alias temporaires n'ont pas été nettoyés.")
    print(json.dumps({"before": before, "after": after, "first_prediction": prior_prediction,
                      "restored_prediction": restored_prediction, "champion": champion,
                      "champion_preserved": version(client, "champion") == champion,
                      "temporary_aliases_removed": True}))


if __name__ == "__main__":
    main()
