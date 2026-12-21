"""GEO5 Sheeting Design: ficha necessária da cortina na escavação final (equilíbrio limite, empuxo passivo reduzido).

O Sheeting Design não importa GEO5 XML (o menu File só exporta). O caminho é o mesmo que um usuário faria à mão:
1. gera o XML do Sheeting Check com uma etapa só, a escavação final até H com todos os tirantes;
2. importa no Sheeting Check e copia os dados (Edit > Copy data);
3. abre o Sheeting Design, cola num projeto novo (Edit > Paste data into new project, todos os itens);
4. no quadro Analysis, Coeff. of reduction of passive pressure = 1 / FS do passivo da entrada (o mesmo FS do
   cálculo manual), e lê a ficha necessária ("Required depth of structure in soil") no relatório em texto.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import sheeting as S
from .driver import Geo5


def caso_final(caso):
    """Uma etapa só: escava até H com todos os tirantes."""
    return dict(caso, etapas=[{"z": caso["H"], "tirantes": [t["nome"] for t in caso.get("tirantes", [])]}])


def _num(txt, rotulo):
    m = re.search(re.escape(rotulo) + r"\s*=\s*(-?[\d.,]+)", txt)
    return float(m.group(1).replace(",", ".")) if m else None


def ler_relatorio(txt):
    return {"ficha_nec": _num(txt, "Required depth of structure in soil"),
            "L_total": _num(txt, "Overall length of structure"),
            "M_max": _num(txt, "Max. value of moment"),
            "V_max": _num(txt, "Max. value of shear force"),
            "coef": _num(txt, "Coeff. of reduction of passive pressure"),
            "tipo": ("ancorada" if "anchored wall" in txt and "non-anchored" not in txt else "em balanço")}


def rodar_design(caso, dest, pasta_exe, fs_passivo, log):
    xml = dest / "sheeting_design_entrada.xml"
    S.gerar_xml(caso_final(caso), xml)
    g = Geo5("sheeting_check", pasta_exe, log=lambda *a: None).abrir()
    try:
        g.importar_xml(xml)
        g.copiar_dados()
    finally:
        g.fechar()
    d = Geo5("sheeting_design", pasta_exe, log=lambda *a: None).abrir()
    try:
        d.colar_dados_novo()
        d.abrir_analise()
        d.reducao_passivo(1.0 / fs_passivo)
        txt = d.exportar_relatorio(dest / "sheeting_design_relatorio.txt")
        try:
            d.salvar_como(dest / "sheeting_design.gp1")
        except Exception as e:  # noqa: BLE001
            log(f"    (não salvou o .gp1: {e})")
    finally:
        d.fechar()
    r = ler_relatorio(Path(txt).read_text(encoding="utf-8-sig"))
    r["fs_passivo"] = fs_passivo
    return r
