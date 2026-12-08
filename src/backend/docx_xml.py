"""Leitura e edição do XML de um .docx (word/document.xml) com lxml.

Princípios:
- O texto de cada parágrafo é remontado a partir dos trechos (``w:r``) e as
  edições são feitas por intervalo de caracteres, preservando a formatação.
- Todo texto inserido ou trocado sai em vermelho.
- Edições que cruzam elementos que não são texto simples (imagens, notas,
  campos, quebras) são recusadas, nunca "forçadas".
- Só ``word/document.xml`` é reescrito; as demais partes do arquivo são
  copiadas sem alteração.
"""

from __future__ import annotations

import copy
import io
import zipfile
from dataclasses import dataclass, field
from typing import cast

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"
DOC_PART = "word/document.xml"
RED = "FF0000"


def q(tag: str) -> str:
    return f"{{{W}}}{tag}"


def _nsmap(element: etree._Element) -> dict[str, str]:
    """Mesmo ``nsmap`` do elemento; só ajusta a tipagem esperada pelo lxml."""
    return cast("dict[str, str]", element.nsmap)


_TRACKED = (q("ins"), q("del"), q("moveFrom"), q("moveTo"))

# Ordem dos filhos de w:rPr no esquema do Word; w:color vem antes destes.
_AFTER_COLOR = {
    q(n)
    for n in (
        "spacing",
        "w",
        "kern",
        "position",
        "sz",
        "szCs",
        "highlight",
        "u",
        "effect",
        "bdr",
        "shd",
        "fitText",
        "vertAlign",
        "rtl",
        "cs",
        "em",
        "lang",
        "eastAsianLayout",
        "specVanish",
        "oMath",
    )
}


class DocxError(Exception):
    """Erro de leitura ou de estrutura do documento (mensagem segura para o usuário)."""


def make_parser() -> etree.XMLParser:
    # Sem entidades externas, sem rede, sem DTD.
    return etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False
    )


def parse_document(xml_bytes: bytes) -> etree._Element:
    # Documentos do Word não têm DTD; recusar evita entidades externas e saída corrompida.
    if (
        b"<!DOCTYPE" in xml_bytes[:2048].upper()
        or b"<!ENTITY" in xml_bytes[:4096].upper()
    ):
        raise DocxError("O conteúdo do documento contém declarações não permitidas.")
    try:
        return etree.fromstring(xml_bytes, make_parser())
    except etree.XMLSyntaxError as exc:
        raise DocxError("O conteúdo do documento está malformado.") from exc


def has_tracked_changes(root: etree._Element) -> bool:
    return any(True for _ in root.iter(*_TRACKED))


# ---------------------------------------------------------------- texto do parágrafo
@dataclass
class Seg:
    el: etree._Element  # w:t, w:tab ou w:br
    run: etree._Element  # w:r que contém el
    start: int
    end: int
    protected: bool  # dentro de campo do Word (não editável)


@dataclass
class ParaText:
    el: etree._Element
    text: str
    segs: list[Seg] = field(default_factory=list)


def _iter_runs(container: etree._Element, state: dict, out: list) -> None:
    """Percorre os trechos do parágrafo sem entrar em caixas de texto nem desenhos."""
    for child in container:
        tag = child.tag
        if tag == q("r"):
            out.append((child, state["field_depth"] > 0 or state["simple_field"] > 0))
            for fc in child.findall(q("fldChar")):
                kind = fc.get(q("fldCharType"))
                if kind == "begin":
                    state["field_depth"] += 1
                elif kind == "end":
                    state["field_depth"] = max(0, state["field_depth"] - 1)
        elif tag == q("fldSimple"):
            state["simple_field"] += 1
            _iter_runs(child, state, out)
            state["simple_field"] -= 1
        elif tag in (
            q("hyperlink"),
            q("smartTag"),
            q("sdt"),
            q("sdtContent"),
            q("customXml"),
        ):
            _iter_runs(child, state, out)


def read_paragraph(p: etree._Element) -> ParaText:
    runs: list = []
    _iter_runs(p, {"field_depth": 0, "simple_field": 0}, runs)
    segs: list[Seg] = []
    pos = 0
    parts: list[str] = []
    for run, protected in runs:
        for c in run:
            if c.tag == q("t"):
                txt = c.text or ""
            elif c.tag == q("tab"):
                txt = "\t"
            elif c.tag in (q("br"), q("cr")):
                txt = "\n"
            elif c.tag == q("noBreakHyphen"):
                txt = "-"
            else:
                continue
            if txt == "":
                continue
            segs.append(Seg(c, run, pos, pos + len(txt), protected))
            parts.append(txt)
            pos += len(txt)
    return ParaText(p, "".join(parts), segs)


# ---------------------------------------------------------------- divisão de trechos
def _split_run_before(run: etree._Element, child: etree._Element) -> etree._Element:
    """Divide o trecho antes de ``child``; devolve o novo trecho (à direita)."""
    new_run = etree.Element(run.tag, nsmap=_nsmap(run))
    for k, v in run.attrib.items():
        new_run.set(k, v)
    rpr = run.find(q("rPr"))
    if rpr is not None:
        new_run.append(copy.deepcopy(rpr))
    moving = False
    for c in list(run):
        if c is child:
            moving = True
        if moving and c.tag != q("rPr"):
            new_run.append(c)
    run.addnext(new_run)
    return new_run


def _set_t(t: etree._Element, text: str) -> None:
    t.text = text
    t.set(f"{{{XML_NS}}}space", "preserve")


def ensure_boundary(pt_el: etree._Element, pos: int) -> None:
    """Garante que exista uma fronteira de trecho na posição de caractere ``pos``."""
    pt = read_paragraph(pt_el)
    if pos <= 0 or pos >= len(pt.text):
        return
    for i, seg in enumerate(pt.segs):
        if seg.start < pos < seg.end and seg.el.tag == q("t"):
            full = seg.el.text or ""
            cut = pos - seg.start
            _set_t(seg.el, full[:cut])
            right = etree.Element(q("t"))
            _set_t(right, full[cut:])
            seg.el.addnext(right)
            _split_run_before(seg.run, right)
            return
        if seg.end == pos and i + 1 < len(pt.segs):
            nxt = pt.segs[i + 1]
            if nxt.run is seg.run:
                _split_run_before(seg.run, nxt.el)
            return


def split_paragraph(p: etree._Element, pos: int) -> str | None:
    """Divide um parágrafo Word em dois, preservando runs e propriedades.

    A divisão é aceita apenas quando o ponto está em texto simples de runs
    diretamente contidos no parágrafo. Estruturas complexas são recusadas.

    A operação é transacional: se for recusada depois de alguma mudança
    parcial no XML (ex.: remoção dos espaços separadores), o parágrafo
    volta exatamente ao estado anterior.
    """
    snapshot = [copy.deepcopy(child) for child in p]
    reason = _split_paragraph(p, pos)
    if reason is not None:
        for child in list(p):
            p.remove(child)
        for child in snapshot:
            p.append(child)
    return reason


def _split_paragraph(p: etree._Element, pos: int) -> str | None:
    before = read_paragraph(p)
    if not (0 < pos < len(before.text)):
        return "ponto de divisão fora do parágrafo"

    # Quebra de seção no parágrafo: copiar o pPr criaria uma seção extra.
    ppr_check = p.find(q("pPr"))
    if ppr_check is not None and ppr_check.find(q("sectPr")) is not None:
        return "o parágrafo contém quebra de seção"

    # A regra A3 divide antes do conteúdo que sucede RESOLVE:. Remova somente
    # espaços separadores no fim do primeiro parágrafo.
    prefix = before.text[:pos]
    trimmed_pos = len(prefix.rstrip(" \t\u00a0"))
    if trimmed_pos <= 0:
        return "não há conteúdo antes do ponto de divisão"

    # Recusa antes de alterar o XML se a região a remover não for texto simples.
    for seg in before.segs:
        if seg.end > trimmed_pos and seg.start < pos:
            if seg.protected or seg.el.tag != q("t"):
                return "os espaços separadores contêm campo ou elemento não textual"

    if trimmed_pos < pos:
        reason = apply_edit(p, trimmed_pos, pos, "")
        if reason:
            return f"não foi possível remover os espaços separadores: {reason}"
        pos = trimmed_pos

    current = read_paragraph(p)
    for seg in current.segs:
        if seg.start < pos < seg.end and seg.el.tag != q("t"):
            return "o ponto de divisão atravessa tabulação ou quebra de linha"
        if seg.end > pos:
            if seg.protected:
                return "o conteúdo após RESOLVE: contém campo do Word"
            if seg.run.getparent() is not p:
                return "o conteúdo após RESOLVE: está dentro de estrutura aninhada"

    try:
        ensure_boundary(p, pos)
    except (ValueError, TypeError):
        return "não foi possível separar o trecho de texto no ponto indicado"

    current = read_paragraph(p)
    right_seg = next(
        (seg for seg in current.segs if seg.start == pos and seg.end > seg.start),
        None,
    )
    if right_seg is None:
        return "texto posterior ao RESOLVE: não foi localizado"
    if right_seg.run.getparent() is not p:
        return "o conteúdo posterior ao RESOLVE: não está em um run direto do parágrafo"

    # Só movemos filhos irmãos do parágrafo. Isso preserva a formatação dos
    # runs, mas evita quebrar hyperlinks, campos ou outros contêineres.
    new_p = etree.Element(p.tag, nsmap=_nsmap(p))
    ppr = p.find(q("pPr"))
    if ppr is not None:
        ppr_copy = copy.deepcopy(ppr)
        # A quebra de página vale só para o início do primeiro parágrafo.
        for page_break in ppr_copy.findall(q("pageBreakBefore")):
            ppr_copy.remove(page_break)
        new_p.append(ppr_copy)

    p.addnext(new_p)
    moving = False
    for child in list(p):
        if child is right_seg.run:
            moving = True
        if moving:
            p.remove(child)
            new_p.append(child)

    if not read_paragraph(new_p).text.strip():
        # Segurança defensiva: não manter um parágrafo novo vazio.
        for child in list(new_p):
            if child is not new_p.find(q("pPr")):
                new_p.remove(child)
                p.append(child)
        new_parent = new_p.getparent()
        if new_parent is not None:
            new_parent.remove(new_p)
        return "a divisão produziria um parágrafo seguinte vazio"

    return None


def _is_plain_text_run(run: etree._Element) -> bool:
    return all(c.tag in (q("rPr"), q("t")) for c in run)


def _set_red(run: etree._Element) -> None:
    rpr = run.find(q("rPr"))
    if rpr is None:
        rpr = etree.Element(q("rPr"))
        run.insert(0, rpr)
    for old in rpr.findall(q("color")):
        rpr.remove(old)
    color = etree.Element(q("color"))
    color.set(q("val"), RED)
    idx = len(rpr)
    for i, c in enumerate(rpr):
        if c.tag in _AFTER_COLOR:
            idx = i
            break
    rpr.insert(idx, color)


def apply_edit(p: etree._Element, start: int, end: int, new_text: str) -> str | None:
    """Troca o intervalo [start, end) por ``new_text`` em vermelho.

    Devolve ``None`` se aplicou, ou o motivo da recusa. Em caso de recusa o
    parágrafo não é alterado.
    """
    before = read_paragraph(p)
    if not (0 <= start <= end <= len(before.text)):
        return "intervalo fora do parágrafo"

    # Confere o que será tocado antes de mexer na estrutura.
    for seg in before.segs:
        if seg.end > start and seg.start < end:
            if seg.protected:
                return "o trecho está dentro de um campo do Word"
            if seg.el.tag != q("t"):
                return "o trecho contém tabulação ou quebra de linha"
    if start < end:
        ensure_boundary(p, start)
        ensure_boundary(p, end)
        cur = read_paragraph(p)
        inside = [s for s in cur.segs if s.start >= start and s.end <= end]
        runs: list[etree._Element] = []
        for s in inside:
            if s.run not in runs:
                runs.append(s.run)
        for r in runs:
            if not _is_plain_text_run(r):
                return "o trecho contém objetos que não são texto simples"
        if not runs:
            return "trecho não localizado"
        first = runs[0]
        for r in runs:
            for t in r.findall(q("t")):
                r.remove(t)
        t_new = etree.SubElement(first, q("t"))
        _set_t(t_new, new_text)
        for r in runs[1:]:
            run_parent = r.getparent()
            if run_parent is not None:
                run_parent.remove(r)
        if new_text:
            _set_red(first)
        return None

    # Inserção pura (start == end)
    if not new_text:
        return None
    ensure_boundary(p, start)
    cur = read_paragraph(p)
    anchor: Seg | None = None
    for s in cur.segs:
        if s.end == start:
            anchor = s
    if anchor is None:
        if not cur.segs:
            return "parágrafo sem texto"
        base_run = cur.segs[0].run
        new_run = etree.Element(q("r"))
        rpr = base_run.find(q("rPr"))
        if rpr is not None:
            new_run.append(copy.deepcopy(rpr))
        base_run.addprevious(new_run)
    else:
        if anchor.protected:
            return "o ponto de inserção está dentro de um campo do Word"
        new_run = etree.Element(q("r"))
        rpr = anchor.run.find(q("rPr"))
        if rpr is not None:
            new_run.append(copy.deepcopy(rpr))
        anchor.run.addnext(new_run)
    t_new = etree.SubElement(new_run, q("t"))
    _set_t(t_new, new_text)
    _set_red(new_run)
    return None


# ---------------------------------------------------------------- pacote
def read_package(data: bytes) -> tuple[list[zipfile.ZipInfo], dict[str, bytes]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            parts = {i.filename: z.read(i) for i in infos}
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise DocxError("Não foi possível ler o arquivo .docx.") from exc
    if DOC_PART not in parts:
        raise DocxError("O arquivo não tem o conteúdo principal do Word.")
    return infos, parts


def write_package(
    infos: list[zipfile.ZipInfo], parts: dict[str, bytes], new_document: bytes
) -> bytes:
    """Regrava o pacote trocando só ``word/document.xml``."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as out:
        for info in infos:
            content = (
                new_document if info.filename == DOC_PART else parts[info.filename]
            )
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            out.writestr(zi, content)
    return buf.getvalue()


def serialize(root: etree._Element) -> bytes:
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
