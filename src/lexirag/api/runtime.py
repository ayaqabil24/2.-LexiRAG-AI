"""Accès au modèle enregistré et aux services locaux."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
from threading import Lock
from time import perf_counter

import httpx
import mlflow
from mlflow import MlflowClient
from mlflow.pyfunc import load_model
from ollama import ResponseError
import pandas as pd
from pydantic import SecretStr

from lexirag.api.schemas import Health, ModelInfo, Prediction, Question


ROOT = Path(__file__).resolve().parents[3]
MODEL_NAME = "LexiRAG-AI"
ALIAS = "champion"
EMBEDDING_MODEL = "bge-m3:latest"
GENERATOR = "qwen3:1.7b"


class Unavailable(Exception):
    def __init__(self, service: str):
        self.service = service
        super().__init__(service)


class InvalidPrediction(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    api_key: SecretStr
    registry_uri: str
    ollama_url: str
    root: Path
    source_only_translations: bool = False

    @classmethod
    def from_env(cls):
        key = os.environ.get("LEXIRAG_API_KEY", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", key):
            raise RuntimeError("Définir LEXIRAG_API_KEY avec 32 à 256 caractères ASCII URL-safe.")
        root = Path(os.environ.get("LEXIRAG_ROOT", ROOT)).resolve()
        policy = os.environ.get("LEXIRAG_TRANSLATION_POLICY", "allow")
        if policy not in {"allow", "source-only"}:
            raise RuntimeError("LEXIRAG_TRANSLATION_POLICY doit valoir allow ou source-only.")
        return cls(
            api_key=SecretStr(key),
            registry_uri=os.environ.get("LEXIRAG_MLFLOW_URI")
            or f"sqlite:///{(root / 'work/mlflow/tracking.db').as_posix()}",
            ollama_url=os.environ.get("LEXIRAG_OLLAMA_URL") or "http://127.0.0.1:11434",
            root=root,
            source_only_translations=policy == "source-only",
        )


def source_only(prediction: Prediction) -> Prediction:
    """Évite de restituer une traduction juridique produite sans source dans la langue demandée."""
    if prediction.status != "answered" or all(
        citation.language == prediction.language for citation in prediction.citations
    ):
        return prediction
    messages = {
        "fr": "Les passages sont disponibles dans une autre langue. Une traduction vérifiée est nécessaire.",
        "ar": "المقاطع متاحة بلغة أخرى. تلزم ترجمة موثوقة قبل تقديم إجابة.",
    }
    data = prediction.model_dump(exclude={"disclaimer"})
    data.update(status="refused", reason="translation_not_verified",
                answer=messages[prediction.language], citations=[], notes=[])
    return Prediction.model_validate(data)


class ModelRuntime:
    def __init__(self, settings: Settings):
        self.settings = settings
        os.environ["LEXIRAG_ROOT"] = str(settings.root)
        os.environ["LEXIRAG_OLLAMA_URL"] = settings.ollama_url
        mlflow.set_tracking_uri(settings.registry_uri)
        mlflow.set_registry_uri(settings.registry_uri)
        self.client = MlflowClient(tracking_uri=settings.registry_uri, registry_uri=settings.registry_uri)
        self._http = httpx.Client(base_url=settings.ollama_url, timeout=3.0, trust_env=False)
        self._lock = Lock()
        self._model = None
        self._info: ModelInfo | None = None

    def close(self):
        self._http.close()

    def _resolve(self) -> str:
        try:
            version = self.client.get_model_version_by_alias(MODEL_NAME, ALIAS)
            return str(version.version)
        except Exception as exc:
            raise Unavailable("mlflow") from exc

    def _ollama_models(self) -> dict[str, str]:
        try:
            response = self._http.get("/api/tags")
            response.raise_for_status()
            models = {row["name"]: row["digest"] for row in response.json()["models"]}
            if not models.get(EMBEDDING_MODEL) or not models.get(GENERATOR):
                raise ValueError("Modèle local manquant.")
            return models
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            raise Unavailable("ollama") from exc

    def _check_index(self):
        index = self.settings.root / "artifacts" / "chroma" / "lexirag"
        if not all((index / name).is_file() for name in ("manifest.json", "chroma.sqlite3")):
            raise Unavailable("chroma")

    def health(self) -> Health:
        services = {"api": "up"}
        for name, probe in (("mlflow", self._resolve), ("ollama", self._ollama_models),
                            ("chroma", self._check_index)):
            try:
                probe()
            except Unavailable:
                services[name] = "down"
            else:
                services[name] = "up"
        return Health(status="ok" if "down" not in services.values() else "degraded",
                      services=services)

    def _load(self) -> tuple[object, ModelInfo]:
        version = self._resolve()
        self._check_index()
        digests = self._ollama_models()
        if self._info is None or self._info.version != version:
            try:
                # La version numérique attache les métadonnées et la prédiction au même modèle.
                model = load_model(f"models:/{MODEL_NAME}/{version}", suppress_warnings=True)
                config = model.metadata.flavors["python_function"]["config"]
                info = ModelInfo(name=MODEL_NAME, version=version,
                                 embedding_model=EMBEDDING_MODEL, **config)
            except (httpx.HTTPError, ConnectionError, TimeoutError, ResponseError) as exc:
                raise Unavailable("ollama") from exc
            except Exception as exc:
                raise Unavailable("pipeline") from exc
            self._model, self._info = model, info
        info = self._info
        self._check_digests(info, digests)
        return self._model, info

    @staticmethod
    def _check_digests(info, digests):
        if (digests.get(info.embedding_model) != info.embedding_digest
                or digests.get(info.generator) != info.generator_digest):
            raise Unavailable("ollama")

    def info(self) -> ModelInfo:
        # Le descripteur est publié en une affectation après chargement. Les
        # sondes d'un modèle déjà chargé peuvent vérifier ses dépendances
        # pendant une génération, sans prendre le verrou d'inférence.
        cached = self._info
        if cached is not None and self._resolve() == cached.version:
            self._check_index()
            digests = self._ollama_models()
            self._check_digests(cached, digests)
            return cached
        with self._lock:
            _, info = self._load()
            return info

    def predict(self, question: Question) -> Prediction:
        started = perf_counter()
        with self._lock:
            model, info = self._load()
            try:
                result = model.predict(pd.DataFrame([question.model_dump()]))
            except (httpx.HTTPError, ConnectionError, TimeoutError, ResponseError) as exc:
                raise Unavailable("ollama") from exc
            try:
                details = json.loads(result.iloc[0]["details_json"])
                prediction = Prediction(**details, model_version=info.version,
                                        api_seconds=perf_counter() - started)
                return source_only(prediction) if self.settings.source_only_translations else prediction
            except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
                raise InvalidPrediction from exc
