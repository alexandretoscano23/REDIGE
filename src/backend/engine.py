"""Motor da Classe A.

Fluxo: ler o pacote .docx, planejar as correções com as regras, aplicar só as
categorias autorizadas (em vermelho), regravar apenas ``word/document.xml`` e
entregar o resultado para o verificador independente.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .docx_xml import (
    DOC_PART,
    DocxError,
    apply_edit,
    has_tracked_changes,
    parse_document,
    read_package,
    serialize,
    split_paragraph,
    write_package,
)
from .rules_class_a import IMPLEMENTED, Edit, Skip
from .structure import Structure, read_structure

_THOUSANDS = re.compile(r"(?<=\d)\.(?=\d{3}\b)")


@dataclass(frozen=True)
class Change:
    rule: str
    para: int
    location: str
    detail: str
    before: str
    after: str


@dataclass(frozen=True)
class Pending:
    """Ponto reconhecido, mas não corrigido (motivo informado)."""

    rule: str
    location: str
    reason: str
    snippet: str


@dataclass
class EngineResult:
    output: bytes
    changes: list[Change] = field(default_factory=list)
    pending: list[Pending] = field(default_factory=list)
    applied_edits: list[Edit] = field(default_factory=list)
    applied_splits: list[Edit] = field(default_factory=list)
    authorized: tuple[str, ...] = ()
    rules_run: tuple[str, ...] = ()
    auto_numbered: int = 0
    quoted: int = 0
    paragraphs: int = 0
    unapplied: int = 0


def _ints(s: str) -> list[int]:
    return sorted(int(x) for x in re.findall(r"\d+", _THOUSANDS.sub("", s)))


def plan(
    structure: Structure,
    rules: list[str],
) -> tuple[list[Edit], list[Skip]]:
    """Executa as regras solicitadas e reúne correções e pendências."""

    edits: list[Edit] = []
    skips: list[Skip] = []

    for rid in rules:
        fn = IMPLEMENTED[rid]
        rule_edits, rule_skips = fn(structure)

        edits.extend(rule_edits)
        skips.extend(rule_skips)

    return edits, skips


def _context_all(
    text: str,
    edit: Edit,
    group: list[Edit],
) -> tuple[str, str]:
    """Mostra o contexto antes e depois de todas as correções do parágrafo."""

    new_text = text

    for e in sorted(
        group,
        key=lambda x: (x.start, x.end),
        reverse=True,
    ):
        new_text = new_text[: e.start] + e.new + new_text[e.end :]

    shift = sum(len(e.new) - (e.end - e.start) for e in group if e.start < edit.start)

    a_old = max(0, edit.start - 28)
    b_old = min(len(text), edit.end + 28)

    a_new = max(0, edit.start + shift - 28)
    b_new = min(
        len(new_text),
        edit.start + shift + len(edit.new) + 28,
    )

    pre_o = "…" if a_old > 0 else ""
    post_o = "…" if b_old < len(text) else ""

    pre_n = "…" if a_new > 0 else ""
    post_n = "…" if b_new < len(new_text) else ""

    before = (f"{pre_o}{text[a_old:b_old]}{post_o}").replace("\n", " ")

    after = (f"{pre_n}{new_text[a_new:b_new]}{post_n}").replace("\n", " ")

    return before, after


def _context(
    text: str,
    start: int,
    end: int,
    new: str,
) -> tuple[str, str]:
    """Gera o contexto de uma substituição textual."""

    a = max(0, start - 28)
    b = min(len(text), end + 28)

    before = text[a:b]
    after = text[a:start] + new + text[end:b]

    pre = "…" if a > 0 else ""
    post = "…" if b < len(text) else ""

    return (
        f"{pre}{before}{post}".replace("\n", " "),
        f"{pre}{after}{post}".replace("\n", " "),
    )


def _value_guard(edit: Edit, old: str) -> str | None:
    """Impede que uma regra altere valores numéricos."""

    if edit.rule == "A2":
        return (
            None if _ints(old) == [1] else "A2 só pode trocar o parágrafo de número 1."
        )

    if _ints(old) != _ints(edit.new):
        return "A correção alteraria um número."

    return None


def run_class_a(
    docx_bytes: bytes,
    authorized: set[str],
) -> EngineResult:
    """Executa a revisão da Classe A e produz o DOCX corrigido."""

    # ---------------------------------------------------------
    # 1. Leitura e preparação do documento
    # ---------------------------------------------------------

    infos, parts = read_package(docx_bytes)

    root = parse_document(parts[DOC_PART])

    if has_tracked_changes(root):
        raise DocxError(
            "O documento tem alterações rastreadas pendentes. "
            "Aceite ou rejeite as revisões no Word e envie de novo."
        )

    structure = read_structure(root)

    rules = sorted(IMPLEMENTED)

    edits, skips = plan(structure, rules)

    result = EngineResult(
        output=b"",
        authorized=tuple(sorted(authorized)),
        rules_run=tuple(rules),
        auto_numbered=structure.auto_numbered,
        quoted=structure.quoted,
        paragraphs=len(structure.paras),
    )

    # ---------------------------------------------------------
    # 2. Registro das pendências identificadas pelas regras
    # ---------------------------------------------------------

    for skip in skips:
        result.pending.append(
            Pending(
                skip.rule,
                skip.location,
                skip.reason,
                skip.snippet,
            )
        )

    # A2 é mais específica que A1.
    # Se ambas alteram o mesmo cabeçalho, prevalece A2.

    a2_paras = {e.para for e in edits if e.rule == "A2" and "A2" in authorized}

    selected: list[Edit] = []

    # ---------------------------------------------------------
    # 3. Seleção das correções autorizadas
    # ---------------------------------------------------------

    for edit in edits:
        text = structure.paras[edit.para].text
        split_at = edit.split_at

        old = text[edit.start : edit.end]

        # Categoria não autorizada.
        if edit.rule not in authorized:
            if split_at is not None:
                before = text
                after = (
                    text[:split_at].rstrip(" \t\u00a0")
                    + "\n"
                    + text[split_at:].lstrip(" \t\u00a0")
                )
            else:
                before, after = _context(
                    text,
                    edit.start,
                    edit.end,
                    edit.new,
                )

            result.pending.append(
                Pending(
                    edit.rule,
                    edit.location,
                    ("Categoria não autorizada nesta revisão. " + edit.detail),
                    f"{before}  →  {after}",
                )
            )

            continue

        # Evita conflito entre A1 e A2.
        if edit.rule == "A1" and edit.para in a2_paras:
            continue

        # Correções estruturais não passam pelo value_guard.
        problem = None if split_at is not None else _value_guard(edit, old)

        if problem:
            result.unapplied += 1

            result.pending.append(
                Pending(
                    edit.rule,
                    edit.location,
                    problem,
                    text[:70],
                )
            )

            continue

        selected.append(edit)

    # ---------------------------------------------------------
    # 4. Aplicação das substituições textuais
    # ---------------------------------------------------------

    text_selected = [edit for edit in selected if edit.split_at is None]

    by_para: dict[int, list[Edit]] = {}

    for edit in text_selected:
        by_para.setdefault(edit.para, []).append(edit)

    for pidx, plist in by_para.items():
        # Executa da direita para a esquerda para preservar
        # os índices originais dos trechos do parágrafo.

        plist.sort(
            key=lambda x: (x.start, x.end),
            reverse=True,
        )

        paragraph = structure.paras[pidx]
        original_text = paragraph.text

        done: list[Edit] = []

        for edit in plist:
            reason = apply_edit(
                paragraph.pt.el,
                edit.start,
                edit.end,
                edit.new,
            )

            if reason:
                result.unapplied += 1

                result.pending.append(
                    Pending(
                        edit.rule,
                        edit.location,
                        f"Não aplicada: {reason}.",
                        original_text[:70],
                    )
                )

                continue

            done.append(edit)

        # Registra somente as correções efetivamente aplicadas.
        for edit in done:
            before, after = _context_all(
                original_text,
                edit,
                done,
            )

            result.changes.append(
                Change(
                    edit.rule,
                    pidx,
                    edit.location,
                    edit.detail,
                    before,
                    after,
                )
            )

            result.applied_edits.append(edit)

    # ---------------------------------------------------------
    # 5. Aplicação das divisões estruturais (A3)
    # ---------------------------------------------------------

    selected_splits = [edit for edit in selected if edit.split_at is not None]

    # Executa os parágrafos de trás para frente para evitar
    # interferência nos índices estruturais anteriores.

    for edit in sorted(
        selected_splits,
        key=lambda item: item.para,
        reverse=True,
    ):
        # Guarda local com verificação explícita para o Pylance.
        split_at = edit.split_at

        if split_at is None:
            result.unapplied += 1

            result.pending.append(
                Pending(
                    edit.rule,
                    edit.location,
                    ("Não aplicada: posição de divisão não foi informada."),
                    structure.paras[edit.para].text[:70],
                )
            )

            continue

        paragraph = structure.paras[edit.para]
        paragraph_element = paragraph.pt.el
        original_text = paragraph.text

        # Considera apenas substituições textuais que foram
        # realmente aplicadas antes da posição de divisão.
        related_edits = [
            applied
            for applied in result.applied_edits
            if (applied.para == edit.para and applied.start < split_at)
        ]

        adjusted_at = split_at + sum(
            len(applied.new) - (applied.end - applied.start)
            for applied in related_edits
        )

        # Cria um novo parágrafo real no XML do Word.
        reason = split_paragraph(
            paragraph_element,
            adjusted_at,
        )

        if reason:
            result.unapplied += 1

            result.pending.append(
                Pending(
                    edit.rule,
                    edit.location,
                    f"Não aplicada: {reason}.",
                    original_text[:70],
                )
            )

            continue

        before = original_text

        after = (
            original_text[:split_at].rstrip(" \t\u00a0")
            + "\n"
            + original_text[split_at:].lstrip(" \t\u00a0")
        )

        result.changes.append(
            Change(
                edit.rule,
                edit.para,
                edit.location,
                edit.detail,
                before,
                after,
            )
        )

        result.applied_splits.append(edit)

    # ---------------------------------------------------------
    # 5.1. Correções que só aparecem depois da divisão (A3)
    # ---------------------------------------------------------
    # O texto que passa a ser um parágrafo próprio pode começar com um
    # dispositivo (ex.: "Art. 1 ..."), que as demais regras só enxergam na
    # estrutura nova. Elas não são aplicadas nesta passada: ficam como
    # pendência, e a minuta revisada deve ser reenviada. O total esperado
    # pelo verificador é o da reanálise do arquivo de saída.

    if result.applied_splits:
        authorized_rules = [rule for rule in sorted(IMPLEMENTED) if rule in authorized]
        disabled_rules = [
            rule for rule in sorted(IMPLEMENTED) if rule not in authorized
        ]
        new_structure = read_structure(root)
        remaining, _ = plan(new_structure, authorized_rules)
        disabled_edits, _ = plan(new_structure, disabled_rules)

        # Parágrafo novo (índice na estrutura nova) -> parágrafo de origem.
        split_paras = sorted(edit.para for edit in result.applied_splits)
        origin = {
            para + 1 + position: para for position, para in enumerate(split_paras)
        }

        # Correções textuais já registradas como pendência no parágrafo de
        # origem (categoria desligada, recusa ou valor protegido): o trecho
        # que foi para o parágrafo novo não é apontado uma segunda vez.
        reported = {
            (
                edit.rule,
                edit.para,
                structure.paras[edit.para].text[edit.start : edit.end],
                edit.new,
            )
            for edit in edits
            if edit.split_at is None and edit not in result.applied_edits
        }

        def _already_reported(edit: Edit) -> bool:
            old = new_structure.paras[edit.para].text[edit.start : edit.end]
            return (edit.rule, origin[edit.para], old, edit.new) in reported

        for edit in remaining:
            if edit.para in origin and not _already_reported(edit):
                result.pending.append(
                    Pending(
                        edit.rule,
                        edit.location,
                        (
                            "Surgiu após a separação do RESOLVE: e não foi "
                            "aplicada nesta passada; reenvie a minuta revisada. "
                            + edit.detail
                        ),
                        new_structure.paras[edit.para].text[:70],
                    )
                )

        # Categorias desligadas também aparecem como pendência no texto novo,
        # como acontece com qualquer outro trecho da minuta.
        for edit in disabled_edits:
            if edit.para in origin and not _already_reported(edit):
                result.pending.append(
                    Pending(
                        edit.rule,
                        edit.location,
                        "Categoria não autorizada nesta revisão. " + edit.detail,
                        new_structure.paras[edit.para].text[:70],
                    )
                )

        result.unapplied = len(remaining)

    # ---------------------------------------------------------
    # 6. Organização do relatório de alterações
    # ---------------------------------------------------------

    result.changes.sort(key=lambda change: (change.para, change.rule))

    # ---------------------------------------------------------
    # 7. Serialização do documento final
    # ---------------------------------------------------------

    if result.applied_edits or result.applied_splits:
        result.output = write_package(
            infos,
            parts,
            serialize(root),
        )

    else:
        # Se nenhuma correção foi aplicada, mantém o original.
        result.output = docx_bytes

    return result
