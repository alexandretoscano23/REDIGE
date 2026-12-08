from __future__ import annotations

import importlib.util
import shutil
from io import BytesIO

import pytest
from docx import Document

from backend.convert import ConversionError, convert_to_docx

SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")


def extract_docx_text(data: bytes) -> str:
    document = Document(BytesIO(data))
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


@pytest.mark.parametrize(
    ("filename", "data", "expected"),
    [
        ("texto.txt", "Art. 1. Texto vindo de TXT.".encode("utf-8"), "Texto vindo de TXT"),
        ("texto.rtf", b"{\\rtf1\\ansi Art. 1. Texto vindo de RTF.}", "Texto vindo de RTF"),
        (
            "texto.html",
            b"<!doctype html><html><body><p>Texto vindo de HTML.</p></body></html>",
            "Texto vindo de HTML",
        ),
    ],
)
@pytest.mark.skipif(SOFFICE is None, reason="Teste de formatos de escritório requer LibreOffice.")
def test_libreoffice_document_formats_convert_to_docx(filename: str, data: bytes, expected: str) -> None:
    output, validation, message = convert_to_docx(filename, data)

    assert validation.ok is True
    assert output.startswith(b"PK")
    assert expected in extract_docx_text(output)
    assert "convertido para DOCX" in message


def test_docx_input_is_validated_and_returned_unchanged() -> None:
    document = Document()
    document.add_paragraph("Documento já em DOCX.")
    buffer = BytesIO()
    document.save(buffer)
    source = buffer.getvalue()

    output, validation, message = convert_to_docx("origem.docx", source)

    assert validation.ok is True
    assert output == source
    assert "já estava em DOCX" in message


def test_pdf_conversion_requires_pdf_magic_bytes() -> None:
    with pytest.raises(ConversionError, match="PDF válido"):
        convert_to_docx("falso.pdf", b"conteudo que nao e PDF")


@pytest.mark.skipif(
    SOFFICE is None or importlib.util.find_spec("pdf2docx") is None or importlib.util.find_spec("fitz") is None,
    reason="Conversão real de PDF requer pdf2docx, PyMuPDF e suas dependências instaladas.",
)
def test_real_pdf_conversion_to_docx() -> None:
    import fitz

    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Texto extraído de um PDF para DOCX.")
    pdf_bytes = pdf.tobytes()
    pdf.close()

    output, validation, message = convert_to_docx("origem.pdf", pdf_bytes)

    assert validation.ok is True
    assert output.startswith(b"PK")
    assert "Texto extraído" in extract_docx_text(output)
    assert "PDF convertido" in message


def test_pdf_converter_dependency_error_is_actionable(monkeypatch) -> None:
    import backend.convert as convert_module

    if importlib.util.find_spec("pdf2docx") is not None:
        pytest.skip("A dependência pdf2docx está instalada neste ambiente.")

    with pytest.raises(ConversionError, match="requirements.txt"):
        convert_to_docx("origem.pdf", b"%PDF-1.7\ntexto de teste")


@pytest.mark.skipif(SOFFICE is None, reason="Teste de conversão ODT requer LibreOffice.")
def test_real_odt_conversion_to_docx(tmp_path) -> None:
    import subprocess

    source_docx = tmp_path / "origem.docx"
    source_document = Document()
    source_document.add_paragraph("Texto vindo de ODT.")
    source_document.save(source_docx)
    odt_dir = tmp_path / "odt"
    odt_dir.mkdir()

    generated = subprocess.run(
        [
            SOFFICE or "soffice",
            "--headless",
            "--norestore",
            "--nolockcheck",
            "--nodefault",
            "--nologo",
            f"-env:UserInstallation={(tmp_path / 'odt-profile').as_uri()}",
            "--convert-to",
            "odt",
            "--outdir",
            str(odt_dir),
            str(source_docx),
        ],
        capture_output=True,
        timeout=60,
        check=False,
    )
    odt_file = odt_dir / "origem.odt"
    assert generated.returncode == 0, generated.stdout + generated.stderr
    assert odt_file.is_file()

    output, validation, message = convert_to_docx("origem.odt", odt_file.read_bytes())

    assert validation.ok is True
    assert "Texto vindo de ODT" in extract_docx_text(output)
    assert "convertido para DOCX" in message
