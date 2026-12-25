"""Planilha padrão de SPT e CPT: gera, preenche em memória e lê de volta. Uso: python testes/teste_planilha_ensaios.py"""
import datetime
import importlib
import io
import sys
from pathlib import Path

import openpyxl

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
PACOTE = next(RAIZ.glob("*/planilha_ensaios.py")).parent.name
P = importlib.import_module(PACOTE + ".planilha_ensaios")


def preencher(tipo, abas, boca="acima", cab=None, dh=None, nome=None):
    wb = openpyxl.load_workbook(io.BytesIO(P.modelo(tipo, boca)))
    lin = 3 if tipo == "spt" else 4
    for aba, linhas in abas.items():
        ws = wb[aba]
        for k, t in enumerate(cab or [], 1):
            ws.cell(lin, k, t)
        if dh is not None:
            ws["B2"] = dh
        if nome:
            ws["B1"] = nome
        for i, ln in enumerate(linhas, lin + 1):
            for k, v in enumerate(ln, 1):
                ws.cell(i, k, v)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def erra(txt, dados, tipo):
    try:
        P.ler(dados, tipo)
    except P.ErroPlanilha as e:
        assert txt in str(e), e
    else:
        raise AssertionError("devia dar erro: " + txt)


# SPT: número, texto com vírgula, linha vazia no meio, duas sondagens
r = P.ler(preencher("spt", {"SP-01": [[1, 4], ["2,00", "7"], [None, None], ["3.45", 50]], "SP-02": [[1, 9]]}), "spt")
assert [x["nome"] for x in r] == ["SP-01", "SP-02"]
assert r[0]["pontos"] == [{"prof": 1, "N": 4}, {"prof": 2, "N": 7}, {"prof": 3.45, "N": 50}], r
erra("sem valores", P.modelo("spt"), "spt")
erra("célula B4: N_SPT “50/12”", preencher("spt", {"SP-01": [[1, "50/12"]]}), "spt")
erra("célula B5: falta N_SPT", preencher("spt", {"SP-01": [[1, 5], [2, None]]}), "spt")
erra("não é maior", preencher("spt", {"SP-01": [[2, 5], [1, 6]]}), "spt")
erra("data", preencher("spt", {"SP-01": [[datetime.datetime(2026, 5, 1), 5]]}), "spt")
erra("negativo", preencher("spt", {"SP-01": [[1, -5]]}), "spt")
erra("mesmo nome", preencher("spt", {"SP-01": [[1, 5]], "SP-02": [[1, 5]]}, nome="A"), "spt")
erra("Não achei as colunas", preencher("cpt", {"CPT-01": [[0, 1, 2], [1, 1, 2]]}), "spt")
erra(".xlsx", b"nada", "spt")

# CPT: fs opcional, unidade do cabeçalho, sentido da boca, cabeçalho colado junto
L = [["0,02", "1,5", 20], [0.04, 2, None]]
r = P.ler(preencher("cpt", {"CPT-01": L}, nome="C1", dh="0,5"), "cpt")
assert r == [{"nome": "C1", "dh": 0.5, "pontos": [[0.02, 1.5, 20], [0.04, 2]]}], r
assert P.ler(preencher("cpt", {"CPT-01": L}, "abaixo", dh=0.5), "cpt", "acima")[0]["dh"] == -0.5
assert P.ler(preencher("cpt", {"CPT-01": L}, "abaixo", dh=0.5), "cpt", "abaixo")[0]["dh"] == 0.5
r = P.ler(preencher("cpt", {"CPT-01": [[1, 1500, 0.02], [2, 2000, 0.03]]}, cab=["Prof. (m)", "qc (kPa)", "fs (MPa)"]), "cpt")
assert r[0]["pontos"] == [[1, 1.5, 20], [2, 2, 30]], r
r = P.ler(preencher("cpt", {"CPT-01": [["z (m)", "qc (kgf/cm²)", "fs (kPa)"], [1, 10, 5], [2, 20, 6]]}), "cpt")
assert r[0]["pontos"] == [[1, 0.980665, 5], [2, 1.96133, 6]], r
erra("sem unidade", preencher("cpt", {"CPT-01": L}, cab=["Profundidade (m)", "qc", "fs (kPa)"]), "cpt")
erra("em “psi”", preencher("cpt", {"CPT-01": L}, cab=["Profundidade (m)", "qc (psi)", "fs (kPa)"]), "cpt")
erra("duas leituras", preencher("cpt", {"CPT-01": [[1, 2, 3]]}), "cpt")
print("planilha padrão de SPT e CPT: ok")
