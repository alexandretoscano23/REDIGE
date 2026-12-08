"""API HTTP FastAPI do REDIGE."""

from __future__ import annotations

import base64
from pathlib import PurePosixPath

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .convert import CONVERTIBLE_EXTENSIONS, ConversionError, convert_to_docx
from .review import RunStatus
from .review_service import execute_review, list_implemented_rules, validate_document
from .validation import validate_upload

app = FastAPI(title="REDIGE API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/config")
def get_config() -> dict[str, object]:
    return {
        "appName": config.APP_NAME,
        "appSubtitle": config.APP_SUBTITLE,
        "profileLabel": config.PROFILE_LABEL,
        "maxUploadMb": config.MAX_UPLOAD_MB,
        "allowedExtensions": list(config.ALLOWED_EXTENSIONS),
        "converterExtensions": list(CONVERTIBLE_EXTENSIONS),
    }


@app.get("/api/rules")
def get_rules() -> dict[str, object]:
    return {"rules": list_implemented_rules()}


@app.post("/api/validate")
async def post_validate(file: UploadFile | None = File(default=None)) -> dict[str, object]:
    filename = file.filename if file else None
    data = await file.read(config.MAX_UPLOAD_MB * 1024 * 1024 + 1) if file else None
    result = validate_document(filename, data)
    return {
        "ok": result["ok"],
        "code": result["code"],
        "message": result["message"],
        "filename": result["filename"],
        "sizeBytes": result["size_bytes"],
        "kind": result["kind"],
    }


@app.post("/api/convert")
async def post_convert(file: UploadFile = File(...)) -> dict[str, object]:
    # Lê no máximo 1 byte além do limite para não carregar uploads ilimitados na memória.
    data = await file.read(config.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"O arquivo excede o limite de {config.MAX_UPLOAD_MB} MB.",
        )

    try:
        docx_bytes, source_validation, message = convert_to_docx(file.filename, data)
    except ConversionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    stem = PurePosixPath((source_validation.filename or file.filename or "documento").replace("\\", "/")).stem or "documento"
    source_format = PurePosixPath(source_validation.filename or file.filename or "").suffix.lower().lstrip(".")
    return {
        "ok": True,
        "outputName": f"{stem}.docx",
        "sizeBytes": len(docx_bytes),
        "outputBase64": base64.b64encode(docx_bytes).decode("ascii"),
        "sourceFormat": source_format,
        "alreadyDocx": source_format == "docx",
        "message": message,
    }


@app.post("/api/review")
async def post_review(
    file: UploadFile = File(...),
    authorized: str = Form(default=""),
) -> dict[str, object]:
    data = await file.read(config.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    authorized_ids = [
        item.strip() for item in authorized.split(",") if item.strip()
    ] or None
    outcome = execute_review(file.filename, data, authorized_ids)

    if outcome.status is RunStatus.REJECTED:
        raise HTTPException(status_code=422, detail=outcome.message)

    engine = outcome.engine
    return {
        "status": "DONE" if outcome.status is RunStatus.DONE else "ERROR",
        "message": outcome.message,
        "outputName": outcome.output_name,
        "outputBase64": (
            base64.b64encode(outcome.output).decode("ascii") if outcome.output else None
        ),
        "convertedFromDoc": outcome.converted_from_doc,
        "validation": (
            {
                "ok": outcome.validation.ok,
                "message": outcome.validation.message,
                "filename": outcome.validation.filename,
                "sizeBytes": outcome.validation.size_bytes,
            }
            if outcome.validation
            else None
        ),
        "verification": (
            {
                "checks": [
                    {"name": c.name, "ok": c.ok, "detail": c.detail}
                    for c in outcome.verification.checks
                ]
            }
            if outcome.verification
            else None
        ),
        "engine": (
            {
                "changes": [
                    {
                        "rule": ch.rule,
                        "location": ch.location,
                        "detail": ch.detail,
                        "before": ch.before,
                        "after": ch.after,
                    }
                    for ch in engine.changes
                ],
                "pending": [
                    {
                        "rule": p.rule,
                        "location": p.location,
                        "reason": p.reason,
                        "snippet": p.snippet,
                    }
                    for p in engine.pending
                ],
                "paragraphs": engine.paragraphs,
            }
            if engine
            else None
        ),
        "rulesCovered": [{"id": r.id, "nome": r.nome} for r in outcome.rules_covered],
        "rulesNotCovered": [
            {"id": r.id, "nome": r.nome} for r in outcome.rules_not_covered
        ],
        "catalogVersion": outcome.catalog_version,
        "catalogStatus": outcome.catalog_status,
    }
