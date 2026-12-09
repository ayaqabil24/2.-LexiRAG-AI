"""Métriques Prometheus à cardinalité bornée, sans texte de requête."""
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, Info, ProcessCollector

LATENCY_BUCKETS = (0.5, 1, 2, 4, 8, 12, 16, 20, 25, 30, 40, 50, 60, 75, 90, 120, 180, 240)
SIMILARITY_BUCKETS = (0, 0.5, 1, 1.2, 1.35, 1.45, 1.5, 1.55, 1.6, 1.65, 1.7, 1.75, 1.8, 1.9, 2)


class Telemetry:
    def __init__(self):
        self.registry = CollectorRegistry()
        ProcessCollector(registry=self.registry)
        self.http = Counter("lexirag_http_requests", "Requêtes HTTP traitées", ("route", "code"),
                            registry=self.registry)
        self.predictions = Counter("lexirag_predictions", "Prédictions produites", ("language", "outcome"),
                                   registry=self.registry)
        self.latency = Histogram("lexirag_prediction_seconds", "Durée API de la prédiction",
                                 ("language", "outcome"), buckets=LATENCY_BUCKETS, registry=self.registry)
        self.similarity = Histogram("lexirag_similarity_shifted", "Meilleur cosinus plus un",
                                    ("language",), buckets=SIMILARITY_BUCKETS, registry=self.registry)
        self.model = Info("lexirag_champion", "Version chargée du modèle", registry=self.registry)
        self.corpus = Info("lexirag_corpus", "Empreinte du corpus déclaré par le champion", registry=self.registry)
        self.services = Gauge("lexirag_service_up", "Dépendances vérifiées par l'API", ("service",),
                              registry=self.registry)
        for language in ("fr", "ar"):
            for outcome in ("answered", "refused"):
                self.predictions.labels(language, outcome)
                self.latency.labels(language, outcome)
            self.similarity.labels(language)
        for code in (200, 401, 422, 500, 502, 503):
            self.http.labels("/predict", str(code))

    def record_prediction(self, result):
        self.predictions.labels(result.language, result.status).inc()
        self.latency.labels(result.language, result.status).observe(result.api_seconds)
        if result.best_similarity is not None:
            self.similarity.labels(result.language).observe(1 + min(1, max(-1, result.best_similarity)))

    def record_model(self, info):
        self.model.info({"version": info.version})
        self.corpus.info({"sha256": info.corpus_sha256})
