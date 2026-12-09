"""Initialise les volumes à partir des données projet montées en lecture seule."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from urllib.parse import unquote

import yaml


UID = 10001
REGISTERED_MODEL = "LexiRAG-AI"
ARTIFACT_FIELDS = (
    ("experiments", "artifact_location"),
    ("runs", "artifact_uri"),
    ("logged_models", "artifact_location"),
    ("model_versions", "storage_location"),
)


def artifact_relative(uri: str, root_uri: str) -> str:
    if uri == root_uri:
        return ""
    if not uri.startswith(root_uri + "/"):
        raise ValueError("URI MLflow de fichiers hors du dossier des artefacts.")
    relative = uri[len(root_uri) + 1:]
    parts = unquote(relative).replace("\\", "/").split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("URI d’artefact non sûre.")
    return relative


def database(path: Path):
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)


def registry_state(connection):
    row = connection.execute(
        "SELECT artifact_location FROM experiments WHERE name = ?", ("LexiRAG-stage5",)
    ).fetchone()
    if row is None or not row[0]:
        raise ValueError("Expérience LexiRAG-stage5 absente.")
    champion = connection.execute(
        """SELECT a.version, v.storage_location
           FROM registered_model_aliases a JOIN model_versions v
           ON a.name=v.name AND a.version=v.version
           WHERE a.name=? AND a.alias=?""", (REGISTERED_MODEL, "champion")
    ).fetchone()
    if champion is None or not champion[1]:
        raise ValueError("Alias champion absent du registre.")
    return row[0].rstrip("/"), champion


def model_config(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["flavors"]["python_function"]["config"]


def validate_chroma(chroma: Path, config: dict):
    manifest = json.loads((chroma / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("passages", 0) < 1 or not (chroma / "chroma.sqlite3").is_file():
        raise ValueError("L’index Chroma est incomplet.")
    for key in ("embedding_digest", "corpus_sha256"):
        if manifest[key] != config[key]:
            raise ValueError(f"L’index Chroma diffère du champion pour {key}.")
    return manifest


def validate_models(ollama: Path, config: dict):
    for model, digest in (("bge-m3:latest", config["embedding_digest"]),
                          (config["generator"], config["generator_digest"])):
        name, tag = model.split(":", 1)
        if not re.fullmatch(r"[\w.-]+", name) or not re.fullmatch(r"[\w.-]+", tag):
            raise ValueError("Tag de modèle attendu non pris en charge.")
        candidates = (
            ollama / "manifests-v2/ollama.com/library" / name / tag,
            ollama / "manifests/registry.ollama.ai/library" / name / tag,
        )
        path = next((candidate for candidate in candidates
                     if candidate.is_file() and sha256(candidate.read_bytes()).hexdigest() == digest), None)
        if path is None:
            raise ValueError(f"Manifeste Ollama introuvable ou empreinte différente pour {model}.")
        spec = json.loads(path.read_bytes())
        for layer in [spec["config"], *spec["layers"]]:
            if not re.fullmatch(r"sha256:[a-f0-9]{64}", layer["digest"]):
                raise ValueError("Identifiant de blob Ollama invalide.")
            blob = ollama / "blobs" / layer["digest"].replace(":", "-", 1)
            if not blob.is_file() or blob.stat().st_size != layer["size"]:
                raise ValueError(f"Blob Ollama manquant ou incomplet pour {model}.")


def export_mlflow(source: Path, target: Path):
    target.mkdir()
    with closing(database(source / "tracking.db")) as original, closing(sqlite3.connect(target / "tracking.db")) as copy, copy:
        root_uri, champion = registry_state(original)
        champion_path = source / "artifacts" / unquote(artifact_relative(champion[1], root_uri))
        config = model_config(champion_path / "MLmodel")
        original.backup(copy)
        for table, column in ARTIFACT_FIELDS:
            values = copy.execute(f'SELECT DISTINCT "{column}" FROM "{table}"').fetchall()
            for (value,) in values:
                if not value or not value.startswith("file:"):
                    continue
                if table == "experiments" and value.endswith("/mlruns/0"):
                    has_runs = copy.execute("""SELECT 1 FROM runs r JOIN experiments e
                                               ON r.experiment_id=e.experiment_id
                                               WHERE e.artifact_location=? LIMIT 1""", (value,)).fetchone()
                    if has_runs:
                        raise ValueError("Le registre par défaut contient des artefacts hors du projet.")
                    new = "mlflow-artifacts:/default"
                else:
                    new = f"mlflow-artifacts:/{artifact_relative(value, root_uri)}"
                copy.execute(f'UPDATE "{table}" SET "{column}"=? WHERE "{column}"=?', (new, value))
        if copy.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("La copie de la base MLflow ne passe pas le contrôle SQLite.")
    shutil.copytree(source / "artifacts", target / "artifacts",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for path in (target / "artifacts/models").glob("*/artifacts/MLmodel"):
        metadata = yaml.safe_load(path.read_text(encoding="utf-8"))
        flavor = metadata["flavors"]["python_function"]
        if code_path := flavor.get("model_code_path"):
            filename = PureWindowsPath(code_path).name
            if not (path.parent / filename).is_file():
                raise ValueError("Code du modèle MLflow manquant.")
            flavor["model_code_path"] = filename
        if metadata.get("artifact_path", "").startswith("file:"):
            metadata["artifact_path"] = f"mlflow-artifacts:/{artifact_relative(metadata['artifact_path'], root_uri)}"
        path.write_text(yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return str(champion[0]), config


def initialize(target: Path, populate, ownership=False):
    if target.exists():
        if not (target / ".lexirag-seed.json").is_file():
            raise ValueError(f"Volume déjà présent sans marqueur de préparation : {target}")
        return
    with TemporaryDirectory(prefix=".seed-", dir=target.parent) as temp:
        prepared = Path(temp) / "prepared"
        metadata = populate(prepared)
        (prepared / ".lexirag-seed.json").write_text(json.dumps(metadata), encoding="utf-8")
        if ownership:
            os.chown(prepared, UID, UID)
            for path in prepared.rglob("*"):
                os.chown(path, UID, UID, follow_symlinks=False)
        prepared.rename(target)
        print(f"Volume préparé : {target}", flush=True)


def seed(source: Path, state: Path):
    with closing(database(source / "mlflow/tracking.db")) as connection:
        old_uri, champion = registry_state(connection)
    path = source / "mlflow/artifacts" / unquote(artifact_relative(champion[1], old_uri))
    config = model_config(path / "MLmodel")
    manifest = validate_chroma(source / "chroma", config)
    validate_models(source / "ollama", config)

    def mlflow_store(target):
        version, _ = export_mlflow(source / "mlflow", target)
        return {"champion": version}

    def ollama_store(target):
        shutil.copytree(source / "ollama", target)
        return {"embedding_digest": config["embedding_digest"],
                "generator_digest": config["generator_digest"]}

    def chroma_store(target):
        shutil.copytree(source / "chroma", target)
        return {"corpus_sha256": manifest["corpus_sha256"], "passages": manifest["passages"]}

    initialize(state / "mlflow/store", mlflow_store, ownership=True)
    initialize(state / "ollama/repository", ollama_store)
    initialize(state / "chroma/lexirag", chroma_store)
    print(f"Volumes disponibles. Source du champion : version {champion[0]}.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    seed(Path("/source"), Path("/state"))


if __name__ == "__main__":
    main()
