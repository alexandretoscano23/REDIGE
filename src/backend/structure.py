"""Estrutura normativa da minuta.

Lê o ``word/document.xml`` e classifica cada parágrafo (artigo, parágrafo,
"Parágrafo único", inciso, alínea). Só reconhece dispositivos escritos como
texto no início do parágrafo; numeração automática do Word e trechos citados
de outra norma ficam de fora da análise estrutural.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from lxml import etree

from .docx_xml import ParaText, q, read_paragraph

_ART = re.compile(r"Art\.\s*(?P<num>\d+)(?P<suf>[º°]|o(?=\s)|\.)?(?=\s|$)")
_PAR = re.compile(r"§\s*(?P<num>\d+)(?P<suf>[º°]|o(?=\s)|\.)?(?=\s|$)")
_PAR_UNICO = re.compile(r"Par[áa]grafo\s+[úu]nico", re.IGNORECASE)
_INCISO = re.compile(r"(?P<rom>[IVXLCDM]+)\s*[–—-]\s*")
_ALINEA = re.compile(r"(?P<let>[a-z])\)\s+")
# Divisões estruturais: encerram o contexto do artigo anterior (ex.: ANEXO II DA RESOLUÇÃO Nº 55/2026).
_DIVISION = re.compile(
    r"(?:LIVRO|T[ÍI]TULO|CAP[ÍI]TULO|SE[ÇC][ÃA]O|SUBSE[ÇC][ÃA]O|ANEXO)\s+(?:[IVXLCDM]+|\d+|[ÚU]NIC[OA])\b",
    re.IGNORECASE,
)
_ROMAN_OK = re.compile(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})")
_ROMAN_VAL = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_LEAD = " \t\u00a0"


def _is_division(rest: str) -> bool:
    """Título de divisão (anexo, título, capítulo, seção...): curto e sem pontuação final de frase."""
    t = rest.strip()
    return bool(_DIVISION.match(t)) and len(t) <= 200 and not t.endswith((".", ";"))


def _heading_like(tail: str) -> bool:
    """Texto todo em maiúsculas, com mais de uma palavra e sem pontuação final: é título, não inciso."""
    t = tail.strip()
    letters = [c for c in t if c.isalpha()]
    return (
        len(letters) >= 4
        and all(c.isupper() for c in letters)
        and len(t.split()) >= 2
        and not t.endswith((";", ".", ":", ","))
    )


def roman_to_int(s: str) -> int | None:
    if not s or not _ROMAN_OK.fullmatch(s):
        return None
    total = 0
    for i, ch in enumerate(s):
        v = _ROMAN_VAL[ch]
        total += -v if i + 1 < len(s) and _ROMAN_VAL[s[i + 1]] > v else v
    return total


@dataclass
class ParaInfo:
    index: int
    pt: ParaText
    body_level: bool
    in_table: bool
    has_numpr: bool
    in_quote: bool
    kind: str = (
        "outro"  # divisao, artigo, paragrafo, paragrafo_unico, inciso, alinea, outro
    )
    lead: int = 0  # caracteres em branco antes do dispositivo
    num: int | None = None  # número do artigo/parágrafo/inciso
    digits: str = ""  # dígitos como escritos (detecta zeros à esquerda)
    suf_span: tuple[int, int] = (
        0,
        0,
    )  # intervalo do sufixo (º, . etc.) no texto do parágrafo
    head_span: tuple[int, int] = (
        0,
        0,
    )  # intervalo do cabeçalho do dispositivo (ex.: "§ 1º")
    letter: str = ""
    location: str = ""

    @property
    def text(self) -> str:
        return self.pt.text

    @property
    def structural(self) -> bool:
        """Pode ser tratado como dispositivo (texto digitado, fora de citação)."""
        return self.body_level and not self.has_numpr and not self.in_quote


@dataclass
class Article:
    info: ParaInfo
    pars: list[ParaInfo] = field(default_factory=list)


@dataclass
class Structure:
    paras: list[ParaInfo]
    articles: list[Article]
    auto_numbered: int  # parágrafos com numeração automática do Word (não analisados)
    quoted: int  # parágrafos dentro de citação (não alterados)


def _ancestor_tags(p: etree._Element) -> set[str]:
    tags = set()
    a = p.getparent()
    while a is not None:
        tags.add(a.tag)
        a = a.getparent()
    return tags


def _update_quote_state(text: str, open_state: str | None) -> tuple[bool, str | None]:
    """Devolve (parágrafo está em citação, novo estado). Estado: None, 'curly' ou 'straight'."""
    stripped = text.lstrip(_LEAD)
    starts = stripped.startswith(("“", '"'))
    in_quote = starts or open_state is not None
    state = open_state
    if open_state is None and starts:
        if stripped.startswith("“"):
            state = "curly" if text.count("“") > text.count("”") else None
        else:
            state = "straight" if text.count('"') % 2 == 1 else None
    elif open_state == "curly":
        if text.count("”") > text.count("“"):
            state = None
    elif open_state == "straight":
        if text.count('"') % 2 == 1:
            state = None
    return in_quote, state


def read_structure(root: etree._Element) -> Structure:
    body = root.find(q("body"))
    paras: list[ParaInfo] = []
    quote_state: str | None = None
    for p in root.iter(q("p")):
        anc = _ancestor_tags(p)
        if q("txbxContent") in anc:
            continue  # caixas de texto não são tratadas
        pt = read_paragraph(p)
        in_quote, quote_state = _update_quote_state(pt.text, quote_state)
        ppr = p.find(q("pPr"))
        has_numpr = ppr is not None and ppr.find(q("numPr")) is not None
        paras.append(
            ParaInfo(
                index=len(paras),
                pt=pt,
                body_level=body is not None and p.getparent() is body,
                in_table=q("tbl") in anc,
                has_numpr=has_numpr,
                in_quote=in_quote,
            )
        )

    articles: list[Article] = []
    current: Article | None = None
    cur_par: ParaInfo | None = None
    division: str | None = None
    for info in paras:
        if info.in_table:
            info.location = "Tabela"
            continue
        if not info.structural:
            info.location = _label(current, cur_par, info, division)
            continue
        text = info.text
        info.lead = len(text) - len(text.lstrip(_LEAD))
        rest = text[info.lead :]
        m = _ART.match(rest)
        if _is_division(rest):
            # Nova divisão estrutural: o artigo e o parágrafo anteriores deixam de valer.
            info.kind = "divisao"
            current = None
            cur_par = None
            division = " ".join(rest.split())[:80]
        elif m:
            info.kind = "artigo"
            info.num = int(m.group("num"))
            info.digits = m.group("num")
            end_num = info.lead + m.end("num")
            info.suf_span = (
                (info.lead + m.start("suf"), info.lead + m.end("suf"))
                if m.group("suf")
                else (end_num, end_num)
            )
            info.head_span = (info.lead, info.suf_span[1])
            current = Article(info)
            articles.append(current)
            cur_par = None
        elif m := _PAR.match(rest):
            info.kind = "paragrafo"
            info.num = int(m.group("num"))
            info.digits = m.group("num")
            end_num = info.lead + m.end("num")
            info.suf_span = (
                (info.lead + m.start("suf"), info.lead + m.end("suf"))
                if m.group("suf")
                else (end_num, end_num)
            )
            info.head_span = (info.lead, info.suf_span[1])
            cur_par = info
            if current:
                current.pars.append(info)
        elif _PAR_UNICO.match(rest):
            info.kind = "paragrafo_unico"
            cur_par = info
            if current:
                current.pars.append(info)
        elif (
            (m := _INCISO.match(rest))
            and roman_to_int(m.group("rom"))
            and current is not None  # inciso só existe dentro de um artigo aberto
            and not _heading_like(rest[m.end() :])  # título em maiúsculas não é inciso
        ):
            info.kind = "inciso"
            info.num = roman_to_int(m.group("rom"))
        elif m := _ALINEA.match(rest):
            info.kind = "alinea"
            info.letter = m.group("let")
        info.location = _label(current, cur_par, info, division)
    return Structure(
        paras=paras,
        articles=articles,
        auto_numbered=sum(1 for i in paras if i.body_level and i.has_numpr),
        quoted=sum(1 for i in paras if i.in_quote),
    )


def _ordinal(n: int) -> str:
    return f"{n}º" if n <= 9 else f"{n}."


def _label(
    art: Article | None,
    par: ParaInfo | None,
    info: ParaInfo,
    division: str | None = None,
) -> str:
    if art is None:
        return division or "Antes do primeiro artigo"
    parts = [f"Art. {_ordinal(art.info.num or 0)}".rstrip(".")]
    if info.kind == "artigo":
        return parts[0]
    if par is not None:
        parts.append(
            "Parágrafo único"
            if par.kind == "paragrafo_unico"
            else f"§ {_ordinal(par.num or 0)}".rstrip(".")
        )
    if info.kind == "inciso":
        parts.append(f"inciso {info.text.lstrip(_LEAD).split()[0]}")
    elif info.kind == "alinea":
        parts.append(f"alínea {info.letter})")
    return ", ".join(parts)
