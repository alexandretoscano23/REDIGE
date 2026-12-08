"""Regras da Classe A (correção automática, só por programação).

Cada regra devolve ``Edit`` (correção objetiva, com uma única saída correta e
efeito local, textual ou estrutural) ou ``Skip`` (ponto reconhecido que não
pode ser corrigido sozinho). Nenhuma regra usa IA. Quem decide o que é aplicado
é o motor, conforme as categorias autorizadas na revisão.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from . import config
from .structure import ParaInfo, Structure


@dataclass(frozen=True)
class Edit:
    rule: str
    para: int  # índice do parágrafo (ParaInfo.index)
    start: int
    end: int
    new: str
    location: str
    detail: str
    split_at: int | None = None  # divisão estrutural do parágrafo (A3)


@dataclass(frozen=True)
class Skip:
    rule: str
    para: int
    location: str
    reason: str
    snippet: str


@dataclass(frozen=True)
class RuleMeta:
    id: str
    nome: str
    descricao: str
    fonte: str
    implementada: bool


def load_catalog() -> tuple[dict, list[RuleMeta]]:
    data = json.loads(config.CATALOG_PATH.read_text(encoding="utf-8"))
    rules = [
        RuleMeta(
            r["id"],
            r["nome"],
            r.get("descricao", ""),
            r.get("fonte", ""),
            bool(r.get("implementada")),
        )
        for r in data["regras"]
    ]
    return data, rules


def _ordinal_suffix(n: int) -> str:
    return "º" if n <= 9 else "."


def _snippet(text: str, limit: int = 70) -> str:
    t = " ".join(text.split())
    return t if len(t) <= limit else t[:limit].rstrip() + "…"


# ---------------------------------------------------------------- A1 e A2
def rule_a1(st: Structure) -> tuple[list[Edit], list[Skip]]:
    """Numeração de artigos e parágrafos: ordinal até 9, cardinal com ponto do 10 em diante."""
    edits: list[Edit] = []
    skips: list[Skip] = []
    for info in st.paras:
        if info.kind not in ("artigo", "paragrafo") or not info.num:
            continue
        what = "artigo" if info.kind == "artigo" else "parágrafo"
        if info.digits != str(info.num):
            skips.append(
                Skip(
                    "A1",
                    info.index,
                    info.location,
                    f"Número do {what} com zero à esquerda: a regra não define a correção.",
                    _snippet(info.text),
                )
            )
            continue
        want = _ordinal_suffix(info.num)
        have = info.text[info.suf_span[0] : info.suf_span[1]]
        if have == want:
            continue
        edits.append(
            Edit(
                "A1",
                info.index,
                info.suf_span[0],
                info.suf_span[1],
                want,
                info.location,
                f"Numeração do {what}: {'ordinal' if info.num <= 9 else 'cardinal seguido de ponto'} "
                f"({'até o 9º' if info.num <= 9 else 'a partir do 10'}).",
            )
        )
    return edits, skips


def rule_a2(st: Structure) -> tuple[list[Edit], list[Skip]]:
    """\"Parágrafo único.\" quando o artigo tem um só parágrafo e a sequência não tem lacuna."""
    edits: list[Edit] = []
    skips: list[Skip] = []
    for art in st.articles:
        pars = art.pars
        if not pars:
            continue
        unicos = [p for p in pars if p.kind == "paragrafo_unico"]
        numerados = [p for p in pars if p.kind == "paragrafo"]
        if unicos and len(pars) > 1:
            skips.append(
                Skip(
                    "A2",
                    unicos[0].index,
                    unicos[0].location,
                    '"Parágrafo único" convive com outros parágrafos no mesmo artigo. Decisão humana.',
                    _snippet(unicos[0].text),
                )
            )
            continue
        if len(numerados) == 1 and len(pars) == 1:
            p = numerados[0]
            if p.num == 1 and p.digits == "1":
                edits.append(
                    Edit(
                        "A2",
                        p.index,
                        p.head_span[0],
                        p.head_span[1],
                        "Parágrafo único.",
                        p.location,
                        "O artigo tem um único parágrafo.",
                    )
                )
            else:
                skips.append(
                    Skip(
                        "A2",
                        p.index,
                        p.location,
                        f"Único parágrafo do artigo está numerado como {p.digits}: possível lacuna na numeração.",
                        _snippet(p.text),
                    )
                )
    return edits, skips


# ---------------------------------------------------------------- A3
_A3_RESOLVE = re.compile(r"^[ \t\u00a0]*RESOLVE:[ \t\u00a0]+(?P<body>\S.*)$")


def rule_a3(st: Structure) -> tuple[list[Edit], list[Skip]]:
    """Move o texto normativo que sucede RESOLVE: para um novo parágrafo."""
    edits: list[Edit] = []
    skips: list[Skip] = []

    for info in st.paras:
        # Somente parágrafos do corpo principal, sem numeração automática
        # e fora de citações. Tabelas e caixas de texto não são elegíveis.
        if not info.structural:
            continue

        match = _A3_RESOLVE.match(info.text)
        if not match:
            continue

        split_at = match.start("body")
        if split_at <= 0 or split_at >= len(info.text):
            continue

        edits.append(
            Edit(
                "A3",
                info.index,
                split_at,
                split_at,
                "",
                info.location,
                "“RESOLVE:” deve constituir parágrafo autônomo; o texto normativo foi separado para o parágrafo seguinte.",
                split_at=split_at,
            )
        )

    return edits, skips


# ---------------------------------------------------------------- A4
_ABBREV = {
    "etc",
    "art",
    "arts",
    "inc",
    "incs",
    "nº",
    "n",
    "dr",
    "dra",
    "prof",
    "profa",
    "ex",
    "sr",
    "sra",
}
_CONJ_END = re.compile(r";\s*(e|ou)$")
_BARE_CONJ = re.compile(r"(?:^|\s)(e|ou)$")


def _punct_edit(
    info: ParaInfo, expected: str, rule: str
) -> tuple[Edit | None, Skip | None]:
    """Corrige só a pontuação final de um elemento de enumeração."""
    text = info.text
    stripped = text.rstrip(" \t\u00a0")
    end = len(stripped)
    if not stripped:
        return None, None

    def skip(reason: str) -> tuple[None, Skip]:
        return None, Skip(rule, info.index, info.location, reason, _snippet(text))

    if _CONJ_END.search(stripped):
        if expected == ";":
            return None, None
        return skip('Conjunção ("e"/"ou") ao final do último elemento da enumeração.')
    last = stripped[-1]
    if last == expected:
        return None, None
    if last == ":":
        return skip("Elemento termina em dois-pontos.")
    if _BARE_CONJ.search(stripped):
        return skip(
            'Elemento termina em "e"/"ou" sem pontuação: o ajuste altera o texto.'
        )
    if last in ".,;":
        if last == "." and expected == ";":
            token = re.search(r"(\S+)\.$", stripped)
            if token and token.group(1).lower() in _ABBREV:
                return skip("Termina em possível abreviatura.")
        what = "último elemento" if expected == "." else "elemento intermediário"
        return Edit(
            rule,
            info.index,
            end - 1,
            end,
            expected,
            info.location,
            f'Pontuação do {what} da enumeração: "{expected}".',
        ), None
    if last.isalnum() or last in ")”\"’'»%":
        what = "último elemento" if expected == "." else "elemento intermediário"
        return Edit(
            rule,
            info.index,
            end,
            end,
            expected,
            info.location,
            f'Pontuação do {what} da enumeração: "{expected}".',
        ), None
    return skip("Terminação não reconhecida.")


def _groups(st: Structure) -> list[list[ParaInfo]]:
    groups: list[list[ParaInfo]] = []
    cur: list[ParaInfo] = []
    for info in st.paras:
        if not info.body_level:
            if cur:
                groups.append(cur)
                cur = []
            continue
        if info.structural and info.kind in ("inciso", "alinea"):
            cur.append(info)
        elif info.text.strip() == "" and not info.has_numpr:
            continue  # linha em branco não encerra a enumeração
        else:
            if cur:
                groups.append(cur)
                cur = []
    if cur:
        groups.append(cur)
    return groups


def rule_a4(st: Structure) -> tuple[list[Edit], list[Skip]]:
    edits: list[Edit] = []
    skips: list[Skip] = []
    for group in _groups(st):
        if group[0].kind != "inciso":
            skips.append(
                Skip(
                    "A4",
                    group[0].index,
                    group[0].location,
                    "Enumeração de alíneas sem inciso de origem: pontuação não verificada.",
                    _snippet(group[0].text),
                )
            )
            continue
        items: list[tuple[ParaInfo, list[ParaInfo]]] = []
        for info in group:
            if info.kind == "inciso":
                items.append((info, []))
            else:
                items[-1][1].append(info)
        nums = [i.num for i, _ in items]
        if nums != list(range(1, len(items) + 1)):
            skips.append(
                Skip(
                    "A4",
                    group[0].index,
                    group[0].location,
                    "Numeração dos incisos com lacuna, repetição ou fora de ordem: pontuação não corrigida.",
                    _snippet(group[0].text),
                )
            )
            continue
        last_inciso = len(items)
        for pos, (inc, alineas) in enumerate(items, start=1):
            if alineas:
                letters = [a.letter for a in alineas]
                if letters != [chr(ord("a") + k) for k in range(len(alineas))]:
                    skips.append(
                        Skip(
                            "A4",
                            alineas[0].index,
                            alineas[0].location,
                            "Letras das alíneas com lacuna ou fora de ordem: pontuação não corrigida.",
                            _snippet(alineas[0].text),
                        )
                    )
                    continue
                for k, al in enumerate(alineas):
                    is_last_al = k == len(alineas) - 1
                    expected = "." if (is_last_al and pos == last_inciso) else ";"
                    e, s = _punct_edit(al, expected, "A4")
                    if e:
                        edits.append(e)
                    if s:
                        skips.append(s)
            else:
                expected = "." if pos == last_inciso else ";"
                e, s = _punct_edit(inc, expected, "A4")
                if e:
                    edits.append(e)
                if s:
                    skips.append(s)
    return edits, skips


# ---------------------------------------------------------------- A5
_MONTHS = "janeiro|fevereiro|março|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
_DATE = re.compile(
    rf"(?<![\w/.-])(?P<day>\d{{1,2}})(?P<ord>[º°])?(?P<sp1>\s+)de(?P<sp2>\s+)(?P<mon>{_MONTHS})(?P<sp3>\s+)de(?P<sp4>\s+)"
    r"(?P<year>\d{1,2}\.\d{3}|\d{4})(?![\d/.-]\d)",
    re.IGNORECASE,
)


def rule_a5(st: Structure) -> tuple[list[Edit], list[Skip]]:
    edits: list[Edit] = []
    skips: list[Skip] = []
    for info in st.paras:
        if info.in_quote:
            continue
        for m in _DATE.finditer(info.text):
            day = int(m.group("day"))
            if not 1 <= day <= 31:
                skips.append(
                    Skip(
                        "A5",
                        info.index,
                        info.location,
                        "Dia fora do intervalo 1 a 31.",
                        _snippet(m.group(0)),
                    )
                )
                continue
            want_day = "1º" if day == 1 else str(day)
            have_day = m.group("day") + (m.group("ord") or "")
            if have_day != want_day:
                edits.append(
                    Edit(
                        "A5",
                        info.index,
                        m.start("day"),
                        m.end("ord") if m.group("ord") else m.end("day"),
                        want_day,
                        info.location,
                        'Data: dia 1 como "1º"; dias 2 a 9 sem zero.',
                    )
                )
            year = m.group("year")
            if "." in year:
                edits.append(
                    Edit(
                        "A5",
                        info.index,
                        m.start("year"),
                        m.end("year"),
                        year.replace(".", ""),
                        info.location,
                        "Data: ano sem ponto.",
                    )
                )
    return edits, skips


# ---------------------------------------------------------------- A6
_SIGLAS = ("UFPB", "CONSEPE", "CONSUNI")
_SIGLA_RE = re.compile(
    r"(?<![\w@./:\\-])(" + "|".join(_SIGLAS) + r")(?![\w@/\\-]|\.[a-zA-Z])",
    re.IGNORECASE,
)


def rule_a6(st: Structure) -> tuple[list[Edit], list[Skip]]:
    edits: list[Edit] = []
    for info in st.paras:
        if info.in_quote:
            continue
        text = info.text
        for m in _SIGLA_RE.finditer(text):
            found = m.group(1)
            want = found.upper()
            if found == want:
                continue
            # Endereços de e-mail e de internet não são alterados.
            chunk_start = (
                max(text.rfind(" ", 0, m.start()), text.rfind("\t", 0, m.start())) + 1
            )
            chunk_end = len(text)
            for sep in (" ", "\t"):
                k = text.find(sep, m.end())
                if k != -1:
                    chunk_end = min(chunk_end, k)
            chunk = text[chunk_start:chunk_end].lower()
            if "@" in chunk or "://" in chunk or "www." in chunk:
                continue
            edits.append(
                Edit(
                    "A6",
                    info.index,
                    m.start(1),
                    m.end(1),
                    want,
                    info.location,
                    f"Sigla institucional em maiúsculas: {want}.",
                )
            )
    return edits, []


IMPLEMENTED = {
    "A1": rule_a1,
    "A2": rule_a2,
    "A3": rule_a3,
    "A4": rule_a4,
    "A5": rule_a5,
    "A6": rule_a6,
}
