from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "src" / "frontend"
FRONTEND_SRC = FRONTEND / "src"


def read_source(filename: str) -> str:
    return (FRONTEND_SRC / filename).read_text(encoding="utf-8")


def test_vite_entry_and_build_configuration_exist() -> None:
    package = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
    assert package["scripts"]["dev"] == "vite"
    assert "vite build" in package["scripts"]["build"]
    assert "tsc" in package["scripts"]["build"]
    assert (FRONTEND / "index.html").is_file()
    assert (FRONTEND_SRC / "main.tsx").is_file()
    assert (FRONTEND_SRC / "index.css").is_file()
    assert (FRONTEND / ".nvmrc").is_file()
    assert (FRONTEND / ".env").read_text(encoding="utf-8").strip() == "VITE_API_URL=http://127.0.0.1:8000"


def test_review_and_converter_dropzones_share_selection_and_drop_handlers() -> None:
    source = read_source("RedigeApp.tsx")

    # FileDropZone é reutilizado nas duas telas e cobre seleção + drag/drop.
    assert source.count("<FileDropZone") == 2
    for handler in ("onDragEnter", "onDragOver", "onDragLeave", "onDrop", "onChange"):
        assert handler in source
    assert "event.dataTransfer.files" in source
    assert "resolveDroppedFile(event.dataTransfer.files)" in source
    helper = (FRONTEND_SRC / "fileDrop.js").read_text(encoding="utf-8")
    assert "export function resolveDroppedFile" in helper
    assert "export function fileHasAllowedExtension" in helper
    assert 'accept=".doc,.docx"' in source
    assert 'CONVERTER_EXTENSIONS = [".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".html", ".htm"]' in source


def test_frontend_callbacks_are_connected_to_the_http_client() -> None:
    app_source = read_source("App.tsx")
    client_source = read_source("apiClient.ts")

    assert "onValidateUpload={validateFileApi}" in app_source
    assert "onStartReview={handleStartReview}" in app_source
    assert "onConvertFile={convertFileApi}" in app_source
    assert "onDownloadConverted={handleDownloadConverted}" in app_source
    assert '/api/validate' in client_source
    assert '/api/review' in client_source
    assert '/api/convert' in client_source


def test_backend_and_frontend_converter_format_contract_matches() -> None:
    api_source = (ROOT / "src" / "backend" / "api.py").read_text(encoding="utf-8")
    converter_source = (ROOT / "src" / "backend" / "convert.py").read_text(encoding="utf-8")
    frontend_source = read_source("RedigeApp.tsx")

    assert '"converterExtensions": list(CONVERTIBLE_EXTENSIONS)' in api_source
    assert "def convert_to_docx(" in converter_source
    for extension in (".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".html", ".htm"):
        assert extension in converter_source
        assert extension in frontend_source
