"""Interface web locale et relais HTTP côté serveur."""
from contextlib import asynccontextmanager
import os
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from lexirag.api.schemas import Question

ROOT = Path(__file__).resolve().parent
@asynccontextmanager
async def lifespan(instance):
    base_url = os.getenv("LEXIRAG_API_URL", "http://127.0.0.1:8000")
    async with httpx.AsyncClient(base_url=base_url, trust_env=False) as client:
        instance.state.upstream = client
        yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost'])
app.mount("/assets", StaticFiles(directory=ROOT / "assets"))


@app.middleware("http")
async def browser_policy(request: Request, call_next):
    response = await call_next(request)
    response.headers.update({
        "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    })
    return response


@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")


@app.get("/healthz")
def health():
    return {"status": "ok"}


async def relay(client, path, payload=None):
    key = os.getenv("LEXIRAG_API_KEY")
    if not key:
        return JSONResponse({"code": "unavailable"}, status_code=503)
    timeout = httpx.Timeout(210 if payload is not None else 40, connect=5)
    try:
        response = await client.request(
            "POST" if payload is not None else "GET", path, timeout=timeout,
            json=payload, headers={"X-API-Key": key},
        )
    except httpx.TimeoutException:
        return JSONResponse({"code": "timeout"}, status_code=504)
    except httpx.RequestError:
        return JSONResponse({"code": "unavailable"}, status_code=503)
    if response.status_code != 200:
        status = 503 if response.status_code in (401, 403) else response.status_code
        return JSONResponse({"code": "upstream_error"}, status_code=status)
    return Response(response.content, media_type="application/json")


@app.get("/chat/status")
async def status(request: Request):
    return await relay(request.app.state.upstream, "/ready")


@app.post("/chat/predict")
async def predict(question: Question, request: Request):
    origin = request.headers.get("origin")
    if origin is not None and origin != f"{request.url.scheme}://{request.url.netloc}":
        return JSONResponse({"code": "origin_denied"}, status_code=403)
    return await relay(request.app.state.upstream, "/predict", question.model_dump())
