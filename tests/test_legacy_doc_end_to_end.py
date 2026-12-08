from __future__ import annotations

import base64
import shutil
import subprocess
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient

from backend.api import app

SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")
client = TestClient(app)


def create_legacy_doc(tmp_path: Path) -> bytes:
    """Gera um .doc binário real usando LibreOffice, não um arquivo simulado."""
    source = tmp_path / "minuta.docx"
    output_dir = tmp_path / "legacy"
    output_dir.mkdir()

    document = Document()
    document.add_paragraph("Art. 1. Texto de teste para revisão automatizada.")
    document.save(source)

    result = subprocess.run(
        [
            SOFFICE or "soffice",
            "--headless",
            "--norestore",
            "--nolockcheck",
            "--nodefault",
            "--nologo",
            f"-env:UserInstallation={(tmp_path / 'profile').as_uri()}",
            "--convert-to",
            "doc:MS Word 97",
            "--outdir",
            str(output_dir),
            str(source),
        ],
        capture_output=True,
        timeout=60,
        check=False,
    )

    generated = output_dir / "minuta.doc"
    assert result.returncode == 0, result.stdout + result.stderr
    assert generated.is_file(), result.stdout + result.stderr
    return generated.read_bytes()


@pytest.mark.skipif(SOFFICE is None, reason="Teste real de .DOC requer LibreOffice.")
def test_real_doc_upload_convert_and_review(tmp_path: Path) -> None:
    legacy_doc = create_legacy_doc(tmp_path)

    conversion_response = client.post(
        "/api/convert",
        files={"file": ("minuta-antiga.doc", legacy_doc, "application/msword")},
    )
    assert conversion_response.status_code == 200, conversion_response.text
    conversion_payload = conversion_response.json()
    converted_bytes = base64.b64decode(conversion_payload["outputBase64"])
    assert conversion_payload["outputName"] == "minuta-antiga.docx"
    assert Document(BytesIO(converted_bytes)).paragraphs[0].text.startswith("Art. 1.")

    review_response = client.post(
        "/api/review",
        data={"authorized": "A1,A2,A4,A5,A6"},
        files={"file": ("minuta-antiga.doc", legacy_doc, "application/msword")},
    )
    assert review_response.status_code == 200, review_response.text
    review_payload = review_response.json()
    assert review_payload["status"] == "DONE", review_payload
    assert review_payload["convertedFromDoc"] is True
    assert review_payload["outputBase64"]
    reviewed_bytes = base64.b64decode(review_payload["outputBase64"])
    reviewed_document = Document(BytesIO(reviewed_bytes))
    reviewed_text = "\n".join(paragraph.text for paragraph in reviewed_document.paragraphs)
    assert "Art. 1º" in reviewed_text
    assert all(check["ok"] for check in review_payload["verification"]["checks"])
