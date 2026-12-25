"""Planilha padrão (.xlsx) de sondagem SPT e de ensaio CPT: gera o modelo vazio e lê o arquivo preenchido.

O mesmo arquivo é usado em todos os apps que recebem SPT ou CPT; ao mudar um, copie para os outros. Cada aba é um
ensaio. As colunas são achadas pelo cabeçalho, com a unidade entre parênteses. O leitor não completa nem corrige
valor: célula que não é número vira erro com o endereço dela.
"""
from __future__ import annotations

import base64
import binascii
import datetime
import io
import math
import re
import unicodedata

TIPO_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
NOME_MODELO = {"spt": "planilha_padrao_SPT.xlsx", "cpt": "planilha_padrao_CPT.xlsx"}
KPA = {"kpa": 1.0, "mpa": 1000.0, "kgf/cm2": 98.0665, "tf/m2": 9.80665, "bar": 100.0}
METRO = {"m": 1.0, "cm": 0.01}
COLUNAS = {   # chave: (nomes aceitos no cabeçalho, unidades aceitas, unidade em que o app trabalha)
    "prof": (("profundidade", "prof", "prof.", "z"), METRO, "m"),
    "N": (("n_spt", "nspt", "n spt", "spt", "n"), None, None),
    "qc": (("qc", "q_c", "resistencia de ponta", "resistencia de ponta qc"), KPA, "mpa"),
    "fs": (("fs", "f_s", "atrito lateral", "atrito lateral fs"), KPA, "kpa"),
}
PRECISA = {"spt": ("prof", "N"), "cpt": ("prof", "qc")}
USA = {"spt": ("prof", "N"), "cpt": ("prof", "qc", "fs")}
ROTULO = {"prof": "profundidade", "N": "N_SPT", "qc": "qc", "fs": "fs"}


class ErroPlanilha(ValueError):
    pass


def _openpyxl():
    try:
        import openpyxl
    except ImportError:
        raise ErroPlanilha("Falta a biblioteca openpyxl. Instale com: pip install openpyxl") from None
    return openpyxl


# ------------------------------------------------------------------ modelo
def modelo(tipo, boca="acima"):
    """Bytes da planilha padrão. boca (só CPT): sentido positivo da cota da boca no app, 'acima' ou 'abaixo' do terreno."""
    X = _openpyxl()
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    wb = X.Workbook()
    neg, cab = Font(bold=True), PatternFill("solid", fgColor="DCE6F2")
    traco = Side(style="thin", color="B9C2CB")
    borda = Border(left=traco, right=traco, top=traco, bottom=traco)
    if tipo == "spt":
        nomes, topo = ("SP-01", "SP-02", "SP-03"), [("Nome da sondagem", None)]
        colunas = ["Profundidade (m)", "N_SPT (golpes/30 cm)"]
        texto = ["Planilha padrão de sondagem SPT", "",
                 "1. Cada aba é uma sondagem. Preencha a SP-01. As outras são opcionais; abas vazias são ignoradas.",
                 "2. Cole as profundidades e os N_SPT a partir da linha logo abaixo do cabeçalho.",
                 "3. Profundidade em metros, medida do mesmo nível em que começa a primeira camada de solo no programa.",
                 "4. N_SPT é a soma dos golpes dos 30 cm finais. Um valor como 50/12 não é aceito: escreva o N que você adota.",
                 "5. Se houver mais de uma sondagem preenchida, o programa pergunta qual usar.",
                 "6. Para mais sondagens, duplique uma aba."]
    else:
        nomes = ("CPT-01", "CPT-02", "CPT-03")
        topo = [("Nome do ensaio", None), (f"Boca do ensaio {boca} do terreno (m)", 0)]
        colunas = ["Profundidade (m)", "qc (MPa)", "fs (kPa)"]
        outro = "abaixo" if boca == "acima" else "acima"
        texto = ["Planilha padrão de ensaio CPT", "",
                 "1. Cada aba é um ensaio. Preencha a CPT-01. As outras são opcionais; abas vazias são ignoradas.",
                 "2. Cole as leituras a partir da linha logo abaixo do cabeçalho, com a profundidade crescente.",
                 "3. Profundidade em metros, medida da boca do ensaio.",
                 "4. Se as suas leituras estão em outra unidade, troque a unidade no cabeçalho: qc e fs aceitam MPa, kPa, "
                 "kgf/cm², tf/m² ou bar.",
                 "5. fs é o atrito lateral. Pode ficar vazio, a não ser que o método escolhido no programa use fs.",
                 f"6. Boca do ensaio: positivo {boca} do terreno, negativo {outro}. Zero quando o ensaio começou no terreno.",
                 "7. Para mais ensaios, duplique uma aba."]
    for i, nome in enumerate(nomes):
        ws = wb.active if i == 0 else wb.create_sheet()
        ws.title = nome
        for r, (rot, v) in enumerate(topo, 1):
            ws.cell(r, 1, rot).font = neg
            c = ws.cell(r, 2, nome if v is None else v)
            c.border = borda
            c.alignment = Alignment(horizontal="left")
        lin = len(topo) + 2
        for k, rot in enumerate(colunas, 1):
            c = ws.cell(lin, k, rot)
            c.font, c.fill, c.border = neg, cab, borda
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        # coluna em formato texto: sem isso o Excel em português troca 1.5 por uma data ao colar
        for k, larg in zip("ABC", (38, 24, 16)):
            cd = ws.column_dimensions[k]
            cd.width, cd.number_format, cd.alignment = larg, "@", Alignment(horizontal="right")
        ws.freeze_panes = ws.cell(lin + 1, 1)
    ws = wb.create_sheet("Como preencher")
    ws.column_dimensions["A"].width = 110
    for r, t in enumerate(texto, 1):
        ws.cell(r, 1, t).alignment = Alignment(wrap_text=True, vertical="top")
    ws["A1"].font = Font(bold=True, size=13)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


# ------------------------------------------------------------------ leitura
def _plano(v):
    s = unicodedata.normalize("NFKD", str(v or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def _coluna(v):
    """(chave, unidade escrita) do cabeçalho, ou None."""
    if not isinstance(v, str):
        return None
    m = re.fullmatch(r"([^(\[]*?)\s*(?:[(\[]\s*([^)\]]*?)\s*[)\]])?", _plano(v))
    if not m:
        return None
    for k, (nomes, _, _) in COLUNAS.items():
        if m.group(1) in nomes:
            return k, (m.group(2) or "").replace(" ", "")
    return None


def _cabecalho(linha, tipo):
    """{chave: (índice da coluna, unidade)} se a linha tem as colunas obrigatórias."""
    r = {}
    for i, c in enumerate(linha):
        k = _coluna(c.value)
        if k and k[0] in USA[tipo]:
            if k[0] in r:
                return None
            r[k[0]] = (i, k[1])
    return r if all(k in r for k in PRECISA[tipo]) else None


def _vazia(v):
    return v is None or (isinstance(v, str) and not v.strip())


def _onde(ws, c):
    return f"aba {ws.title}, célula {c.coordinate}"


def _num(ws, c, rot, negativo=False):
    v = c.value
    if isinstance(v, (datetime.date, datetime.time)):
        raise ErroPlanilha(f"{_onde(ws, c)}: o Excel trocou o valor de {rot} por uma data. Digite o número de novo")
    if isinstance(v, bool):
        raise ErroPlanilha(f"{_onde(ws, c)}: {rot} “{v}” não é um número")
    if isinstance(v, str):
        s = v.strip().replace("\u00a0", "").replace(" ", "")
        s = s.replace(".", "").replace(",", ".") if "," in s and "." in s and s.rfind(",") > s.rfind(".") else s.replace(",", ".")
        try:
            v = float(s)
        except ValueError:
            dica = ". Escreva o N que você adota" if rot == ROTULO["N"] else ""
            raise ErroPlanilha(f"{_onde(ws, c)}: {rot} “{v}” não é um número{dica}") from None
    if not math.isfinite(v):
        raise ErroPlanilha(f"{_onde(ws, c)}: {rot} inválido")
    if v < 0 and not negativo:
        raise ErroPlanilha(f"{_onde(ws, c)}: {rot} negativo ({v:g})")
    return v


def _fatores(ws, cab):
    f = {}
    for k, (_, un) in cab.items():
        _, aceitas, alvo = COLUNAS[k]
        if aceitas is None:
            f[k] = 1.0
        elif not un and k == "prof":
            f[k] = 1.0
        elif un in aceitas:
            f[k] = aceitas[un] / aceitas[alvo]
        else:
            raise ErroPlanilha(f"aba {ws.title}: a coluna {ROTULO[k]} está " + (f"em “{un}”" if un else "sem unidade") +
                               f". Escreva no cabeçalho uma destas: {', '.join(aceitas)}")
    return f


def _aba(ws, tipo, boca):
    """Ensaio da aba; None se a aba não tem cabeçalho; pontos vazios se tem cabeçalho e nenhum valor."""
    cab, fat, nome, dh, pontos, ant = None, {}, "", 0.0, [], None
    for linha in ws.iter_rows():
        novo = _cabecalho(linha, tipo)
        if novo and not pontos:          # vale o último antes dos valores: a tabela pode ter sido colada com o dela
            cab, fat = novo, _fatores(ws, novo)
            continue
        if cab is None:
            rot = next(((i, _plano(c.value)) for i, c in enumerate(linha) if isinstance(c.value, str)), None)
            if rot and rot[0] + 1 < len(linha):
                c = linha[rot[0] + 1]
                if rot[1].startswith("nome d") and not _vazia(c.value):
                    nome = str(c.value).strip()
                elif rot[1].startswith("boca do ensaio") and not _vazia(c.value):
                    sentido = next((s for s in ("acima", "abaixo") if s in rot[1]), None)
                    v = _num(ws, c, "boca do ensaio", negativo=True)
                    if sentido is None and v:
                        raise ErroPlanilha(f"{_onde(ws, c)}: escreva no rótulo se a boca está acima ou abaixo do terreno")
                    dh = v if sentido in (None, boca) else -v       # cada app conta a boca num sentido
            continue
        cs = {k: linha[i] for k, (i, _) in cab.items() if i < len(linha)}
        cheias = {k for k, c in cs.items() if not _vazia(c.value)}
        if not cheias:
            continue
        for k in PRECISA[tipo]:
            if k not in cheias:
                raise ErroPlanilha(f"{_onde(ws, cs[k])}: falta {ROTULO[k]}. Preencha ou apague a linha")
        p = {k: _num(ws, cs[k], ROTULO[k]) for k in cheias}
        p = {k: round(v * fat[k], 9) for k, v in p.items()}
        if ant is not None and p["prof"] <= ant:
            raise ErroPlanilha(f"{_onde(ws, cs['prof'])}: a profundidade {p['prof']:g} m não é maior que a da linha anterior ({ant:g} m)")
        ant = p["prof"]
        pontos.append(p)
    return None if cab is None else {"nome": nome or ws.title, "dh": dh, "pontos": pontos}


def ler(dados, tipo, boca="acima"):
    """[{nome, dh, pontos}] das abas preenchidas. pontos: SPT [{prof, N}]; CPT [[z (m), qc (MPa), fs (kPa) se houver]]."""
    X = _openpyxl()
    try:
        wb = X.load_workbook(io.BytesIO(dados), data_only=True)
    except Exception:  # noqa: BLE001 - o openpyxl levanta vários tipos
        raise ErroPlanilha("Não consegui abrir o arquivo. Ele tem de ser uma planilha .xlsx (se for .xls, salve como .xlsx)") from None
    lidas = [r for r in (_aba(ws, tipo, boca) for ws in wb.worksheets) if r]
    if not lidas:
        raise ErroPlanilha("Não achei as colunas " + ("Profundidade (m) e N_SPT" if tipo == "spt" else "Profundidade (m), qc (MPa) e fs (kPa)") +
                           " em nenhuma aba. Use a planilha padrão")
    cheias = [r for r in lidas if r["pontos"]]
    if not cheias:
        raise ErroPlanilha("A planilha está sem valores")
    nomes = [r["nome"] for r in cheias]
    for r in cheias:
        if nomes.count(r["nome"]) > 1:
            raise ErroPlanilha(f"Duas abas têm o mesmo nome de ensaio: {r['nome']}")
        if tipo == "cpt":
            if len(r["pontos"]) < 2:
                raise ErroPlanilha(f"{r['nome']}: o ensaio precisa de pelo menos duas leituras")
            r["pontos"] = [[p["prof"], p["qc"]] + ([p["fs"]] if "fs" in p else []) for p in r["pontos"]]
    return cheias


def ler_base64(texto, tipo, boca="acima"):
    """O arquivo como a página envia (base64)."""
    try:
        dados = base64.b64decode(texto or "", validate=True)
    except (binascii.Error, ValueError, TypeError):
        raise ErroPlanilha("O arquivo não chegou inteiro. Escolha a planilha de novo") from None
    return ler(dados, tipo, boca)
