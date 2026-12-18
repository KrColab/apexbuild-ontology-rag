"""FastAPI endpoint, input validation, path-traversal, and security-header tests."""

from unittest.mock import MagicMock

import pytest
import requests
from fastapi.testclient import TestClient

import server
from rag_engine import NO_CONTEXT_RESPONSE, HybridOntologyRAG


@pytest.fixture()
def client(rag_engine: HybridOntologyRAG, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Provide a TestClient backed by the prebuilt session RAG engine."""
    monkeypatch.setattr(server, "_engine", rag_engine)
    return TestClient(server.app)


def _assert_security_headers(headers) -> None:
    assert headers.get("x-content-type-options") == "nosniff"
    assert headers.get("x-frame-options") == "DENY"
    assert headers.get("referrer-policy") == "strict-origin-when-cross-origin"


def test_health_endpoint_reports_index_and_ollama_status(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"models": [{"name": "qwen2.5:7b"}]}
    monkeypatch.setattr(server.requests, "get", lambda *args, **kwargs: mock_resp)

    resp = client.get("/api/health")
    assert resp.status_code == 200
    _assert_security_headers(resp.headers)
    data = resp.json()
    assert data["status"] == "ok"
    assert data["index"]["ready"] is True
    assert data["index"]["pdf_chunks"] > 0
    assert data["index"]["owl_axioms"] == 62
    assert data["ollama"]["available"] is True
    assert data["ollama"]["models_count"] == 1


def test_health_endpoint_handles_unreachable_ollama(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def raise_conn(*args, **kwargs):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(server.requests, "get", raise_conn)

    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["index"]["ready"] is True
    assert data["ollama"]["available"] is False
    assert data["ollama"]["error"] is not None


def test_config_and_pdfs_endpoints_and_headers(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        HybridOntologyRAG,
        "get_available_ollama_models",
        staticmethod(lambda: ["qwen2.5:7b", "qwen2.5:3b"]),
    )

    cfg = client.get("/api/config")
    assert cfg.status_code == 200
    _assert_security_headers(cfg.headers)
    cfg_json = cfg.json()
    assert cfg_json["stats"]["owl_classes"] == 50
    assert cfg_json["stats"]["owl_filename"] == "construction_company.owl"

    pdfs = client.get("/api/pdfs")
    assert pdfs.status_code == 200
    _assert_security_headers(pdfs.headers)
    pdfs_json = pdfs.json()
    assert pdfs_json["total_files"] == 10
    first_file = pdfs_json["files"][0]["filename"]

    detail = client.get(f"/api/pdfs/{first_file}")
    assert detail.status_code == 200
    _assert_security_headers(detail.headers)
    assert detail.json()["file"]["filename"] == first_file
    assert len(detail.json()["chunks"]) > 0


def test_pdf_path_traversal_and_missing_file_rejected(client: TestClient) -> None:
    missing = client.get("/api/pdfs/does_not_exist.pdf")
    assert missing.status_code == 404

    for malicious in (
        "..",
        "..%2Fserver.py",
        "..%5Cserver.py",
        "subdir%2F01_company_profile_and_organization.pdf",
    ):
        resp = client.get(f"/api/pdfs/{malicious}")
        assert resp.status_code in (400, 404)


def test_chat_query_length_validation_and_guardrail_sse(client: TestClient) -> None:
    empty_resp = client.post("/api/chat", json={"query": ""})
    assert empty_resp.status_code == 422

    too_long_resp = client.post("/api/chat", json={"query": "a" * 2001})
    assert too_long_resp.status_code == 422

    whitespace_resp = client.post("/api/chat", json={"query": "   "})
    assert whitespace_resp.status_code == 400

    ood_resp = client.post(
        "/api/chat",
        json={"query": "How do I bake a chocolate cake with strawberries?"},
    )
    assert ood_resp.status_code == 200
    _assert_security_headers(ood_resp.headers)
    assert "event: guardrail" in ood_resp.text
    assert NO_CONTEXT_RESPONSE[:40] in ood_resp.text


def test_ontology_endpoint_and_compare_guardrail(client: TestClient) -> None:
    onto_resp = client.get("/api/ontology")
    assert onto_resp.status_code == 200
    _assert_security_headers(onto_resp.headers)
    onto_json = onto_resp.json()
    assert onto_json["owl_filename"] == "construction_company.owl"
    assert len(onto_json["classes"]) == 50
    assert len(onto_json["properties"]) == 12

    too_long_cmp = client.post("/api/chat/compare", json={"query": "x" * 2001})
    assert too_long_cmp.status_code == 422

    cmp_ood = client.post(
        "/api/chat/compare",
        json={"query": "How do I bake a chocolate cake with strawberries?"},
    )
    assert cmp_ood.status_code == 200
    _assert_security_headers(cmp_ood.headers)
    assert "event: guardrail" in cmp_ood.text
    assert NO_CONTEXT_RESPONSE[:40] in cmp_ood.text
