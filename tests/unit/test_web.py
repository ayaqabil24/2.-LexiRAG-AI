from fastapi.testclient import TestClient
import httpx

from apps.web import server


def test_public_page_has_no_api_key(monkeypatch):
    monkeypatch.setenv("LEXIRAG_API_KEY", "server-only-test-key")
    with TestClient(server.app, base_url="http://localhost") as client:
        assert client.get('/', headers={'Host': 'other.test'}).status_code == 400
        for path in ("/", "/assets/chat.js"):
            response = client.get(path)
            assert response.status_code == 200
            assert "server-only-test-key" not in response.text
            assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]


def test_relay_only_sends_server_key_upstream(monkeypatch):
    monkeypatch.setenv("LEXIRAG_API_KEY", "server-only-test-key")
    monkeypatch.setenv("LEXIRAG_API_URL", "http://api")
    real_client = httpx.AsyncClient

    def upstream(request):
        assert str(request.url) == "http://api/predict"
        assert request.headers["X-API-Key"] == "server-only-test-key"
        return httpx.Response(200, json={"status": "refused", "reason": "translation_not_verified"})

    monkeypatch.setattr(server.httpx, "AsyncClient",
                        lambda **options: real_client(transport=httpx.MockTransport(upstream), **options))
    with TestClient(server.app, base_url="http://localhost") as client:
        payload = {"question": "Question", "language": "ar"}
        assert client.post("/chat/predict", json=payload).json()["reason"] == "translation_not_verified"
        assert client.post("/chat/predict", json=payload, headers={"Origin": "https://other.test"}).status_code == 403
        assert client.post("/chat/predict", json={"question": ""}).status_code == 422


def test_relay_masks_connection_and_timeout_errors(monkeypatch):
    monkeypatch.setenv("LEXIRAG_API_KEY", "server-only-test-key")
    real_client = httpx.AsyncClient

    def broken(request):
        if request.url.path == "/ready":
            raise httpx.ConnectError("private endpoint")
        raise httpx.ReadTimeout("private endpoint")

    monkeypatch.setattr(server.httpx, "AsyncClient",
                        lambda **options: real_client(transport=httpx.MockTransport(broken), **options))
    with TestClient(server.app, base_url="http://localhost") as client:
        assert client.get("/chat/status").json() == {"code": "unavailable"}
        response = client.post("/chat/predict", json={"question": "Question"})
        assert response.status_code == 504 and response.json() == {"code": "timeout"}
