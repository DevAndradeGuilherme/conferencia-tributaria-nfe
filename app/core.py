from __future__ import annotations

import csv

import os

import queue

import re

import sys

import threading

import time

import traceback

import xml.etree.ElementTree as ET

from dataclasses import dataclass, replace

from pathlib import Path

from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

try:

    import pandas as pd

except ImportError:

    pd = None

MONEY_TOL = 0.05

PERCENT_TOL = 0.01

MAX_UI_ROWS = 500

COMPARE_ORIGEM_AS_DIVERGENCE = False

COMPARE_FCP_ONLY_WHEN_XML_HAS_FCP = True

COMPARE_FCP_ONLY_WHEN_ERP_EXPLICIT = True

def clean_text(value: Any) -> str:

    if value is None:

        return ""

    text = str(value).replace("\ufeff", "").replace("\xa0", " ").strip()

    return re.sub(r"\s+", " ", text)

def is_empty(value: Any) -> bool:

    text = clean_text(value)

    return text == "" or text.lower() in {"nan", "none", "null", "sem gtin"}

def only_digits(value: Any) -> str:

    return re.sub(r"\D+", "", clean_text(value))

def norm_cst(value: Any) -> str:

    text = clean_text(value)

    if is_empty(text):

        return ""

    text = re.sub(r"\D+", "", text)

    if not text:

        return ""

    return text.zfill(2) if len(text) <= 2 else text

def parse_decimal(value: Any) -> Optional[float]:

    if value is None:

        return None

    text = clean_text(value)

    if text == "":

        return None

    text = text.replace("%", "").replace("R$", "").strip()

    if "," in text and "." in text:

        text = text.replace(".", "").replace(",", ".")

    elif "," in text:

        text = text.replace(",", ".")

    text = re.sub(r"[^0-9.\-]", "", text)

    if text in {"", "-", ".", "-."}:

        return None

    try:

        return float(text)

    except ValueError:

        return None

def decimal_equal(a: Any, b: Any, tol: float) -> bool:

    da, db = parse_decimal(a), parse_decimal(b)

    if da is None or db is None:

        return False

    return abs(da - db) <= tol

def is_zeroish(value: Any) -> bool:

    if is_empty(value):

        return True

    dec = parse_decimal(value)

    return dec is not None and abs(dec) <= 0.000001

def empty_or_zero(value: Any) -> bool:

    return is_empty(value) or is_zeroish(value)

def fmt_num(value: Any, casas: int = 2) -> str:

    dec = parse_decimal(value)

    if dec is None:

        return clean_text(value)

    return f"{dec:.{casas}f}"

def localname(tag: str) -> str:

    return tag.split("}", 1)[-1] if "}" in tag else tag

def child_text(parent: Optional[ET.Element], name: str) -> str:

    if parent is None:

        return ""

    for child in list(parent):

        if localname(child.tag) == name:

            return clean_text(child.text)

    return ""

def find_first(parent: Optional[ET.Element], name: str) -> Optional[ET.Element]:

    if parent is None:

        return None

    for elem in parent.iter():

        if localname(elem.tag) == name:

            return elem

    return None

def read_text_file(path: str) -> str:

    last_error = None

    for enc in ["utf-8-sig", "utf-8", "cp1252", "latin1"]:

        try:

            return Path(path).read_text(encoding=enc)

        except UnicodeDecodeError as exc:

            last_error = exc

    raise last_error or RuntimeError("Não foi possível ler o arquivo.")

def read_semicolon_table(path: str):

    if pd is None:

        raise RuntimeError("Instale pandas/openpyxl: pip install pandas openpyxl")

    raw = read_text_file(path)

    lines = [ln for ln in raw.splitlines() if clean_text(ln)]

    if not lines:

        return pd.DataFrame()

    rows = list(csv.reader(lines, delimiter=";", quotechar='"'))

    if not rows:

        return pd.DataFrame()

    header = [clean_text(c) for c in rows[0]]

    if header and header[-1] == "":

        header = header[:-1]

    seen: Dict[str, int] = {}

    columns: List[str] = []

    for i, col in enumerate(header):

        base = col or f"Coluna_{i+1}"

        if base not in seen:

            seen[base] = 0

            columns.append(base)

        else:

            seen[base] += 1

            columns.append(f"{base}.{seen[base]}")

    width = len(columns)

    data: List[List[str]] = []

    for row in rows[1:]:

        if row and row[-1] == "":

            row = row[:-1]

        if len(row) < width:

            row += [""] * (width - len(row))

        elif len(row) > width:

            row = row[:width-1] + [";".join(row[width-1:])]

        data.append([clean_text(v) for v in row])

    return pd.DataFrame(data, columns=columns)

def df_lower_map(df) -> Dict[str, str]:

    return {clean_text(c).lower(): c for c in df.columns}

def find_col(df, candidates: List[str], forbidden: Optional[List[str]] = None) -> Optional[str]:

    forbidden = [f.lower() for f in (forbidden or [])]

    lower = df_lower_map(df)

    def allowed(low: str) -> bool:

        return not any(f in low for f in forbidden)

    for cand in candidates:

        key = cand.lower()

        if key in lower and allowed(key):

            return lower[key]

    for cand in candidates:

        key = cand.lower()

        for low, original in lower.items():

            if key in low and allowed(low):

                return original

    return None

def get_col_after(df, anchor_name: str, expected_prefix: str = "") -> Optional[str]:

    cols = list(df.columns)

    for i, col in enumerate(cols[:-1]):

        if clean_text(col).lower() == clean_text(anchor_name).lower():

            nxt = cols[i + 1]

            if not expected_prefix or clean_text(nxt).lower().startswith(expected_prefix.lower()):

                return nxt

    return None

def row_value(row, names: List[str]) -> str:

    for name in names:

        if name in row.index and not is_empty(row.get(name, "")):

            return clean_text(row.get(name, ""))

    return ""

@dataclass

class XmlItem:

    item: str

    produto: str

    ean: str

    ean_trib: str

    codigo: str

    cfop: str

    quantidade: str

    valor_total: str

    uf_origem: str

    uf_destino: str

    emit_cnpj: str

    cbenef: str

    icms_grupo: str

    origem: str

    cst: str

    vbc: str

    picms: str

    vicms: str

    predbc: str

    pmvast: str

    vbcst: str

    picmsst: str

    vicmsst: str

    pfcp: str

    vfcp: str

    pfcpst: str

    vfcpst: str

    predbcst: str

@dataclass

class MatchResult:

    index: Optional[int]

    metodo: str

    confianca: int

def parse_nfe_xml(xml_path: str) -> List[XmlItem]:

    tree = ET.parse(xml_path)

    root = tree.getroot()

    emit = find_first(root, "emit")

    dest = find_first(root, "dest")

    uf_origem = child_text(find_first(emit, "enderEmit"), "UF") if emit is not None else ""

    uf_destino = child_text(find_first(dest, "enderDest"), "UF") if dest is not None else ""

    emit_cnpj = only_digits(child_text(emit, "CNPJ")) if emit is not None else ""

    items: List[XmlItem] = []

    for det in root.iter():

        if localname(det.tag) != "det":

            continue

        prod, imposto = None, None

        for ch in list(det):

            if localname(ch.tag) == "prod":

                prod = ch

            elif localname(ch.tag) == "imposto":

                imposto = ch

        icms = find_first(imposto, "ICMS")

        icms_group, group_name = None, ""

        if icms is not None:

            for ch in list(icms):

                nm = localname(ch.tag)

                if nm.startswith("ICMS") or nm.startswith("ICMSSN"):

                    icms_group, group_name = ch, nm

                    break

        cst = child_text(icms_group, "CST") or child_text(icms_group, "CSOSN")

        items.append(XmlItem(

            item=clean_text(det.attrib.get("nItem", "")),

            produto=child_text(prod, "xProd"),

            ean=child_text(prod, "cEAN"),

            ean_trib=child_text(prod, "cEANTrib"),

            codigo=child_text(prod, "cProd"),

            cfop=child_text(prod, "CFOP"),

            quantidade=child_text(prod, "qCom"),

            valor_total=child_text(prod, "vProd"),

            uf_origem=uf_origem,

            uf_destino=uf_destino,

            emit_cnpj=emit_cnpj,

            cbenef=clean_text(child_text(prod, "cBenef") or child_text(icms_group, "cBenef")),

            icms_grupo=group_name,

            origem=child_text(icms_group, "orig"),

            cst=cst,

            vbc=child_text(icms_group, "vBC"),

            picms=child_text(icms_group, "pICMS"),

            vicms=child_text(icms_group, "vICMS"),

            predbc=child_text(icms_group, "pRedBC"),

            pmvast=child_text(icms_group, "pMVAST"),

            vbcst=child_text(icms_group, "vBCST"),

            picmsst=child_text(icms_group, "pICMSST"),

            vicmsst=child_text(icms_group, "vICMSST"),

            pfcp=child_text(icms_group, "pFCP"),

            vfcp=child_text(icms_group, "vFCP"),

            pfcpst=child_text(icms_group, "pFCPST"),

            vfcpst=child_text(icms_group, "vFCPST"),

            predbcst=child_text(icms_group, "pRedBCST"),

        ))

    return items

def build_erp_indexes(erp_df) -> Dict[str, Any]:

    seq_col = find_col(erp_df, ["Seq.", "Seq", "Item", "nItem"])

    codigo_col = find_col(erp_df, ["Código", "Codigo", "EAN", "Código/EAN", "Cod Barras"])

    qtd_col = find_col(erp_df, ["Qtde.", "Qtde", "Quantidade"])

    total_col = find_col(erp_df, ["Valor Total", "Total"])

    prod_col = find_col(erp_df, ["Produto", "Descrição", "Descricao"])

    seq_index: Dict[str, int] = {}

    code_index: Dict[str, int] = {}

    qty_total: List[Tuple[int, str, str]] = []

    for idx, row in erp_df.iterrows():

        if seq_col:

            seq = only_digits(row.get(seq_col, ""))

            if seq and seq not in seq_index:

                seq_index[seq] = idx

        if codigo_col:

            code = only_digits(row.get(codigo_col, ""))

            if code and code not in code_index:

                code_index[code] = idx

        if qtd_col and total_col:

            qty_total.append((idx, row.get(qtd_col, ""), row.get(total_col, "")))

    return {

        "seq_col": seq_col, "codigo_col": codigo_col, "qtd_col": qtd_col, "total_col": total_col,

        "prod_col": prod_col, "seq_index": seq_index, "code_index": code_index, "qty_total": qty_total,

    }

def match_erp_row(item: XmlItem, erp_df, indexes: Dict[str, Any]) -> MatchResult:

    if erp_df is None or erp_df.empty:

        return MatchResult(None, "ERP vazio", 0)

    seq = only_digits(item.item)

    if seq and seq in indexes["seq_index"]:

        return MatchResult(indexes["seq_index"][seq], "Seq. = nItem", 100)

    codes = {only_digits(item.ean), only_digits(item.ean_trib), only_digits(item.codigo)}

    for c in [x for x in codes if x]:

        if c in indexes["code_index"]:

            return MatchResult(indexes["code_index"][c], "Código/EAN", 90)

    for idx, qtd, total in indexes["qty_total"]:

        if decimal_equal(qtd, item.quantidade, 0.0001) and decimal_equal(total, item.valor_total, MONEY_TOL):

            return MatchResult(idx, "Quantidade + Valor Total", 70)

    return MatchResult(None, "Produto não localizado", 0)

def extract_fcp_from_situacao(row, df, st: bool = False) -> str:

    col = find_col(df, ["Situação Fiscal Entrada", "Situacao Fiscal Entrada", "Situação Fiscal de Entrada"])

    if not col:

        return ""

    text = clean_text(row.get(col, ""))

    if not text:

        return ""

    if st:

        patterns = [

            r"FCP\s*ST\s*([0-9]+(?:[,.][0-9]+)?)",

            r"ST\s*FCP\s*([0-9]+(?:[,.][0-9]+)?)",

        ]

    else:

        patterns = [

            r"FCP\s*([0-9]+(?:[,.][0-9]+)?)",

        ]

    for pat in patterns:

        m = re.search(pat, text, flags=re.IGNORECASE)

        if m:

            return m.group(1)

    return ""

def erp_tax_value(row, df, canonical: str) -> str:

    mapping = {

        "origem": ["Origem"],

        "cst": ["Código tributário/CST ICMS", "Código tributário / CST ICMS", "CST ICMS", "CSOSN", "CST"],

        "picms": ["Alíquota", "Aliquota", "Alíq ICMS", "%Alíquota"],

        "predbc": ["Redução", "Red ICMS", "%Redução"],

        "pmvast": ["MVA / PVV", "MVA", "PVV"],

        "picmsst": ["%Alíquota.1", "%Aliquota.1", "Aliq ST Varejo", "Aliq ST Atacado", "Alíquota ICMS ST"],

        "predbcst": ["Red ST FCP", "Red ST Ori", "Red ST Atacado", "Red ST Varejo", "Redução ST", "Red ICMS ST"],

        "pfcp": ["Alíquota FCP", "Aliq FCP Orig", "Aliq FCP"],

        "pfcpst": ["Aliq ST FCP ", "Aliq ST FCP", "Alíquota FCP ST"],

        "vbc": ["Base ICMS"],

        "vicms": ["Valor ICMS", "Valor ICMS "],

        "vbcst": ["Base ICMS ST"],

        "vicmsst": ["Valor ICMS ST"],

        "vfcp": ["Valor FCP"],

        "vfcpst": ["Valor FCP ST"],

    }

    forbidden = ["ipi"]

    if canonical == "cst":

        contextual = get_col_after(df, "Origem", "Código")

        if contextual and not is_empty(row.get(contextual, "")):

            return clean_text(row.get(contextual, ""))

    if canonical == "pfcp":

        explicit = extract_fcp_from_situacao(row, df, st=False)

        if explicit:

            return explicit

    if canonical == "pfcpst":

        explicit = extract_fcp_from_situacao(row, df, st=True)

        if explicit:

            return explicit

    col = find_col(df, mapping.get(canonical, []), forbidden=forbidden)

    return clean_text(row.get(col, "")) if col else ""

def _row_get_first(row, names: List[str]) -> str:

    for name in names:

        if name in row.index and not is_empty(row.get(name, "")):

            return clean_text(row.get(name, ""))

    return ""

def erp_contextual_tax_value(row, df, canonical: str) -> str:

    if canonical == "picms":

        return _row_get_first(row, ["Alíquota", "Aliquota", "Alíq ICMS", "Aliq ICMS"])

    if canonical == "predbc":

        return _row_get_first(row, ["Redução", "Reducao", "Red ICMS"])

    if canonical == "pmvast":

        return _row_get_first(row, ["MVA / PVV", "MVA", "PVV"])

    if canonical == "picmsst":

        return _row_get_first(row, ["%Alíquota.1", "%Aliquota.1", "%Alíquota", "%Aliquota", "Alíquota ICMS ST", "Aliq ST Varejo", "Aliq ST Atacado"])

    if canonical == "predbcst":

        return _row_get_first(row, ["%Redução.1", "%Reducao.1", "%Redução", "%Reducao", "Redução ST", "Red ICMS ST", "Red ST Varejo", "Red ST Atacado", "Red ST Ori"])

    return erp_tax_value(row, df, canonical)

def _calc_expected_vbcst_from_reduced_base(item: XmlItem) -> Optional[float]:

    vbc = parse_decimal(item.vbc)

    mva = parse_decimal(item.pmvast)

    if vbc is None or mva is None:

        return None

    return vbc * (1 + (mva / 100.0))

def effective_xml_predbcst(item: XmlItem) -> str:

    red_st = parse_decimal(item.predbcst)

    if red_st is not None and abs(red_st) > 0.000001:

        return item.predbcst

    expected = _calc_expected_vbcst_from_reduced_base(item)

    actual = parse_decimal(item.vbcst)

    red_own = parse_decimal(item.predbc)

    if expected is not None and actual is not None and red_own is not None and abs(red_own) > 0.000001:

        if abs(expected - actual) <= max(MONEY_TOL, abs(actual) * 0.002):

            return item.predbc

    return item.predbcst

def fiscal_applicable_attrs(item: XmlItem) -> set:

    cst = norm_cst(item.cst)

    group = clean_text(item.icms_grupo).upper()

    base = {"cst"}

    if COMPARE_ORIGEM_AS_DIVERGENCE:

        base.add("origem")

    if cst == "00" or group == "ICMS00":

        return base | {"vbc", "picms", "vicms", "pfcp"}

    if cst == "20" or group == "ICMS20":

        return base | {"vbc", "picms", "predbc", "vicms", "pfcp"}

    if cst == "70" or group == "ICMS70":

        return base | {"vbc", "picms", "predbc", "vicms", "pmvast", "vbcst", "picmsst", "predbcst", "vicmsst", "pfcp", "pfcpst"}

    if cst == "10" or group == "ICMS10":

        return base | {"vbc", "picms", "vicms", "pmvast", "vbcst", "picmsst", "predbcst", "vicmsst", "pfcp", "pfcpst"}

    if cst == "30" or group == "ICMS30":

        return base | {"pmvast", "vbcst", "picmsst", "predbcst", "vicmsst", "pfcpst"}

    attrs = set(base)

    for attr in ["vbc", "picms", "predbc", "vicms", "pmvast", "vbcst", "picmsst", "predbcst", "vicmsst", "pfcp", "pfcpst"]:

        val = getattr(item, attr, "")

        if not empty_or_zero(val):

            attrs.add(attr)

    return attrs

def xml_tax_value(item: XmlItem, attr: str) -> str:

    if attr == "predbcst":

        return effective_xml_predbcst(item)

    return getattr(item, attr)

FIELDS_TO_COMPARE = [

    ("Origem", "origem", "origem"),

    ("CST/CSOSN ICMS", "cst", "cst"),

    ("Base ICMS", "vbc", "money"),

    ("Alíquota ICMS", "picms", "percent"),

    ("Redução ICMS", "predbc", "percent"),

    ("Valor ICMS", "vicms", "money"),

    ("MVA/PVV", "pmvast", "percent"),

    ("Base ICMS ST", "vbcst", "money"),

    ("Alíquota ICMS ST", "picmsst", "percent"),

    ("Redução ST", "predbcst", "percent"),

    ("Valor ICMS ST", "vicmsst", "money"),

    ("Alíquota FCP", "pfcp", "percent"),

    ("Alíquota FCP ST", "pfcpst", "percent"),

]

def xml_has_st(item: XmlItem) -> bool:

    vals = [item.pmvast, item.vbcst, item.picmsst, item.vicmsst, item.pfcpst, item.vfcpst, item.predbcst]

    return norm_cst(item.cst) in {"10", "30", "70"} or any((parse_decimal(v) or 0) > 0 for v in vals if not is_empty(v))

def norm_origem(value: Any) -> str:

    text = clean_text(value).upper()

    if text in {"", "N", "NA", "N/A", "NÃO", "NAO", "SEM", "SEM ORIGEM"}:

        return ""

    digits = only_digits(text)

    if digits != "":

        return str(int(digits))

    return text

def xml_has_fcp(item: XmlItem) -> bool:

    vals = [item.pfcp, item.vfcp]

    return any((parse_decimal(v) or 0) > 0 for v in vals if not is_empty(v))

def xml_has_fcp_st(item: XmlItem) -> bool:

    vals = [item.pfcpst, item.vfcpst]

    return any((parse_decimal(v) or 0) > 0 for v in vals if not is_empty(v))

def compare_field(label: str, xml_value: str, erp_value: str, kind: str) -> Tuple[str, str]:

    if empty_or_zero(xml_value) and empty_or_zero(erp_value):

        return "OK", ""

    if is_empty(xml_value) and not empty_or_zero(erp_value):

        return "Divergente", f"{label} consta no ERP, mas não consta no XML oficial."

    if not empty_or_zero(xml_value) and is_empty(erp_value):

        return "Campo ausente no ERP", "Campo não encontrado/preenchido no ERP."

    if kind == "cst":

        ok = norm_cst(xml_value) == norm_cst(erp_value)

    elif kind == "origem":

        ox, oe = norm_origem(xml_value), norm_origem(erp_value)

        if not ox or not oe:

            return "Não aplicável", "Origem sem base confiável para comparação automática."

        ok = ox == oe

    elif kind == "percent":

        ok = decimal_equal(xml_value, erp_value, PERCENT_TOL)

    else:

        ok = decimal_equal(xml_value, erp_value, MONEY_TOL)

    return ("OK", "") if ok else ("Divergente", f"{label} diferente do XML oficial.")

def table_has_st(row) -> bool:

    tipo2 = row_value(row, ["Tipo.1", "Tipo_2", "Tipo ST", "Tipo"])

    calc = row_value(row, ["Cálculo", "Calculo"])

    cst = norm_cst(row_value(row, ["CST"]))

    aliq_st = parse_decimal(row_value(row, ["Aliq ST Varejo", "Aliq ST Atacado"]))

    mva = parse_decimal(row_value(row, ["Atacado", "Indústria", "Industria"]))

    if "SEM ST" in tipo2.upper():

        return False

    if "SEM C" in calc.upper() and cst not in {"10", "30", "70"}:

        return False

    return cst in {"10", "30", "70"} or (aliq_st or 0) > 0 or (mva or 0) > 0

def add_score(reasons: List[str], label: str, xml_v: str, tab_v: str, weight: int, kind: str) -> int:

    if is_empty(xml_v):

        return 0

    if is_empty(tab_v):

        reasons.append(f"{label}: tabela vazia")

        return 0

    if kind == "cst":

        ok = norm_cst(xml_v) == norm_cst(tab_v)

    elif kind == "text":

        ok = clean_text(xml_v).upper() == clean_text(tab_v).upper()

    else:

        ok = decimal_equal(xml_v, tab_v, PERCENT_TOL)

    if ok:

        reasons.append(f"{label}: bate")

        return weight

    reasons.append(f"{label}: XML {clean_text(xml_v)} x tabela {clean_text(tab_v)}")

    return 0

def suggest_tax_table(item: XmlItem, tables_df, prefer_class: str = "VAREJO/ATACADO", top_n: int = 3) -> Dict[str, Any]:

    if tables_df is None or tables_df.empty:

        return {"codigo": "", "id": "", "descricao": "", "confianca": 0, "motivo": "Tabela tributária não informada.", "top": []}

    ranked: List[Tuple[float, Any, List[str]]] = []

    for _, row in tables_df.iterrows():

        score = 0

        possible = 0

        reasons: List[str] = []

        tipo = row_value(row, ["Tipo"])

        classificacao = row_value(row, ["Classificação", "Classificacao"])

        cfop = row_value(row, ["CFOP"])

        uf_ori = row_value(row, ["UF Ori"])

        uf_des = row_value(row, ["UF Des"])

        possible += 15

        if tipo.upper() == "ENTRADA":

            score += 15; reasons.append("Tipo Entrada")

        else:

            score -= 20; reasons.append(f"Tipo {tipo}")

        possible += 8

        if prefer_class.upper() == "TODOS" or prefer_class.upper() in classificacao.upper():

            score += 8; reasons.append(f"Classificação {classificacao or 'n/a'}")

        possible += 12

        if cfop and item.cfop and only_digits(cfop) == only_digits(item.cfop):

            score += 12; reasons.append(f"CFOP {cfop}")

        possible += 6

        if uf_ori and item.uf_origem and uf_ori.upper() == item.uf_origem.upper():

            score += 6; reasons.append(f"UF Ori {uf_ori}")

        possible += 6

        if uf_des and item.uf_destino and uf_des.upper() == item.uf_destino.upper():

            score += 6; reasons.append(f"UF Des {uf_des}")

        fields = [

            ("Origem", item.origem, row_value(row, ["Origem"]), 12, "text"),

            ("CST", item.cst, row_value(row, ["CST"]), 30, "cst"),

            ("Alíq ICMS", item.picms, row_value(row, ["Alíq ICMS", "Aliq ICMS"]), 20, "percent"),

            ("Red ICMS", item.predbc, row_value(row, ["Red ICMS"]), 14, "percent"),

        ]

        if xml_has_st(item):

            fields.extend([

                ("MVA", item.pmvast, row_value(row, ["Atacado", "Indústria", "Industria"]), 14, "percent"),

                ("Aliq ST", item.picmsst, row_value(row, ["Aliq ST Varejo", "Aliq ST Atacado"]), 12, "percent"),

                ("Red ST", item.predbcst, row_value(row, ["Red ST Varejo", "Red ST Atacado", "Red ST Ori"]), 8, "percent"),

                ("FCP ST", item.pfcpst, row_value(row, ["Aliq ST FCP ", "Aliq ST FCP"]), 8, "percent"),

            ])

        else:

            possible += 10

            if not table_has_st(row):

                score += 10; reasons.append("Sem ST compatível")

            else:

                reasons.append("Tabela aparenta ter ST")

        if not is_empty(item.pfcp):

            fields.append(("FCP", item.pfcp, row_value(row, ["Aliq FCP Orig"]), 8, "percent"))

        for f in fields:

            possible += f[3]

            score += add_score(reasons, *f)

        confidence = max(0.0, min(100.0, (score / possible) * 100 if possible else 0.0))

        ranked.append((confidence, row, reasons))

    ranked.sort(key=lambda x: x[0], reverse=True)

    best_conf, best, reasons = ranked[0]

    top = []

    for conf, row, rs in ranked[:top_n]:

        top.append({

            "codigo": row_value(row, ["Código", "Codigo"]),

            "id": row_value(row, ["Id"]),

            "descricao": row_value(row, ["Descrição", "Descricao"]),

            "confianca": round(min(100.0, conf), 2),

            "motivo": " | ".join(rs[:10]),

        })

    return {

        "codigo": row_value(best, ["Código", "Codigo"]),

        "id": row_value(best, ["Id"]),

        "descricao": row_value(best, ["Descrição", "Descricao"]),

        "confianca": round(min(100.0, best_conf), 2),

        "motivo": " | ".join(reasons[:12]),

        "top": top,

    }

@dataclass

class TaxTableRecord:

    codigo: str

    id: str

    descricao: str

    tipo: str

    classificacao: str

    para: str

    fornecedor_cnpj: str

    beneficio_fiscal: str

    cfop: str

    uf_ori: str

    uf_des: str

    origem: str

    cst: str

    aliq_icms: Optional[float]

    red_icms: Optional[float]

    mva: Optional[float]

    aliq_st: Optional[float]

    red_st: Optional[float]

    fcp: Optional[float]

    fcp_st: Optional[float]

    has_st: bool

def _first_decimal_from_row(row, names: List[str]) -> Optional[float]:

    for name in names:

        val = row_value(row, [name])

        dec = parse_decimal(val)

        if dec is not None:

            return dec

    return None

def build_tax_table_index(tables_df) -> Dict[str, Any]:

    index = {

        "records": [],

        "by_cfop": {},

        "by_cst": {},

        "by_cfop_cst": {},

        "by_uf_cfop_cst": {},

        "cache": {},

    }

    if tables_df is None or tables_df.empty:

        return index

    for _, row in tables_df.iterrows():

        tipo = row_value(row, ["Tipo"])

        if tipo and tipo.upper() != "ENTRADA":

            continue

        rec = TaxTableRecord(

            codigo=row_value(row, ["Código", "Codigo"]),

            id=row_value(row, ["Id"]),

            descricao=row_value(row, ["Descrição", "Descricao"]),

            tipo=tipo,

            classificacao=row_value(row, ["Classificação", "Classificacao"]),

            para=row_value(row, ["Para"]),

            fornecedor_cnpj=only_digits(row_value(row, ["Fornecedor"])),

            beneficio_fiscal=clean_text(row_value(row, ["Benefício Fiscal", "Beneficio Fiscal"])),

            cfop=only_digits(row_value(row, ["CFOP"])),

            uf_ori=row_value(row, ["UF Ori"]).upper(),

            uf_des=row_value(row, ["UF Des"]).upper(),

            origem=clean_text(row_value(row, ["Origem"])),

            cst=norm_cst(row_value(row, ["CST"])),

            aliq_icms=_first_decimal_from_row(row, ["Alíq ICMS", "Aliq ICMS"]),

            red_icms=_first_decimal_from_row(row, ["Red ICMS"]),

            mva=_first_decimal_from_row(row, ["Atacado", "Indústria", "Industria"]),

            aliq_st=_first_decimal_from_row(row, ["Aliq ST Varejo", "Aliq ST Atacado"]),

            red_st=_first_decimal_from_row(row, ["Red ST Varejo", "Red ST Atacado", "Red ST Ori"]),

            fcp=_first_decimal_from_row(row, ["Aliq FCP Orig"]),

            fcp_st=_first_decimal_from_row(row, ["Aliq ST FCP ", "Aliq ST FCP"]),

            has_st=table_has_st(row),

        )

        pos = len(index["records"])

        index["records"].append(rec)

        keys = [

            ("by_cfop", rec.cfop),

            ("by_cst", rec.cst),

            ("by_cfop_cst", (rec.cfop, rec.cst)),

            ("by_uf_cfop_cst", (rec.uf_ori, rec.uf_des, rec.cfop, rec.cst)),

        ]

        for bucket, key in keys:

            if key and key != ("", "") and key != ("", "", "", ""):

                index[bucket].setdefault(key, []).append(pos)

    return index

def _num_close(xml_v: Any, tab_v: Optional[float], tol: float = PERCENT_TOL) -> bool:

    xv = parse_decimal(xml_v)

    if xv is None or tab_v is None:

        return False

    return abs(xv - tab_v) <= tol

def _score_record(item: XmlItem, rec: TaxTableRecord, prefer_class: str) -> Tuple[float, List[str]]:

    score = 0.0

    possible = 0.0

    reasons: List[str] = []

    possible += 15

    if rec.tipo.upper() == "ENTRADA":

        score += 15

        reasons.append("Tipo Entrada")

    possible += 8

    if prefer_class.upper() == "TODOS" or prefer_class.upper() in rec.classificacao.upper():

        score += 8

        reasons.append(f"Classificação {rec.classificacao or 'n/a'}")

    para = clean_text(rec.para).upper()

    emit_cnpj = only_digits(getattr(item, "emit_cnpj", ""))

    if "FORNECEDOR" in para:

        possible += 12

        if rec.fornecedor_cnpj and emit_cnpj and rec.fornecedor_cnpj == emit_cnpj:

            score += 12

            reasons.append("Fornecedor específico confere")

        else:

            score -= 25

            reasons.append("Fornecedor específico não confere")

    else:

        possible += 4

        score += 4

        reasons.append("Regra geral/Todos")

    possible += 16

    if rec.cfop and item.cfop and rec.cfop == only_digits(item.cfop):

        score += 16

        reasons.append(f"CFOP {rec.cfop}")

    possible += 6

    if rec.uf_ori and item.uf_origem and rec.uf_ori == item.uf_origem.upper():

        score += 6

        reasons.append(f"UF Ori {rec.uf_ori}")

    possible += 6

    if rec.uf_des and item.uf_destino and rec.uf_des == item.uf_destino.upper():

        score += 6

        reasons.append(f"UF Des {rec.uf_des}")

    xml_benef = clean_text(getattr(item, "cbenef", "")).upper()

    tab_benef = clean_text(rec.beneficio_fiscal).upper()

    desc_upper = clean_text(rec.descricao).upper()

    if xml_benef:

        possible += 35

        if xml_benef == tab_benef or xml_benef in desc_upper:

            score += 35

            reasons.append(f"Benefício Fiscal {xml_benef}: bate")

        elif tab_benef:

            score -= 18

            reasons.append(f"Benefício Fiscal diferente: XML {xml_benef} x tabela {tab_benef}")

        else:

            reasons.append(f"Benefício Fiscal XML {xml_benef} ausente na tabela")

    checks = [

        ("Origem", clean_text(item.origem), rec.origem, 4, "text"),

        ("CST", norm_cst(item.cst), rec.cst, 30, "cst"),

        ("Alíq ICMS", item.picms, rec.aliq_icms, 20, "percent"),

        ("Red ICMS", item.predbc, rec.red_icms, 18, "percent"),

    ]

    for label, xml_v, tab_v, weight, kind in checks:

        possible += weight

        if is_empty(xml_v):

            continue

        if kind in {"text", "cst"}:

            if clean_text(xml_v).upper() == clean_text(tab_v).upper():

                score += weight

                reasons.append(f"{label}: bate")

        elif _num_close(xml_v, tab_v):

            score += weight

            reasons.append(f"{label}: bate")

    if xml_has_st(item):

        st_checks = [

            ("MVA", item.pmvast, rec.mva, 14),

            ("Aliq ST", item.picmsst, rec.aliq_st, 12),

            ("Red ST", item.predbcst, rec.red_st, 8),

            ("FCP ST", item.pfcpst, rec.fcp_st, 8),

        ]

        for label, xml_v, tab_v, weight in st_checks:

            possible += weight

            if is_empty(xml_v):

                continue

            if _num_close(xml_v, tab_v):

                score += weight

                reasons.append(f"{label}: bate")

    else:

        possible += 10

        if not rec.has_st:

            score += 10

            reasons.append("Sem ST compatível")

    if not is_empty(item.pfcp):

        possible += 10

        if _num_close(item.pfcp, rec.fcp):

            score += 10

            reasons.append("FCP: bate")

    desc_norm = desc_upper.replace(",", ".")

    item_cst = norm_cst(item.cst)

    if item_cst and (f"CST {item_cst}" in desc_upper or f"CST{item_cst}" in desc_upper):

        score += 8

        reasons.append("Desempate: CST explícito na descrição")

    if not is_empty(item.picms) and fmt_num(item.picms, 2)[:2] in desc_norm:

        score += 1

    if not is_empty(item.predbc) and "45" in desc_norm and abs(parse_decimal(item.predbc) - 45.45) <= 0.02:

        score += 3

        reasons.append("Desempate: redução explícita na descrição")

    if "GERAL" in desc_upper and "MACROZAO" not in desc_upper:

        score += 2

        reasons.append("Desempate: descrição geral compatível")

    return max(0.0, (score / possible) * 100 if possible else 0.0), reasons

def suggest_tax_table_fast(item: XmlItem, table_index: Dict[str, Any], prefer_class: str = "VAREJO/ATACADO", top_n: int = 3) -> Dict[str, Any]:

    records: List[TaxTableRecord] = table_index.get("records", []) if table_index else []

    if not records:

        return {"codigo": "", "id": "", "descricao": "", "confianca": 0, "motivo": "Tabela tributária não informada.", "top": []}

    key = (

        only_digits(item.cfop), item.uf_origem.upper(), item.uf_destino.upper(), norm_cst(item.cst),

        clean_text(item.origem), fmt_num(item.picms, 4), fmt_num(item.predbc, 4), fmt_num(item.pmvast, 4),

        fmt_num(item.picmsst, 4), fmt_num(item.predbcst, 4), fmt_num(item.pfcp, 4), fmt_num(item.pfcpst, 4),

        clean_text(getattr(item, "cbenef", "")).upper(), only_digits(getattr(item, "emit_cnpj", "")), prefer_class.upper()

    )

    cache = table_index.setdefault("cache", {})

    if key in cache:

        return cache[key]

    cfop = only_digits(item.cfop)

    cst = norm_cst(item.cst)

    uf_key = (item.uf_origem.upper(), item.uf_destino.upper(), cfop, cst)

    candidate_ids = set()

    for bucket_key, bucket_name in [

        (uf_key, "by_uf_cfop_cst"),

        ((cfop, cst), "by_cfop_cst"),

        (cfop, "by_cfop"),

        (cst, "by_cst"),

    ]:

        candidate_ids.update(table_index.get(bucket_name, {}).get(bucket_key, []))

        if len(candidate_ids) >= 80:

            break

    if not candidate_ids:

        candidate_ids = set(range(len(records)))

    elif len(candidate_ids) > 250:

        candidate_ids = set(list(candidate_ids)[:250])

    ranked: List[Tuple[float, TaxTableRecord, List[str]]] = []

    for i in candidate_ids:

        rec = records[i]

        conf, reasons = _score_record(item, rec, prefer_class)

        ranked.append((conf, rec, reasons))

    ranked.sort(key=lambda x: x[0], reverse=True)

    best_conf, best, reasons = ranked[0]

    top = [{

        "codigo": rec.codigo,

        "id": rec.id,

        "descricao": rec.descricao,

        "confianca": round(min(100.0, conf), 2),

        "motivo": " | ".join(rs[:10]),

    } for conf, rec, rs in ranked[:top_n]]

    result = {

        "codigo": best.codigo,

        "id": best.id,

        "descricao": best.descricao,

        "confianca": round(min(100.0, best_conf), 2),

        "motivo": " | ".join(reasons[:12]),

        "top": top,

    }

    cache[key] = result

    return result

def process_files(

    xml_path: str,

    erp_path: str,

    tables_path: str,

    prefer_class: str = "VAREJO/ATACADO",

    progress_cb: Optional[Callable[[int, int, str], None]] = None,

    log_cb: Optional[Callable[[str], None]] = None,

) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:

    def log(msg: str):

        if log_cb:

            log_cb(msg)

    log("Lendo XML...")

    xml_items = parse_nfe_xml(xml_path)

    log(f"Itens no XML: {len(xml_items)}")

    log("Lendo ERP...")

    erp_df = read_semicolon_table(erp_path)

    erp_indexes = build_erp_indexes(erp_df)

    log(f"Linhas no ERP: {len(erp_df)}")

    log("Lendo tabela tributária...")

    tables_df = read_semicolon_table(tables_path) if tables_path else None

    log(f"Linhas na tabela tributária: {0 if tables_df is None else len(tables_df)}")

    log("Indexando tabela tributária para comparação rápida...")

    table_index = build_tax_table_index(tables_df)

    log(f"Registros candidatos indexados: {len(table_index.get('records', []))}")

    result_rows: List[Dict[str, Any]] = []

    ui_rows: List[Dict[str, Any]] = []

    item_status: Dict[str, str] = {}

    error_rows: List[Dict[str, Any]] = []

    total = len(xml_items)

    for pos, item in enumerate(xml_items, start=1):

        if progress_cb:

            progress_cb(pos, total, f"Processando item {item.item or pos}/{total}")

        try:

            match = match_erp_row(item, erp_df, erp_indexes)

            if match.index is None:

                suggestion = suggest_tax_table_fast(item, table_index, prefer_class=prefer_class)

                base = {

                    "Item": item.item,

                    "Produto XML": item.produto,

                    "Grupo ICMS XML": item.icms_grupo,

                    "CFOP XML": item.cfop,

                    "UF Origem XML": item.uf_origem,

                    "UF Destino XML": item.uf_destino,

                    "cBenef XML": getattr(item, "cbenef", ""),

                    "Tabela Sugerida Código": suggestion.get("codigo", ""),

                    "Tabela Sugerida Id": suggestion.get("id", ""),

                    "Tabela Sugerida Descrição": suggestion.get("descricao", ""),

                    "Confiança Tabela (%)": suggestion.get("confianca", 0),

                    "Motivo Sugestão": suggestion.get("motivo", ""),

                }

                row = {**base, "Produto ERP": "", "Método Cruzamento": match.metodo, "Confiança Cruzamento": match.confianca,

                       "Campo Tributário": "Produto", "Valor XML": "", "Valor ERP": "", "Status": "Produto não localizado",

                       "Observação": "Não foi possível localizar item correspondente no ERP."}

                result_rows.append(row); ui_rows.append(row); item_status[item.item] = "Produto não localizado"

                continue

            erp_row = erp_df.loc[match.index]

            prod_col = erp_indexes.get("prod_col")

            produto_erp = clean_text(erp_row.get(prod_col, "")) if prod_col else ""

            erp_cfop = only_digits(row_value(erp_row, ["CFOP"]))

            suggestion_item = replace(item, cfop=erp_cfop or item.cfop)

            suggestion = suggest_tax_table_fast(suggestion_item, table_index, prefer_class=prefer_class)

            base = {

                "Item": item.item,

                "Produto XML": item.produto,

                "Grupo ICMS XML": item.icms_grupo,

                "CFOP XML": item.cfop,

                "CFOP ERP": erp_cfop,

                "UF Origem XML": item.uf_origem,

                "UF Destino XML": item.uf_destino,

                "cBenef XML": getattr(item, "cbenef", ""),

                "Tabela Sugerida Código": suggestion.get("codigo", ""),

                "Tabela Sugerida Id": suggestion.get("id", ""),

                "Tabela Sugerida Descrição": suggestion.get("descricao", ""),

                "Confiança Tabela (%)": suggestion.get("confianca", 0),

                "Motivo Sugestão": suggestion.get("motivo", ""),

            }

            item_divs: List[Dict[str, Any]] = []

            for label, attr, kind in FIELDS_TO_COMPARE:

                xml_value = xml_tax_value(item, attr)

                erp_value = erp_contextual_tax_value(erp_row, erp_df, attr)

                applicable_attrs = fiscal_applicable_attrs(item)

                st_attrs = {"pmvast", "vbcst", "picmsst", "predbcst", "vicmsst"}

                if attr not in applicable_attrs:

                    status, obs = "Não aplicável", f"Campo não aplicável ao grupo {item.icms_grupo or item.cst}."

                elif attr == "origem" and not COMPARE_ORIGEM_AS_DIVERGENCE:

                    sx, se = norm_origem(xml_value), norm_origem(erp_value)

                    if sx and se and sx == se:

                        status, obs = "OK", ""

                    elif sx and se and sx != se:

                        status, obs = "Não aplicável", "Origem diferente tratada como diagnóstico, não como divergência principal."

                    else:

                        status, obs = "Não aplicável", "Origem ausente/sem base confiável para comparação automática."

                elif attr == "pfcp" and COMPARE_FCP_ONLY_WHEN_XML_HAS_FCP and not xml_has_fcp(item):

                    status, obs = "Não aplicável", "XML não possui FCP calculado para este item."

                elif attr == "pfcpst" and COMPARE_FCP_ONLY_WHEN_XML_HAS_FCP and not xml_has_fcp_st(item):

                    status, obs = "Não aplicável", "XML não possui FCP ST calculado para este item."

                elif attr in {"pfcp", "pfcpst"} and COMPARE_FCP_ONLY_WHEN_ERP_EXPLICIT and is_empty(erp_value):

                    status, obs = "Não aplicável", "FCP não veio explícito em campo confiável do ERP; não usado como divergência automática."

                elif attr in st_attrs and is_empty(xml_value) and not xml_has_st(item):

                    status, obs = "Não aplicável", "Campo ST não aplicável ao grupo ICMS do XML."

                else:

                    status, obs = compare_field(label, xml_value, erp_value, kind)

                row = {**base,

                    "Produto ERP": produto_erp,

                    "Método Cruzamento": match.metodo,

                    "Confiança Cruzamento": match.confianca,

                    "Campo Tributário": label,

                    "Valor XML": fmt_num(xml_value, 4) if kind in {"percent", "money"} else clean_text(xml_value),

                    "Valor ERP": fmt_num(erp_value, 4) if kind in {"percent", "money"} else clean_text(erp_value),

                    "Status": status,

                    "Observação": obs,

                }

                result_rows.append(row)

                if status in {"Divergente", "Campo ausente no ERP", "Campo ausente no XML", "Produto não localizado"}:

                    item_divs.append(row)

                    if len(ui_rows) < MAX_UI_ROWS:

                        ui_rows.append(row)

            item_status[item.item] = "Com divergência" if item_divs else "Sem divergência"

        except Exception as exc:

            tb = traceback.format_exc()

            log(f"ERRO item {item.item or pos}: {exc}")

            err = {"Item": item.item or str(pos), "Produto XML": item.produto, "Erro": str(exc), "Traceback": tb[-3000:]}

            error_rows.append(err)

            row = {"Item": item.item or str(pos), "Produto XML": item.produto, "Produto ERP": "", "Campo Tributário": "Erro processamento",

                   "Valor XML": "", "Valor ERP": "", "Status": "Erro processamento", "Observação": str(exc)}

            result_rows.append(row)

            if len(ui_rows) < MAX_UI_ROWS:

                ui_rows.append(row)

            item_status[item.item or str(pos)] = "Erro processamento"

    result_df = pd.DataFrame(result_rows)

    errors_df = pd.DataFrame(error_rows)

    statuses = list(item_status.values())

    summary = {

        "total_produtos": len(xml_items),

        "sem_divergencia": statuses.count("Sem divergência"),

        "com_divergencia": statuses.count("Com divergência"),

        "nao_localizados": statuses.count("Produto não localizado"),

        "erros_processamento": statuses.count("Erro processamento"),

        "total_divergencias": int(result_df["Status"].isin(["Divergente", "Campo ausente no ERP", "Campo ausente no XML", "Produto não localizado", "Erro processamento"]).sum()) if not result_df.empty else 0,

    }

    return summary, ui_rows, result_rows

def compact_results(summary: Dict[str, Any], ui_rows: List[Dict[str, Any]], result_rows: List[Dict[str, Any]]) -> Dict[str, Any]:

    item_map: Dict[str, Dict[str, Any]] = {}

    divergences: List[Dict[str, Any]] = []

    statuses_bad = {"Divergente", "Campo ausente no ERP", "Campo ausente no XML", "Produto não localizado", "Erro processamento"}

    for r in result_rows:

        item = clean_text(r.get("Item")) or "?"

        if item not in item_map:

            item_map[item] = {

                "item": item,

                "produto_xml": clean_text(r.get("Produto XML")),

                "produto_erp": clean_text(r.get("Produto ERP")),

                "cfop_erp": clean_text(r.get("CFOP ERP")),

                "cbenef": clean_text(r.get("cBenef XML")),

                "tabela_codigo": clean_text(r.get("Tabela Sugerida Código")),

                "tabela_id": clean_text(r.get("Tabela Sugerida Id")),

                "tabela_descricao": clean_text(r.get("Tabela Sugerida Descrição")),

                "confianca": r.get("Confiança Tabela (%)", 0),

                "divergencias": 0,

                "status": "OK",

                "profile": {},

            }

        if clean_text(r.get("Produto ERP")):

            item_map[item]["produto_erp"] = clean_text(r.get("Produto ERP"))

        campo = clean_text(r.get("Campo Tributário"))

        if campo:

            key = campo.lower().replace("/", "_").replace(" ", "_")

            item_map[item]["profile"][key] = {

                "xml": clean_text(r.get("Valor XML")),

                "erp": clean_text(r.get("Valor ERP")),

                "status": clean_text(r.get("Status")),

            }

        if r.get("Status") in statuses_bad:

            item_map[item]["divergencias"] += 1

            item_map[item]["status"] = "Divergente"

            divergences.append({

                "item": item,

                "produto_xml": clean_text(r.get("Produto XML")),

                "produto_erp": clean_text(r.get("Produto ERP")),

                "campo": campo,

                "xml": clean_text(r.get("Valor XML")),

                "erp": clean_text(r.get("Valor ERP")),

                "status": clean_text(r.get("Status")),

                "observacao": clean_text(r.get("Observação")),

                "tabela_codigo": clean_text(r.get("Tabela Sugerida Código")),

                "tabela_id": clean_text(r.get("Tabela Sugerida Id")),

                "tabela_descricao": clean_text(r.get("Tabela Sugerida Descrição")),

                "confianca": r.get("Confiança Tabela (%)", 0),

            })

    items = sorted(item_map.values(), key=lambda x: int(x["item"]) if str(x["item"]).isdigit() else 999999)

    return {"summary": summary, "items": items, "divergences": divergences, "raw_count": len(result_rows)}
