"""Verificador independente.

Não reaproveita as decisões do motor: relê o arquivo de saída e confere se só
mudou o que as correções autorizadas permitem.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .docx_xml import DOC_PART, DocxError, parse_document, read_package
from .engine import EngineResult, plan
from .rules_class_a import IMPLEMENTED, Edit
from .structure import read_structure
from .validation import validate_upload

# Palavras cuja contagem não pode mudar:
# negações, verbos modais, conjunções e quantificadores.
_GUARD = re.compile(
    r"\b(não|nao|deve|devem|deverá|deverão|pode|podem|poderá|poderão|vedado|vedada|proibido|"
    r"e|ou|todos|todas|qualquer|nenhum|nenhuma|somente|apenas)\b",
    re.IGNORECASE,
)


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class Verification:
    checks: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks)


def _expected_text(text: str, edits: list[Edit]) -> str:
    """Aplica conceitualmente as substituições textuais esperadas."""

    textual_edits = [edit for edit in edits if edit.split_at is None]

    for edit in sorted(
        textual_edits,
        key=lambda item: (item.start, item.end),
        reverse=True,
    ):
        text = text[: edit.start] + edit.new + text[edit.end :]

    return text


def verify(
    original: bytes,
    result: EngineResult,
) -> Verification:
    """Verifica se o DOCX de saída contém somente alterações autorizadas."""

    verification = Verification()
    output = result.output

    # ---------------------------------------------------------
    # 1. Verifica se houve alguma alteração
    # ---------------------------------------------------------

    if not result.applied_edits and not result.applied_splits:
        verification.checks.append(
            Check(
                "Arquivo idêntico ao original (nenhuma correção aplicada)",
                output == original,
            )
        )
        return verification

    # ---------------------------------------------------------
    # 2. Verifica a integridade do pacote DOCX
    # ---------------------------------------------------------

    try:
        infos_original, parts_original = read_package(original)
        infos_output, parts_output = read_package(output)

    except DocxError as exc:
        return Verification(
            [
                Check(
                    "Arquivo de saída legível",
                    False,
                    str(exc),
                )
            ]
        )

    same_names = [info.filename for info in infos_original] == [
        info.filename for info in infos_output
    ]

    other_parts_equal = same_names and all(
        parts_original[name] == parts_output[name]
        for name in parts_original
        if name != DOC_PART
    )

    verification.checks.append(
        Check(
            "Demais partes do arquivo (estilos, cabeçalhos, imagens) idênticas",
            other_parts_equal,
        )
    )

    # ---------------------------------------------------------
    # 3. Lê a estrutura dos documentos original e corrigido
    # ---------------------------------------------------------

    try:
        structure_original = read_structure(parse_document(parts_original[DOC_PART]))

        structure_output = read_structure(parse_document(parts_output[DOC_PART]))

    except DocxError as exc:
        verification.checks.append(
            Check(
                "Conteúdo de saída legível",
                False,
                str(exc),
            )
        )
        return verification

    # ---------------------------------------------------------
    # 4. Agrupa as correções por parágrafo
    # ---------------------------------------------------------

    by_para: dict[int, list[Edit]] = {}

    for edit in result.applied_edits:
        by_para.setdefault(edit.para, []).append(edit)

    splits_by_para: dict[int, Edit] = {
        edit.para: edit for edit in result.applied_splits
    }

    # ---------------------------------------------------------
    # 5. Reconstrói a estrutura esperada, incluindo a A3
    # ---------------------------------------------------------

    expected_paragraphs: list[str] = []

    for index, original_para in enumerate(structure_original.paras):
        # Primeiro calcula as substituições textuais esperadas.
        expected = _expected_text(
            original_para.text,
            by_para.get(index, []),
        )

        # Procura uma divisão estrutural nesse parágrafo.
        split = splits_by_para.get(index)

        # Nenhuma divisão estrutural: mantém um único parágrafo.
        if split is None:
            expected_paragraphs.append(expected)
            continue

        # -----------------------------------------------------
        # 6. Verifica a posição de divisão da A3
        # -----------------------------------------------------

        split_at = split.split_at

        if split_at is None:
            verification.checks.append(
                Check(
                    "Posição da divisão estrutural",
                    False,
                    (f"A regra {split.rule} possui uma divisão sem posição split_at."),
                )
            )
            return verification

        # Calcula o deslocamento provocado pelas correções
        # textuais aplicadas antes da posição de divisão.
        adjusted_at = split_at + sum(
            len(edit.new) - (edit.end - edit.start)
            for edit in by_para.get(index, [])
            if (edit.split_at is None and edit.start < split_at)
        )

        # Impede que uma posição inválida cause cortes indevidos.
        if not 0 <= adjusted_at <= len(expected):
            verification.checks.append(
                Check(
                    "Posição da divisão estrutural",
                    False,
                    (
                        f"Posição calculada inválida para a regra "
                        f"{split.rule}: {adjusted_at}."
                    ),
                )
            )
            return verification

        # Reconstrói os dois parágrafos esperados.
        left = expected[:adjusted_at].rstrip(" \t\u00a0")
        right = expected[adjusted_at:].lstrip(" \t\u00a0")

        expected_paragraphs.extend((left, right))

    # ---------------------------------------------------------
    # 7. Confere a quantidade de parágrafos
    # ---------------------------------------------------------

    count_ok = len(expected_paragraphs) == len(structure_output.paras)

    verification.checks.append(
        Check(
            "Quantidade de parágrafos corresponde às divisões autorizadas",
            count_ok,
            (
                f"{len(structure_original.paras)} antes; "
                f"{len(expected_paragraphs)} esperados; "
                f"{len(structure_output.paras)} depois"
            ),
        )
    )

    if not count_ok:
        return verification

    # ---------------------------------------------------------
    # 8. Confere o conteúdo integral dos parágrafos
    # ---------------------------------------------------------

    actual_paragraphs = [paragraph.text for paragraph in structure_output.paras]

    text_ok = expected_paragraphs == actual_paragraphs

    detail_text = (
        ""
        if text_ok
        else ("A sequência de textos dos parágrafos foi alterada inesperadamente.")
    )

    verification.checks.append(
        Check(
            "Texto de saída = texto original + correções autorizadas",
            text_ok,
            detail_text,
        )
    )

    # ---------------------------------------------------------
    # 9. Proteção de palavras e conteúdo normativo
    # ---------------------------------------------------------

    original_guard = sorted(
        match.lower()
        for paragraph in structure_original.paras
        for match in _GUARD.findall(paragraph.text)
    )

    output_guard = sorted(
        match.lower()
        for paragraph in structure_output.paras
        for match in _GUARD.findall(paragraph.text)
    )

    words_ok = original_guard == output_guard

    detail_words = "" if words_ok else "Uma palavra protegida foi alterada ou removida."

    verification.checks.append(
        Check(
            "Negações, verbos modais, conjunções e quantificadores intactos",
            words_ok,
            detail_words,
        )
    )

    # ---------------------------------------------------------
    # 10. Executa novamente as regras autorizadas
    # ---------------------------------------------------------

    authorized_rules = [
        rule for rule in sorted(IMPLEMENTED) if rule in result.authorized
    ]

    remaining_edits, _ = plan(
        structure_output,
        authorized_rules,
    )

    verification.checks.append(
        Check(
            "Nova análise do arquivo de saída não encontra correções pendentes",
            len(remaining_edits) == result.unapplied,
            (f"{len(remaining_edits)} encontradas, {result.unapplied} esperadas"),
        )
    )

    # ---------------------------------------------------------
    # 11. Valida o DOCX final
    # ---------------------------------------------------------

    validation = validate_upload(
        "saida.docx",
        output,
    )

    verification.checks.append(
        Check(
            "Arquivo de saída é um .docx válido",
            validation.ok,
            "" if validation.ok else validation.message,
        )
    )

    return verification
