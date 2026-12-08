from __future__ import annotations

from io import BytesIO

from fastapi.testclient import TestClient
from docx import Document
import pytest

from backend import api
from backend.validation import validate_upload


def make_docx(text: str = "Art. 1. Texto de exemplo.") -> bytes:
    document = Document()
    document.add_paragraph(text)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


client = TestClient(api.app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_accepts_the_local_vite_origin() -> None:
    response = client.options(
        "/api/rules",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"


def test_config_and_rules_endpoints_load_catalog() -> None:
    config_response = client.get("/api/config")
    rules_response = client.get("/api/rules")

    assert config_response.status_code == 200
    assert config_response.json()["appName"] == "REDIGE"
    assert config_response.json()["maxUploadMb"] == 50
    assert set(config_response.json()["converterExtensions"]) == {
        ".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".html", ".htm"
    }
    assert rules_response.status_code == 200
    rule_ids = {rule["id"] for rule in rules_response.json()["rules"]}
    assert {"A1", "A2", "A4", "A5", "A6"}.issubset(rule_ids)


def test_validate_endpoint_accepts_valid_docx() -> None:
    response = client.post(
        "/api/validate",
        files={"file": ("minuta.docx", make_docx(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["kind"] == "docx"
    assert payload["filename"] == "minuta.docx"
    assert payload["sizeBytes"] > 0


def test_validate_endpoint_rejects_non_word_file() -> None:
    response = client.post(
        "/api/validate",
        files={"file": ("minuta.pdf", b"not a word file", "application/pdf")},
    )
    assert response.status_code == 200
    assert response.json()["ok"] is False


def test_review_runs_and_returns_downloadable_docx() -> None:
    content = make_docx("Art. 1. Texto de exemplo.")
    response = client.post(
        "/api/review",
        data={"authorized": "A1,A2,A4,A5,A6"},
        files={"file": ("minuta.docx", content, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "DONE", payload
    assert payload["outputBase64"]
    assert payload["outputName"] == "minuta_revisada.docx"
    assert any("Art. 1º" in change["after"] for change in payload["engine"]["changes"])
    first_change = payload["engine"]["changes"][0]
    assert first_change["rule"] == "A1"
    assert first_change["detail"]
    assert payload["verification"]["checks"]
    assert all(check["ok"] for check in payload["verification"]["checks"])


def test_convert_endpoint_returns_docx_payload(monkeypatch) -> None:
    from backend import convert as convert_module

    docx_bytes = make_docx("Texto convertido.")
    monkeypatch.setattr(convert_module, "_run_libreoffice_to_docx", lambda _data, _ext: docx_bytes)
    legacy_doc_bytes = bytes.fromhex("D0CF11E0A1B11AE1") + b"legacy-doc-payload"

    response = client.post(
        "/api/convert",
        files={"file": ("minuta-antiga.doc", legacy_doc_bytes, "application/msword")},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["ok"] is True
    assert payload["outputName"] == "minuta-antiga.docx"
    assert payload["outputBase64"]
    assert payload["sizeBytes"] == len(docx_bytes)
    assert payload["sourceFormat"] == "doc"
    assert payload["alreadyDocx"] is False


def test_validation_rejects_empty_data() -> None:
    result = validate_upload("minuta.docx", b"")
    assert result.ok is False
    assert result.code == "empty"


def test_review_converts_legacy_doc_before_analysis(monkeypatch) -> None:
    from backend import review as review_module

    docx_bytes = make_docx("Art. 1. Texto de exemplo.")
    monkeypatch.setattr(review_module, "doc_to_docx", lambda _data: docx_bytes)
    legacy_doc_bytes = bytes.fromhex("D0CF11E0A1B11AE1") + b"legacy-doc-payload"

    response = client.post(
        "/api/review",
        data={"authorized": "A1,A2,A4,A5,A6"},
        files={"file": ("minuta-antiga.doc", legacy_doc_bytes, "application/msword")},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "DONE", payload
    assert payload["convertedFromDoc"] is True
    assert payload["outputBase64"]


def test_all_implemented_rules_are_represented_in_review_payload() -> None:
    content = make_docx(
        "Art. 1. Texto inicial.",
    )
    document = Document(BytesIO(content))
    document.add_paragraph("§ 1. Dispositivo único.")
    document.add_paragraph("I — Primeiro item")
    document.add_paragraph("II — Segundo item")
    document.add_paragraph("A data foi 1 de janeiro de 2.026 e a ufpb publicou a resolução.")
    buffer = BytesIO()
    document.save(buffer)

    response = client.post(
        "/api/review",
        data={"authorized": "A1,A2,A4,A5,A6"},
        files={"file": ("regras.docx", buffer.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "DONE", payload
    after_text = " ".join(change["after"] for change in payload["engine"]["changes"])
    rules = {change["rule"] for change in payload["engine"]["changes"]}
    assert {"A1", "A2", "A4", "A5", "A6"}.issubset(rules)
    assert "Parágrafo único." in after_text
    assert "1º de janeiro de 2026" in after_text
    assert "UFPB" in after_text
    assert all(check["ok"] for check in payload["verification"]["checks"])


def test_convert_endpoint_supports_pdf(monkeypatch) -> None:
    from backend import convert as convert_module

    docx_bytes = make_docx("Texto extraído do PDF.")
    monkeypatch.setattr(convert_module, "_run_pdf2docx", lambda _data: docx_bytes)

    response = client.post(
        "/api/convert",
        files={"file": ("resolucao.pdf", b"%PDF-1.7\nconteudo de teste", "application/pdf")},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["outputName"] == "resolucao.docx"
    assert payload["sourceFormat"] == "pdf"
    assert "PDF convertido" in payload["message"]
    assert payload["outputBase64"]


def test_convert_endpoint_keeps_valid_docx_without_modification() -> None:
    content = make_docx("Documento já em DOCX.")
    response = client.post(
        "/api/convert",
        files={"file": ("ja-formatado.docx", content, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["alreadyDocx"] is True
    assert payload["sourceFormat"] == "docx"
    assert payload["outputBase64"]


def test_convert_endpoint_rejects_pdf_with_invalid_signature() -> None:
    response = client.post(
        "/api/convert",
        files={"file": ("falso.pdf", b"isto nao e PDF", "application/pdf")},
    )

    assert response.status_code == 422
    assert "PDF válido" in response.json()["detail"]


def test_converter_validation_rejects_unsupported_extension() -> None:
    from backend.convert import _validate_conversion_upload

    result = _validate_conversion_upload("planilha.xlsx", b"not a document")
    assert result.ok is False
    assert result.code == "bad_extension"


def test_converter_validation_accepts_rtf_signature() -> None:
    from backend.convert import _validate_conversion_upload

    result = _validate_conversion_upload("texto.rtf", b"{\\rtf1\\ansi Teste}")
    assert result.ok is True
    assert result.kind == "rtf"


def test_convert_endpoint_rejects_upload_over_limit(monkeypatch) -> None:
    monkeypatch.setattr(api.config, "MAX_UPLOAD_MB", 1)
    response = client.post(
        "/api/convert",
        files={"file": ("grande.txt", b"x" * (1024 * 1024 + 1), "text/plain")},
    )

    assert response.status_code == 413
    assert "limite de 1 MB" in response.json()["detail"]


def test_convert_pdf_reports_missing_dependency_as_http_error() -> None:
    import importlib.util

    if importlib.util.find_spec("pdf2docx") is not None:
        pytest.skip("pdf2docx está instalado; o fluxo real é testado em test_converter_formats.py.")

    response = client.post(
        "/api/convert",
        files={"file": ("documento.pdf", b"%PDF-1.7\nconteudo", "application/pdf")},
    )

    assert response.status_code == 422
    assert "pdf2docx" in response.json()["detail"]
