"""Catálogo temporário para os testes da A3 (A3 marcada como implementada)."""

from __future__ import annotations

import json
from pathlib import Path

CATALOG = {
    "versao": "teste",
    "status": "provisório",
    "regras": [
        {"id": rid, "nome": nome, "descricao": "", "fonte": "", "implementada": impl}
        for rid, nome, impl in [
            ("A1", "Numeração", True),
            ("A2", "Parágrafo único", True),
            ("A3", "RESOLVE: em parágrafo autônomo", True),
            ("A4", "Pontuação de enumerações", True),
            ("A5", "Datas", True),
            ("A6", "Nomes institucionais", True),
            ("A7", "Forma de incisos e alíneas", False),
            ("A8", "Formato físico", False),
        ]
    ],
}


def write_catalog(path: Path, a3_implemented: bool = True) -> Path:
    data = json.loads(json.dumps(CATALOG))
    for rule in data["regras"]:
        if rule["id"] == "A3":
            rule["implementada"] = a3_implemented
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path
