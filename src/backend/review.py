"""Revisão restrita à Classe A (somente por programação, sem IA).

Fluxo: validar o arquivo, converter .doc para .docx quando for o caso,
aplicar as regras autorizadas, passar pelo verificador independente e
só então entregar a minuta revisada.

Se qualquer etapa falhar, nada é entregue.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import PurePosixPath
from typing import TypedDict

from . import config
from .convert import ConversionError, doc_to_docx
from .docx_xml import DocxError
from .engine import EngineResult, run_class_a
from .rules_class_a import IMPLEMENTED, RuleMeta, load_catalog
from .validation import ValidationResult, validate_upload
from .verify import Verification, verify


class RunStatus(str, Enum):
    REJECTED = "rejected"
    FAILED = "failed"
    DONE = "done"


@dataclass
class ReviewResult:
    profile: str
    status: RunStatus
    validation: ValidationResult
    message: str = ""
    converted_from_doc: bool = False
    engine: EngineResult | None = None
    verification: Verification | None = None
    output: bytes | None = None
    output_name: str = ""
    catalog_version: str = ""
    catalog_status: str = ""
    rules_covered: list[RuleMeta] = field(default_factory=list)
    rules_not_covered: list[RuleMeta] = field(default_factory=list)


class ReviewMetadata(TypedDict):
    """Metadados comuns utilizados na construção do resultado."""

    profile: str
    validation: ValidationResult
    rules_covered: list[RuleMeta]
    rules_not_covered: list[RuleMeta]
    catalog_version: str
    catalog_status: str


def implemented_rules() -> list[RuleMeta]:
    """Retorna as regras implementadas e disponíveis para autorização."""

    _, rules = load_catalog()

    return [rule for rule in rules if rule.implementada and rule.id in IMPLEMENTED]


def _output_name(filename: str) -> str:
    """Gera o nome do documento revisado."""

    stem = PurePosixPath(filename.replace("\\", "/")).stem or "minuta"

    return f"{stem}_revisada.docx"


def start_review(
    filename: str | None,
    data: bytes | None,
    authorized: set[str] | None = None,
) -> ReviewResult:
    """Valida a entrada e executa a revisão da Classe A."""

    # ---------------------------------------------------------
    # 1. Validação do arquivo recebido
    # ---------------------------------------------------------

    validation = validate_upload(filename, data)

    # O resultado da validação não garante, por si só,
    # que data seja necessariamente bytes.
    if data is None or not validation.ok:
        message = (
            validation.message
            if not validation.ok
            else "Nenhum arquivo foi recebido para revisão."
        )

        return ReviewResult(
            profile=config.PROFILE_LABEL,
            status=RunStatus.REJECTED,
            validation=validation,
            message=message,
        )

    # A partir deste ponto, data é necessariamente bytes.
    docx_bytes: bytes = data

    # ---------------------------------------------------------
    # 2. Carregamento do catálogo de regras
    # ---------------------------------------------------------

    try:
        catalog, rules = load_catalog()

    except (OSError, ValueError, KeyError):
        return ReviewResult(
            profile=config.PROFILE_LABEL,
            status=RunStatus.FAILED,
            validation=validation,
            message=("Catálogo de regras da Classe A não encontrado ou ilegível."),
        )

    covered = [rule for rule in rules if rule.implementada and rule.id in IMPLEMENTED]

    not_covered = [
        rule for rule in rules if not (rule.implementada and rule.id in IMPLEMENTED)
    ]

    # TypedDict preserva os tipos individuais de cada propriedade.
    base: ReviewMetadata = {
        "profile": config.PROFILE_LABEL,
        "validation": validation,
        "rules_covered": covered,
        "rules_not_covered": not_covered,
        "catalog_version": catalog.get("versao", ""),
        "catalog_status": catalog.get("status", ""),
    }

    # ---------------------------------------------------------
    # 3. Determinação das regras autorizadas
    # ---------------------------------------------------------

    implemented_ids = {rule.id for rule in covered}

    allowed = (
        implemented_ids if authorized is None else set(authorized) & implemented_ids
    )

    # ---------------------------------------------------------
    # 4. Conversão de DOC para DOCX, quando necessário
    # ---------------------------------------------------------

    converted = False

    try:
        if validation.kind == "doc":
            docx_bytes = doc_to_docx(docx_bytes)
            converted = True

            check = validate_upload(
                "convertido.docx",
                docx_bytes,
            )

            if not check.ok:
                return ReviewResult(
                    status=RunStatus.FAILED,
                    converted_from_doc=True,
                    message=(
                        "A conversão do .doc gerou um arquivo inválido. "
                        f"{check.message}"
                    ),
                    **base,
                )

        # -----------------------------------------------------
        # 5. Execução do motor da Classe A
        # -----------------------------------------------------

        engine = run_class_a(
            docx_bytes,
            allowed,
        )

    except (ConversionError, DocxError) as exc:
        return ReviewResult(
            status=RunStatus.FAILED,
            message=str(exc),
            converted_from_doc=converted,
            **base,
        )

    # ---------------------------------------------------------
    # 6. Verificação independente do documento
    # ---------------------------------------------------------

    verification = verify(
        docx_bytes,
        engine,
    )

    if not verification.ok:
        return ReviewResult(
            status=RunStatus.FAILED,
            converted_from_doc=converted,
            engine=engine,
            verification=verification,
            message=(
                "A verificação do arquivo de saída falhou. "
                "Nada foi entregue para evitar uma alteração indevida."
            ),
            **base,
        )

    # ---------------------------------------------------------
    # 7. Determinação do arquivo de saída
    # ---------------------------------------------------------

    output = (
        engine.output
        if (engine.applied_edits or engine.applied_splits or converted)
        else None
    )

    # ---------------------------------------------------------
    # 8. Mensagem de resultado
    # ---------------------------------------------------------

    no_change_message = ""

    if not engine.changes and not engine.pending:
        if allowed == implemented_ids:
            no_change_message = "Esta minuta está de acordo"

    # ---------------------------------------------------------
    # 9. Retorno do resultado da revisão
    # ---------------------------------------------------------

    return ReviewResult(
        status=RunStatus.DONE,
        converted_from_doc=converted,
        engine=engine,
        verification=verification,
        message=no_change_message,
        output=output,
        output_name=_output_name(validation.filename or filename or ""),
        **base,
    )
