from __future__ import annotations

from io import BytesIO

from docx import Document

from backend.docx_xml import DOC_PART, parse_document, read_package
from backend.structure import read_structure


def make_docx_with_annex() -> bytes:
    document = Document()
    document.add_paragraph("Art. 72. O artigo termina antes dos anexos.")
    document.add_paragraph("ANEXO II DA RESOLUÇÃO Nº 55/2026")
    document.add_paragraph("I — COMPONENTES CURRICULARES INTEGRANTES DA ESTRUTURA ACADÊMICA")
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_annex_heading_is_not_misclassified_as_an_inciso_of_previous_article() -> None:
    docx_bytes = make_docx_with_annex()
    _infos, parts = read_package(docx_bytes)
    structure = read_structure(parse_document(parts[DOC_PART]))

    by_text = {paragraph.text: paragraph for paragraph in structure.paras}
    assert by_text["ANEXO II DA RESOLUÇÃO Nº 55/2026"].kind == "divisao"
    assert by_text["I — COMPONENTES CURRICULARES INTEGRANTES DA ESTRUTURA ACADÊMICA"].kind != "inciso"
    assert by_text["Art. 72. O artigo termina antes dos anexos."].kind == "artigo"
