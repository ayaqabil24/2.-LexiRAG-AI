"""Application REST locale de LexiRAG AI."""

from collections import Counter
from contextlib import asynccontextmanager
from hashlib import sha256
import json
import logging
from secrets import compare_digest
from threading import Lock
from time import perf_counter
from uuid import uuid4

from fastapi import Depends, FastAPI, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from fastapi.security import APIKeyHeader

from lexirag.api.telemetry import Telemetry
from lexirag.api.runtime import InvalidPrediction, ModelRuntime, Settings, Unavailable
from lexirag.api.schemas import ErrorBody, Health, MetricsReport, ModelInfo, Prediction, Question, Readiness


LOGGER = logging.getLogger("lexirag.api")
LOGGER.setLevel(logging.INFO)
LOGGER.propagate = False
if not LOGGER.handlers:
    LOGGER.addHandler(logging.StreamHandler())

KEY_HEADER = APIKeyHeader(name="X-API-Key", scheme_name="LexiRAGKey", auto_error=False)
PROTECTED = {
    401: {"model": ErrorBody, "description": "Clé API absente ou invalide"},
    503: {"model": ErrorBody, "description": "Dépendance locale indisponible"},
}


class Metrics:
    def __init__(self):
        self._lock = Lock()
        self._started = perf_counter()
        self._http = Counter()
        self._predictions = Counter()
        self._duration_sum = 0.0
        self._duration_max = 0.0

    def record_request(self, status: int):
        with self._lock:
            self._http[str(status)] += 1

    def record_prediction(self, result: Prediction):
        with self._lock:
            self._predictions[result.status] += 1
            self._duration_sum += result.api_seconds
            self._duration_max = max(self._duration_max, result.api_seconds)

    def report(self) -> MetricsReport:
        with self._lock:
            count = self._predictions.total()
            return MetricsReport(
                uptime_seconds=perf_counter() - self._started,
                requests_total=self._http.total(),
                requests_by_status=dict(self._http),
                predictions_total=count,
                predictions_answered=self._predictions["answered"],
                predictions_refused=self._predictions["refused"],
                prediction_mean_seconds=self._duration_sum / count if count else 0,
                prediction_max_seconds=self._duration_max,
            )


class Unauthorized(Exception):
    pass


def require_key(request: Request, supplied: str | None = Security(KEY_HEADER)):
    digest = sha256((supplied or "").encode("utf-8")).digest()
    if not compare_digest(request.app.state.key_digest, digest):
        raise Unauthorized


def runtime(request: Request) -> ModelRuntime:
    return request.app.state.runtime


def error(request: Request, status: int, code: str, message: str, headers=None):
    request.state.error_code = code
    return JSONResponse(status_code=status, content=ErrorBody(code=code, message=message).model_dump(),
                        headers=headers)


def create_app(settings: Settings | None = None, runtime_factory=ModelRuntime) -> FastAPI:
    @asynccontextmanager
    async def lifespan(instance: FastAPI):
        config = settings if settings is not None else Settings.from_env()
        service = runtime_factory(config)
        instance.state.runtime = service
        instance.state.metrics = Metrics()
        instance.state.telemetry = Telemetry()
        instance.state.key_digest = sha256(config.api_key.get_secret_value().encode("utf-8")).digest()
        try:
            yield
        finally:
            service.close()

    app = FastAPI(
        title="LexiRAG AI",
        version="1.0.0",
        description="Recherche juridique marocaine sourcée, en français et en arabe.",
        lifespan=lifespan,
        swagger_ui_parameters={"persistAuthorization": False},
    )

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        request_id = uuid4().hex
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            response = error(request, 500, "internal_error", "Erreur interne du service.")
        response.headers["X-Request-ID"] = request_id
        request.app.state.metrics.record_request(response.status_code)
        route = request.scope.get("route")
        route_name = getattr(route, "path", "unmatched")
        if route_name not in {"/metrics", "/health", "/ready"}:
            request.app.state.telemetry.http.labels(route_name, str(response.status_code)).inc()
        LOGGER.info(json.dumps({
            "event": "http_request",
            "request_id": request_id,
            "route": getattr(route, "path", "unmatched"),
            "status": response.status_code,
            "duration_ms": round((perf_counter() - started) * 1000, 3),
            "error_code": getattr(request.state, "error_code", None),
        }, separators=(",", ":")))
        return response

    @app.exception_handler(Unauthorized)
    async def reject_key(request: Request, _exception: Unauthorized):
        return error(request, 401, "unauthorized", "Clé API absente ou invalide.",
                     headers={"WWW-Authenticate": 'ApiKey realm="LexiRAG"'})

    @app.exception_handler(RequestValidationError)
    async def reject_input(request: Request, _exception: RequestValidationError):
        return error(request, 422, "invalid_input", "Question ou langue invalide.")

    @app.exception_handler(Unavailable)
    async def unavailable(request: Request, exception: Unavailable):
        return error(request, 503, f"{exception.service}_unavailable", "Service indisponible.",
                     headers={"Retry-After": "5"})

    @app.exception_handler(InvalidPrediction)
    async def invalid_prediction(request: Request, _exception: InvalidPrediction):
        return error(request, 502, "invalid_prediction", "Réponse du modèle invalide.")

    @app.get("/health", response_model=Health, tags=["Exploitation"])
    def health(request: Request, service: ModelRuntime = Depends(runtime)):
        health_state = service.health()
        for name, state in health_state.services.items():
            request.app.state.telemetry.services.labels(name).set(state == "up")
        return health_state

    @app.get("/ready", response_model=Readiness, responses=PROTECTED, tags=["Exploitation"],
             dependencies=[Depends(require_key)])
    def ready(request: Request, service: ModelRuntime = Depends(runtime)):
        model = service.info()
        request.app.state.telemetry.record_model(model)
        return Readiness(model_version=model.version)

    @app.get("/model/info", response_model=ModelInfo, responses=PROTECTED, tags=["Modèle"],
             dependencies=[Depends(require_key)])
    def info(service: ModelRuntime = Depends(runtime)):
        return service.info()

    @app.get("/metrics", response_model=MetricsReport, responses=PROTECTED, tags=["Exploitation"],
             dependencies=[Depends(require_key)])
    def metrics(request: Request, format: str = "json"):
        if format == "prometheus":
            return Response(generate_latest(request.app.state.telemetry.registry), media_type=CONTENT_TYPE_LATEST)
        return request.app.state.metrics.report()

    @app.post(
        "/predict", response_model=Prediction, tags=["Modèle"],
        dependencies=[Depends(require_key)],
        responses={**PROTECTED,
                   422: {"model": ErrorBody, "description": "Question ou langue invalide"},
                   502: {"model": ErrorBody, "description": "Sortie du modèle invalide"}},
    )
    def predict(request: Request, question: Question, service: ModelRuntime = Depends(runtime)):
        result = service.predict(question)
        request.app.state.metrics.record_prediction(result)
        request.app.state.telemetry.record_prediction(result)
        return result

    return app


app = create_app()
