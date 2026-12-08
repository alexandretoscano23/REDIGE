"""Camada de serviço pura para expor as operações do REDIGE à API."""

from __future__ import annotations

from .review import ReviewResult, RunStatus, implemented_rules, start_review
from .validation import ValidationResult, format_size, validate_upload


def validate_document(
    filename: str | None,
    data: bytes | None,
) -> dict[str, object]:
    check: ValidationResult = validate_upload(filename, data)
    return {
        "ok": check.ok,
        "code": check.code,
        "message": check.message,
        "filename": check.filename,
        "size_bytes": check.size_bytes,
        "size_formatted": format_size(check.size_bytes) if check.size_bytes else "",
        "kind": check.kind,
    }


def list_implemented_rules() -> list[dict[str, object]]:
    return [
        {
            "id": rule.id,
            "nome": rule.nome,
            "descricao": rule.descricao,
            "fonte": rule.fonte,
            "implementada": rule.implementada,
        }
        for rule in implemented_rules()
    ]


def execute_review(
    filename: str | None,
    data: bytes | None,
    authorized_ids: set[str] | list[str] | tuple[str, ...] | None = None,
) -> ReviewResult:
    if authorized_ids is None:
        authorized = {rule.id for rule in implemented_rules()}
    else:
        authorized = set(authorized_ids)
    return start_review(filename, data, authorized)


__all__ = [
    "RunStatus",
    "ReviewResult",
    "validate_document",
    "list_implemented_rules",
    "execute_review",
]
