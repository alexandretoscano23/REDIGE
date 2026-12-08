"""Testes da regra A3 (RESOLVE: em parágrafo autônomo) e da integração com o motor."""

from __future__ import annotations

import base64
import dataclasses
import io
import zipfile

import pytest
from catalog_a3 import write_catalog
from docx_builder import build_docx, document_xml, p, para, run
from fastapi.testclient import TestClient
from lxml import etree

from backend import config
from backend.api import app
from backend.docx_xml import (
    DOC_PART,
    DocxError,
    parse_document,
    q,
    read_package,
    write_package,
)
from backend.engine import run_class_a
from backend.review import RunStatus, implemented_rules, start_review
from backend.review_service import execute_review, list_implemented_rules
from backend.rules_class_a import IMPLEMENTED, rule_a3
from backend.structure import read_structure
from backend.verify import verify


@pytest.fixture(autouse=True)
def catalogo_a3(tmp_path, monkeypatch):
    """Usa um catálogo temporário com a A3 implementada; vale só para este arquivo."""
    path = write_catalog(tmp_path / "class_a_catalog.json")
    monkeypatch.setattr(config, "CATALOG_PATH", path)
    return path


ALL = {"A1", "A2", "A3", "A4", "A5", "A6"}
WITHOUT_A3 = ALL - {"A3"}
RESOLVE_LINE = "RESOLVE: Art. 1º Fica instituído o procedimento de registro."


# ------------------------------------------------------------------ utilitários
def need(element: etree._Element | None) -> etree._Element:
    """Garante que o elemento existe (find() devolve None quando não acha)."""
    assert element is not None, "elemento esperado não encontrado no XML"
    return element


def child(parent: etree._Element, tag: str) -> etree._Element | None:
    return parent.find(q(tag))


def structure_of(docx: bytes):
    parts = read_package(docx)[1]
    return read_structure(parse_document(parts[DOC_PART]))


def texts(docx: bytes) -> list[str]:
    return [info.text for info in structure_of(docx).paras]


def body_paragraphs(docx: bytes) -> list[etree._Element]:
    root = parse_document(read_package(docx)[1][DOC_PART])
    return list(need(child(root, "body")).findall(q("p")))


def run_texts(par: etree._Element) -> list[str]:
    return [
        "".join(t.text or "" for t in r.findall(q("t"))) for r in par.findall(q("r"))
    ]


def repack(docx: bytes, transform) -> bytes:
    infos, parts = read_package(docx)
    new_xml = transform(parts[DOC_PART].decode("utf-8")).encode("utf-8")
    return write_package(infos, parts, new_xml)


def review(docx: bytes, authorized=ALL):
    result = run_class_a(docx, set(authorized))
    return result, verify(docx, result)


# ------------------------------------------------------------------ detecção
class TestDeteccao:
    def test_detecta_resolve_e_texto_normativo_no_mesmo_paragrafo(self):
        st = structure_of(build_docx(p(RESOLVE_LINE)))
        edits, skips = rule_a3(st)
        assert skips == []
        assert len(edits) == 1
        edit = edits[0]
        assert edit.rule == "A3"
        assert edit.split_at == len("RESOLVE: ")
        assert st.paras[0].text[edit.split_at :].startswith("Art. 1º")

    def test_detecta_com_espacos_e_nbsp_antes_do_resolve(self):
        st = structure_of(
            build_docx(p("  \u00a0RESOLVE:\u00a0 Art. 1º Fica instituído."))
        )
        edits, _ = rule_a3(st)
        assert len(edits) == 1
        assert st.paras[0].text[edits[0].split_at :] == "Art. 1º Fica instituído."

    @pytest.mark.parametrize(
        "texto",
        [
            "RESOLVE:",  # já autônomo
            "RESOLVE:   ",  # só espaços depois
            "RESOLVE:Art. 1º Fica instituído.",  # sem separador: não é o padrão tratado
            "resolve: Art. 1º Fica instituído.",  # minúsculas
            "O Conselho RESOLVE: Art. 1º Fica instituído.",  # não está no início
            "“RESOLVE: Art. 1º Fica instituído.”",  # trecho citado de outra norma
        ],
    )
    def test_nao_detecta_quando_nao_ha_ocorrencia_segura(self, texto):
        edits, _ = rule_a3(structure_of(build_docx(p(texto))))
        assert edits == []

    def test_nao_detecta_em_tabela(self):
        tabela = f"<w:tbl><w:tr><w:tc>{p(RESOLVE_LINE)}</w:tc></w:tr></w:tbl>"
        edits, _ = rule_a3(structure_of(build_docx(tabela)))
        assert edits == []

    def test_nao_detecta_em_paragrafo_com_numeracao_automatica(self):
        ppr = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'
        edits, _ = rule_a3(structure_of(build_docx(p(RESOLVE_LINE, ppr=ppr))))
        assert edits == []


# ------------------------------------------------------------------ separação
class TestSeparacao:
    def test_cria_dois_paragrafos_reais_no_xml(self):
        docx = build_docx(p("Preâmbulo."), p(RESOLVE_LINE), p("Art. 2º Vigência."))
        result, check = review(docx, {"A3"})

        assert check.ok, [(c.name, c.detail) for c in check.checks if not c.ok]
        assert texts(result.output) == [
            "Preâmbulo.",
            "RESOLVE:",
            "Art. 1º Fica instituído o procedimento de registro.",
            "Art. 2º Vigência.",
        ]
        # parágrafos de verdade (w:p), e não uma quebra de linha visual
        assert len(body_paragraphs(docx)) == 3
        assert len(body_paragraphs(result.output)) == 4
        xml = document_xml(result.output).decode()
        assert "<w:br" not in xml
        assert "\n" not in "".join(texts(result.output))

    def test_relatorio_registra_a_alteracao(self):
        result, _ = review(build_docx(p(RESOLVE_LINE)), {"A3"})
        assert [(c.rule, c.para) for c in result.changes] == [("A3", 0)]
        change = result.changes[0]
        assert change.before == RESOLVE_LINE
        assert change.after.split("\n") == [
            "RESOLVE:",
            "Art. 1º Fica instituído o procedimento de registro.",
        ]
        assert len(result.applied_splits) == 1
        assert result.pending == []

    def test_preserva_conteudo_sem_alterar_o_texto(self):
        original = RESOLVE_LINE
        result, _ = review(build_docx(p(original)), {"A3"})
        left, right = texts(result.output)
        assert f"{left} {right}" == original

    def test_remove_somente_os_espacos_separadores(self):
        result, check = review(build_docx(p("RESOLVE: \u00a0  Art. 1º Fica.")), {"A3"})
        assert check.ok
        assert texts(result.output) == ["RESOLVE:", "Art. 1º Fica."]

    def test_nao_introduz_texto_vermelho(self):
        result, _ = review(build_docx(p(RESOLVE_LINE)), {"A3"})
        assert "FF0000" not in document_xml(result.output).decode()

    def test_preserva_formatacao_de_paragrafo_e_de_trechos(self):
        ppr = '<w:pStyle w:val="Normal"/><w:jc w:val="both"/><w:spacing w:after="120"/>'
        par = para(
            run("RESOLVE:", "<w:b/>"),
            run(" "),
            run("Art. 1º ", "<w:i/>"),
            run("Fica instituído.", '<w:i/><w:u w:val="single"/>'),
            ppr=ppr,
        )
        docx = build_docx(par)
        result, check = review(docx, {"A3"})
        assert check.ok

        left, right = body_paragraphs(result.output)
        original_ppr = etree.tostring(need(child(body_paragraphs(docx)[0], "pPr")))
        assert etree.tostring(need(child(left, "pPr"))) == original_ppr
        assert etree.tostring(need(child(right, "pPr"))) == original_ppr

        assert "".join(run_texts(left)) == "RESOLVE:"
        assert child(need(child(need(child(left, "r")), "rPr")), "b") is not None

        right_runs = [r for r in right.findall(q("r"))]
        assert [run_texts(right)[i] for i in range(len(right_runs))] == [
            "Art. 1º ",
            "Fica instituído.",
        ]
        assert child(need(child(right_runs[0], "rPr")), "i") is not None
        assert child(need(child(right_runs[1], "rPr")), "u") is not None

    def test_divisao_no_meio_de_um_unico_trecho_preserva_formatacao(self):
        docx = build_docx(para(run(RESOLVE_LINE, '<w:b/><w:sz w:val="24"/>')))
        result, check = review(docx, {"A3"})
        assert check.ok
        left, right = body_paragraphs(result.output)
        for half in (left, right):
            rpr = [
                need(child(r, "rPr"))
                for r in half.findall(q("r"))
                if "".join(t.text or "" for t in r.findall(q("t")))
            ]
            assert rpr and all(
                child(x, "b") is not None and child(x, "sz") is not None for x in rpr
            )

    def test_novo_paragrafo_nao_repete_quebra_de_pagina_nem_id(self):
        ppr = '<w:pageBreakBefore/><w:jc w:val="both"/>'
        result, check = review(build_docx(p(RESOLVE_LINE, ppr=ppr)), {"A3"})
        assert check.ok
        left, right = body_paragraphs(result.output)
        assert child(need(child(left, "pPr")), "pageBreakBefore") is not None
        assert child(need(child(right, "pPr")), "pageBreakBefore") is None
        assert child(need(child(right, "pPr")), "jc") is not None

    def test_varias_ocorrencias_no_mesmo_documento(self):
        docx = build_docx(
            p("Preâmbulo."),
            p("RESOLVE: Art. 1º Um."),
            p("Art. 2º Dois."),
            p("RESOLVE: Art. 3º Três."),
        )
        result, check = review(docx, {"A3"})
        assert check.ok
        assert texts(result.output) == [
            "Preâmbulo.",
            "RESOLVE:",
            "Art. 1º Um.",
            "Art. 2º Dois.",
            "RESOLVE:",
            "Art. 3º Três.",
        ]
        assert len(result.applied_splits) == 2

    def test_demais_paragrafos_e_partes_do_pacote_ficam_identicos(self):
        docx = build_docx(
            p("Preâmbulo.", rpr="<w:b/>"),
            p(RESOLVE_LINE),
            p("Art. 2º Vigência.", ppr='<w:jc w:val="both"/>'),
            extra_parts={"word/media/logo.bin": b"\x00\x01\x02"},
        )
        result, _ = review(docx, {"A3"})
        before = [etree.tostring(x) for x in body_paragraphs(docx)]
        after = [etree.tostring(x) for x in body_paragraphs(result.output)]
        assert after[0] == before[0]
        assert after[-1] == before[-1]
        parts_a, parts_b = read_package(docx)[1], read_package(result.output)[1]
        assert {k: v for k, v in parts_a.items() if k != DOC_PART} == {
            k: v for k, v in parts_b.items() if k != DOC_PART
        }

    def test_combina_com_a5_e_a6_no_corpo_do_texto(self):
        docx = build_docx(
            p(
                "RESOLVE: Art. 1º Entra em vigor em 01 de março de 2026, conforme o consepe."
            )
        )
        result, check = review(docx)
        assert check.ok, [(c.name, c.detail) for c in check.checks if not c.ok]
        assert texts(result.output) == [
            "RESOLVE:",
            "Art. 1º Entra em vigor em 1º de março de 2026, conforme o CONSEPE.",
        ]
        assert sorted(c.rule for c in result.changes) == ["A3", "A5", "A6"]
        xml = document_xml(result.output).decode()
        assert (
            xml.count('w:val="FF0000"') == 2
        )  # só as correções textuais ficam em vermelho

    def test_segunda_passada_nao_encontra_nada_a_corrigir(self):
        docx = build_docx(p(RESOLVE_LINE), p("Art. 2º Vigência."))
        first, _ = review(docx)
        second, check = review(first.output)
        assert check.ok
        assert second.changes == [] and second.pending == []
        assert second.output == first.output


# ------------------------------------------------------------------ autorização
class TestAutorizacao:
    def test_sem_a3_autorizada_o_arquivo_nao_muda(self):
        docx = build_docx(p(RESOLVE_LINE))
        result, check = review(docx, WITHOUT_A3)
        assert check.ok
        assert result.output == docx
        assert result.changes == []
        assert [
            (x.rule, "Categoria não autorizada" in x.reason) for x in result.pending
        ] == [("A3", True)]

    def test_so_a3_autorizada_nao_aplica_outras_categorias(self):
        docx = build_docx(p("RESOLVE: Art. 1º Vigência em 01 de março de 2026."))
        result, check = review(docx, {"A3"})
        assert check.ok
        assert texts(result.output)[1] == "Art. 1º Vigência em 01 de março de 2026."
        assert [c.rule for c in result.changes] == ["A3"]
        assert [x.rule for x in result.pending] == ["A5"]

    def test_a3_autorizada_sozinha_com_outras_desligadas_e_a3_desligada_com_outras_ligadas(
        self,
    ):
        docx = build_docx(p("RESOLVE: Art. 1º Vigência em 01 de março de 2026."))
        result, check = review(docx, WITHOUT_A3)
        assert check.ok
        assert texts(result.output) == [
            "RESOLVE: Art. 1º Vigência em 1º de março de 2026."
        ]
        assert [c.rule for c in result.changes] == ["A5"]
        assert [x.rule for x in result.pending] == ["A3"]

    def test_review_service_sem_lista_usa_todas_as_implementadas_inclusive_a3(self):
        outcome = execute_review("minuta.docx", build_docx(p(RESOLVE_LINE)), None)
        assert outcome.status is RunStatus.DONE
        assert outcome.output is not None
        assert texts(outcome.output) == [
            "RESOLVE:",
            "Art. 1º Fica instituído o procedimento de registro.",
        ]

    def test_review_respeita_lista_de_categorias_autorizadas(self):
        docx = build_docx(p(RESOLVE_LINE))
        outcome = start_review("minuta.docx", docx, {"A1"})
        assert outcome.status is RunStatus.DONE
        assert outcome.output is None
        assert outcome.engine is not None
        assert [x.rule for x in outcome.engine.pending] == ["A3"]
        assert outcome.message == ""

    def test_catalogo_com_a3_nao_implementada_mantem_a_regra_desligada(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(
            config,
            "CATALOG_PATH",
            write_catalog(tmp_path / "c.json", a3_implemented=False),
        )
        assert "A3" not in {r.id for r in implemented_rules()}
        outcome = start_review("minuta.docx", build_docx(p(RESOLVE_LINE)), None)
        assert outcome.output is None
        assert "A3" in {r.id for r in outcome.rules_not_covered}

    def test_catalogo_registra_a3_como_implementada(self):
        assert "A3" in IMPLEMENTED
        assert "A3" in {r.id for r in implemented_rules()}
        entry = next(r for r in list_implemented_rules() if r["id"] == "A3")
        assert entry["implementada"] is True


# ------------------------------------------------------------------ documento correto
class TestDocumentoJaCorreto:
    def test_resolve_ja_autonomo_nao_altera_o_arquivo(self):
        docx = build_docx(p("RESOLVE:"), p("Art. 1º Fica instituído o procedimento."))
        result, check = review(docx)
        assert check.ok
        assert result.output == docx
        assert result.changes == [] and result.pending == []

    def test_fluxo_completo_informa_conformidade_e_nao_gera_arquivo(self):
        outcome = start_review(
            "minuta.docx", build_docx(p("RESOLVE:"), p("Art. 1º Fica instituído."))
        )
        assert outcome.status is RunStatus.DONE
        assert outcome.output is None
        assert outcome.message == "Esta minuta está de acordo"


# ------------------------------------------------------------------ verificador
class TestVerificador:
    DOC = build_docx(p("RESOLVE: Art. 1º O servidor não pode faltar; deve justificar."))

    def test_aprova_a_saida_correta(self):
        result, check = review(self.DOC, {"A3"})
        assert check.ok
        names = [c.name for c in check.checks]
        assert any("Quantidade de parágrafos" in n for n in names)
        assert all(c.ok for c in check.checks)

    def test_reprova_quando_a_divisao_nao_foi_feita_de_fato(self):
        result, _ = review(self.DOC, {"A3"})
        forged = dataclasses.replace(result, output=repack(self.DOC, lambda x: x + " "))
        assert not verify(self.DOC, forged).ok

    def test_reprova_texto_alterado_na_saida(self):
        result, _ = review(self.DOC, {"A3"})
        forged = dataclasses.replace(
            result,
            output=repack(result.output, lambda x: x.replace("O servidor", "O aluno")),
        )
        assert not verify(self.DOC, forged).ok

    def test_reprova_remocao_de_negacao(self):
        result, _ = review(self.DOC, {"A3"})
        forged = dataclasses.replace(
            result,
            output=repack(result.output, lambda x: x.replace("não pode", "pode")),
        )
        check = verify(self.DOC, forged)
        assert not check.ok
        assert any("Negações" in c.name and not c.ok for c in check.checks)

    def test_reprova_divisao_na_posicao_errada(self):
        result, _ = review(self.DOC, {"A3"})
        wrong = build_docx(
            p("RESOLVE: Art."), p("1º O servidor não pode faltar; deve justificar.")
        )
        forged = dataclasses.replace(
            result, output=repack(self.DOC, lambda _x: document_xml(wrong).decode())
        )
        assert not verify(self.DOC, forged).ok

    def test_reprova_quando_outra_parte_do_pacote_muda(self):
        docx = build_docx(p(RESOLVE_LINE), extra_parts={"word/header1.xml": b"<h/>"})
        result, _ = review(docx, {"A3"})
        infos, parts = read_package(result.output)
        parts["word/header1.xml"] = b"<h>alterado</h>"
        forged = dataclasses.replace(
            result, output=write_package(infos, parts, parts[DOC_PART])
        )
        assert not verify(docx, forged).ok


# ------------------------------------------------------------------ estruturas inseguras
class TestRecusasSeguras:
    def _assert_recusada(self, docx: bytes, expected_texts: list[str]):
        result, check = review(docx, {"A3"})
        assert check.ok, [(c.name, c.detail) for c in check.checks if not c.ok]
        assert result.applied_splits == []
        assert [x.rule for x in result.pending] == ["A3"]
        assert "Não aplicada" in result.pending[0].reason
        assert texts(result.output) == expected_texts
        return result

    def test_hyperlink_apos_o_resolve(self):
        par = para(
            run("RESOLVE: Art. 1º conforme "),
            '<w:hyperlink w:anchor="x">' + run("o anexo") + "</w:hyperlink>",
            run("."),
        )
        result = self._assert_recusada(
            build_docx(par), ["RESOLVE: Art. 1º conforme o anexo."]
        )
        assert result.output == build_docx(par)

    def test_recusa_nao_deixa_o_paragrafo_alterado_mesmo_com_outra_correcao_aplicada(
        self,
    ):
        """Regressão: a recusa da A3 ocorria depois de remover o espaço separador."""
        par = para(
            run("RESOLVE: Art. 1º conforme "),
            '<w:hyperlink w:anchor="x">' + run("o anexo") + "</w:hyperlink>",
            run("."),
        )
        docx = build_docx(par, p("Art. 2º Vigência em 01 de março de 2026."))
        result, check = review(docx)
        assert check.ok, [(c.name, c.detail) for c in check.checks if not c.ok]
        assert texts(result.output) == [
            "RESOLVE: Art. 1º conforme o anexo.",
            "Art. 2º Vigência em 1º de março de 2026.",
        ]
        assert [c.rule for c in result.changes] == ["A5"]
        assert [x.rule for x in result.pending] == ["A3"]

    def test_inicio_do_texto_normativo_dentro_de_hyperlink(self):
        par = para(
            run("RESOLVE: "),
            '<w:hyperlink w:anchor="x">' + run("Art. 1º Fica.") + "</w:hyperlink>",
        )
        self._assert_recusada(build_docx(par), ["RESOLVE: Art. 1º Fica."])

    def test_campo_do_word_apos_o_resolve(self):
        par = para(
            run("RESOLVE: Art. 1º página "),
            '<w:fldSimple w:instr="PAGE">' + run("1") + "</w:fldSimple>",
        )
        self._assert_recusada(build_docx(par), ["RESOLVE: Art. 1º página 1"])

    def test_separador_com_tabulacao(self):
        par = para(run("RESOLVE:"), "<w:r><w:tab/></w:r>", run("Art. 1º Fica."))
        self._assert_recusada(build_docx(par), ["RESOLVE:\tArt. 1º Fica."])

    def test_paragrafo_com_quebra_de_secao_nao_duplica_o_sectpr(self):
        ppr = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
        docx = build_docx(p("RESOLVE: Art. 1º Fica.", ppr=ppr))
        result = self._assert_recusada(docx, ["RESOLVE: Art. 1º Fica."])
        assert document_xml(result.output).decode().count("<w:sectPr") == 1

    def test_quebra_de_linha_no_texto_normativo_nao_e_tratada_como_divisao(self):
        par = para(
            run("RESOLVE: Art. 1º Fica."),
            "<w:r><w:br/></w:r>",
            run("Art. 2º Vigência."),
        )
        docx = build_docx(par)
        result, check = review(docx, {"A3"})
        assert check.ok
        assert result.output == docx and result.pending == []

    def test_documento_com_revisoes_rastreadas_continua_sendo_recusado(self):
        ins = (
            '<w:ins w:id="1" w:author="a" w:date="2026-01-01T00:00:00Z">'
            + run("x")
            + "</w:ins>"
        )
        with pytest.raises(DocxError):
            run_class_a(build_docx(para(ins, run(RESOLVE_LINE))), {"A3"})

    def test_categoria_desligada_no_texto_que_vira_paragrafo_aparece_como_pendencia(
        self,
    ):
        result, check = review(build_docx(p("RESOLVE: Art. 1 Um.")), {"A3"})
        assert check.ok
        assert [
            (x.rule, "Categoria não autorizada" in x.reason) for x in result.pending
        ] == [("A1", True)]

    def test_varias_divisoes_apontam_o_paragrafo_certo_na_pendencia(self):
        docx = build_docx(
            p("Preâmbulo."),
            p("RESOLVE: Art. 1º Um."),
            p("Art. 2º Dois."),
            p("RESOLVE: Art. 3 Três."),
        )
        result, check = review(docx)
        assert check.ok
        assert [(x.rule, x.location, x.snippet) for x in result.pending] == [
            ("A1", "Art. 3º", "Art. 3 Três.")
        ]

    def test_a1_no_texto_que_vira_paragrafo_vira_pendencia_e_a_saida_e_aceita(self):
        """Regressão: o verificador reprovava a saída inteira nesse caso."""
        docx = build_docx(p("RESOLVE: Art. 1 Fica instituído o procedimento."))
        result, check = review(docx)
        assert check.ok, [(c.name, c.detail) for c in check.checks if not c.ok]
        assert texts(result.output) == [
            "RESOLVE:",
            "Art. 1 Fica instituído o procedimento.",
        ]
        assert [(x.rule, x.location) for x in result.pending] == [("A1", "Art. 1º")]
        assert "reenvie" in result.pending[0].reason
        # Reenviando a minuta revisada, a A1 é aplicada.
        second, check2 = review(result.output)
        assert check2.ok
        assert texts(second.output) == [
            "RESOLVE:",
            "Art. 1º Fica instituído o procedimento.",
        ]


# ------------------------------------------------------------------ regressões A1, A2, A4, A5, A6
class TestRegressaoOutrasRegras:
    DOC = build_docx(
        p("Art. 9 Fica instituído o Programa."),
        p("Art. 10º Esta Resolução entra em vigor em 01 de março de 2026."),
        p("Art. 11. Compete ao consepe:"),
        p("I – analisar o processo."),
        p("II – emitir parecer;"),
        p("III – arquivar o processo;"),
        p("Art. 12. Texto."),
        p("§ 1º Único parágrafo."),
    )
    EXPECTED = [
        "Art. 9º Fica instituído o Programa.",
        "Art. 10. Esta Resolução entra em vigor em 1º de março de 2026.",
        "Art. 11. Compete ao CONSEPE:",
        "I – analisar o processo;",
        "II – emitir parecer;",
        "III – arquivar o processo.",
        "Art. 12. Texto.",
        "Parágrafo único. Único parágrafo.",
    ]

    def test_a1_a2_a4_a5_a6_continuam_com_o_mesmo_resultado(self):
        result, check = review(self.DOC, WITHOUT_A3)
        assert check.ok, [(c.name, c.detail) for c in check.checks if not c.ok]
        assert texts(result.output) == self.EXPECTED
        assert sorted({c.rule for c in result.changes}) == [
            "A1",
            "A2",
            "A4",
            "A5",
            "A6",
        ]
        assert result.pending == []

    def test_ligar_a3_nao_altera_documento_sem_resolve_colado(self):
        sem_a3, _ = review(self.DOC, WITHOUT_A3)
        com_a3, check = review(self.DOC, ALL)
        assert check.ok
        assert com_a3.output == sem_a3.output
        assert [(c.rule, c.para, c.before, c.after) for c in com_a3.changes] == [
            (c.rule, c.para, c.before, c.after) for c in sem_a3.changes
        ]

    def test_a3_nao_muda_regras_quando_resolve_esta_em_paragrafo_proprio(self):
        docx = build_docx(p("RESOLVE:"), *[x for x in [p("Art. 9 Fica instituído.")]])
        result, check = review(docx)
        assert check.ok
        assert texts(result.output) == ["RESOLVE:", "Art. 9º Fica instituído."]
        assert [c.rule for c in result.changes] == ["A1"]


# ------------------------------------------------------------------ fluxo completo e API
class TestIntegracao:
    def test_fluxo_de_revisao_entrega_o_docx_valido_e_verificado(self):
        docx = build_docx(p("Preâmbulo."), p(RESOLVE_LINE))
        outcome = start_review("C:\\minutas\\res55.docx", docx, {"A3"})
        assert outcome.status is RunStatus.DONE
        assert outcome.verification is not None and outcome.verification.ok
        assert outcome.output_name == "res55_revisada.docx"
        assert "A3" in {r.id for r in outcome.rules_covered}
        assert outcome.engine is not None
        assert outcome.output is not None
        assert [c.rule for c in outcome.engine.changes] == ["A3"]
        assert texts(outcome.output)[1:] == [
            "RESOLVE:",
            "Art. 1º Fica instituído o procedimento de registro.",
        ]
        with zipfile.ZipFile(io.BytesIO(outcome.output)) as z:
            assert z.testzip() is None

    def test_api_review_com_a3_autorizada(self):
        client = TestClient(app)
        docx = build_docx(p(RESOLVE_LINE))
        resp = client.post(
            "/api/review",
            files={"file": ("minuta.docx", docx, "application/octet-stream")},
            data={"authorized": "A3"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "DONE"
        assert [c["rule"] for c in body["engine"]["changes"]] == ["A3"]
        assert all(c["ok"] for c in body["verification"]["checks"])
        assert texts(base64.b64decode(body["outputBase64"])) == [
            "RESOLVE:",
            "Art. 1º Fica instituído o procedimento de registro.",
        ]

    def test_api_review_sem_a3_autorizada_so_aponta_pendencia(self):
        client = TestClient(app)
        resp = client.post(
            "/api/review",
            files={
                "file": (
                    "minuta.docx",
                    build_docx(p(RESOLVE_LINE)),
                    "application/octet-stream",
                )
            },
            data={"authorized": "A1,A2"},
        )
        body = resp.json()
        assert resp.status_code == 200
        assert body["outputBase64"] is None
        assert [x["rule"] for x in body["engine"]["pending"]] == ["A3"]

    def test_api_lista_a3_entre_as_regras_implementadas(self):
        rules = TestClient(app).get("/api/rules").json()["rules"]
        assert "A3" in {r["id"] for r in rules}
