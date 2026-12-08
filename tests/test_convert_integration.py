from __future__ import annotations

import shutil
import subprocess
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient

from backend.api import app


SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")
pytestmark = pytest.mark.skipif(
    SOFFICE is None,
    reason="Teste de conversão real requer LibreOffice instalado.",
)


def _make_docx(path: Path) -> None:
    document = Document()
    document.add_paragraph("Art. 1. Texto para teste de conversão real.")
    document.save(path)


def test_real_doc_conversion_and_review(tmp_path: Path) -> None:
    """Executa a conversão real .doc -> .docx e a revisão pela API."""
    source_docx = tmp_path / "origem.docx"
    legacy_dir = tmp_path / "legacy"
    legacy_dir.mkdir()
    profile = tmp_path / "soffice-profile"
    _make_docx(source_docx)

    completed = subprocess.run(
        [
            SOFFICE or "soffice",
            "--headless",
            "--norestore",
            "--nolockcheck",
            "--nodefault",
            "--nologo",
            f"-env:UserInstallation={profile.as_uri()}",
            "--convert-to",
            "doc:MS Word 97",
            "--outdir",
            str(legacy_dir),
            str(source_docx),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    legacy_doc = legacy_dir / "origem.doc"
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert legacy_doc.is_file() and legacy_doc.stat().st_size > 0

    client = TestClient(app)
    response = client.post(
        "/api/review",
        data={"authorized": "A1,A2,A4,A5,A6"},
        files={
            "file": (
                legacy_doc.name,
                legacy_doc.read_bytes(),
                "application/msword",
            )
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "DONE"
    assert result["convertedFromDoc"] is True
    assert result["outputBase64"]
    assert result["outputName"] == "origem_revisada.docx"
    assert all(check["ok"] for check in result["verification"]["checks"])
