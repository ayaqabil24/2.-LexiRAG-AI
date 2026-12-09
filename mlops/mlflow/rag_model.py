"""Modèle MLflow du chatbot LexiRAG et contrôle des dépendances locales."""

from dataclasses import asdict
import json
import os
from pathlib import Path

from mlflow.models import set_model
from mlflow.pyfunc import PythonModel
from ollama import Client
import pandas as pd

from lexirag.rag.chatbot import CHAT_MODEL, create_chatbot


class LexiRAGModel(PythonModel):
    def load_context(self, context):
        config = context.model_config
        root = Path(os.environ.get("LEXIRAG_ROOT", Path.cwd())).resolve()
        index = root / "artifacts/chroma/lexirag"
        url = os.environ.get("LEXIRAG_OLLAMA_URL", "http://127.0.0.1:11434")
        manifest = json.loads((index / "manifest.json").read_text(encoding="utf-8"))
        for field in ("corpus_sha256", "embedding_digest"):
            if manifest[field] != config[field]:
                raise ValueError(f"Index local incompatible avec cette version : {field}")
        digests = {model.model: model.digest for model in Client(host=url).list().models}
        if digests.get(CHAT_MODEL) != config["generator_digest"]:
            raise ValueError("Le modèle Qwen3 local ne correspond pas à cette version.")
        self.chatbot = create_chatbot(index, url, float(config["threshold"]), int(config["top_k"]))

    def predict(self, context, model_input, params=None):
        results = []
        for row in model_input.itertuples(index=False):
            result = self.chatbot.ask(row.question, row.language)
            results.append({
                "status": result.status,
                "language": result.language,
                "answer": result.answer,
                "details_json": json.dumps(asdict(result), ensure_ascii=False),
            })
        return pd.DataFrame(results)


set_model(LexiRAGModel())
