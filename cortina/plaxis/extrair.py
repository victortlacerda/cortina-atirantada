"""Extrai do PLAXIS 2D Output os resultados de um caso calculado e grava <pasta>/resultados.json.

Por fase: deslocamentos, momento, cortante e normal da estaca (placa), força em cada tirante (âncora) e no
bulbo, recalque da superfície atrás da cortina e deslocamento total máximo. Da fase Safety: FS = ΣMsf.
[não testado] no PLAXIS real: nomes dos tipos de resultado de placa, âncora e embedded beam. Cada leitura tenta
as grafias conhecidas, falha sozinha (o resto continua) e registra o que faltou. Placa por metro (kN·m/m);
âncora com Lspacing: força por tirante (kN), como no tutorial 7 da Bentley.
"""
from __future__ import annotations

import json
import os
import time

from .api import conectar, nome_de, opcional, tentar, valor


def _lista(x):
    x = valor(x)
    if isinstance(x, str):   # elemento inativa na fase: o Output devolve texto, não números
        raise ValueError(f"sem resultado numérico ({x[:40]!r})")
    try:
        return [float(valor(v)) for v in x]
    except TypeError:
        return [float(x)]


class Extrator:
    def __init__(self, g_i, g_o, log):
        self.g_i, self.g_o, self.log = g_i, g_o, log
        self.RT = g_o.ResultTypes

    def tipo(self, grupo, *nomes):
        G = tentar(self.log, f"grupo {grupo}", *[lambda n=n: getattr(self.RT, n) for n in
                                                  (grupo if isinstance(grupo, tuple) else (grupo,))])
        return tentar(self.log, f"{grupo}.{nomes[0]}", *[lambda n=n: getattr(G, n) for n in nomes])

    def ler(self, obj, fase, tipo, loc="node"):
        g = self.g_o
        if obj is None:
            return _lista(tentar(self.log, "getresults solo", lambda: g.getresults(fase, tipo, loc)))
        return _lista(tentar(self.log, "getresults objeto", lambda: g.getresults(obj, fase, tipo, loc),
                             lambda: g.getresults(obj, fase, tipo)))

    def objetos(self, colecoes, base):
        for col in colecoes:
            try:
                itens = list(getattr(self.g_o, col))
            except Exception:  # noqa: BLE001
                continue
            achados = [it for it in itens if nome_de(it) == base or nome_de(it).startswith(base + "_")]
            if achados:
                return achados
        return []

    # ---------------------------------------------------------------- blocos
    def parede_placa(self, fase, nome_placa):
        objs = self.objetos(("Plates",), nome_placa)
        if not objs:
            raise RuntimeError(f"placa {nome_placa} não encontrada no Output")
        dados = {k: [] for k in ("y", "ux", "uy", "M", "Q", "N")}
        tipos = {"y": ("Y",), "ux": ("Ux",), "uy": ("Uy",), "M": ("M2D", "M"), "Q": ("Q2D", "Q"),
                 "N": ("Nx2D", "N2D", "N")}
        for o in objs:
            cols = {k: self.ler(o, fase, self.tipo("Plate", *v)) for k, v in tipos.items()}
            for k in dados:
                dados[k] += cols[k]
        return _ordenar(dados, "y")

    def parede_nos(self, fase, x0, ymin):
        X = self.ler(None, fase, self.tipo("Soil", "X"))
        Y = self.ler(None, fase, self.tipo("Soil", "Y"))
        UX = self.ler(None, fase, self.tipo("Soil", "Ux"))
        UY = self.ler(None, fase, self.tipo("Soil", "Uy"))
        d = {"y": [], "ux": [], "uy": []}
        for x, y, ux, uy in zip(X, Y, UX, UY):
            if abs(x - x0) < 1e-3 and y >= ymin - 1e-6:
                d["y"].append(y); d["ux"].append(ux); d["uy"].append(uy)
        return _ordenar(d, "y")

    def superficie(self, fase, x0, ytopo, tras=None):
        X = self.ler(None, fase, self.tipo("Soil", "X"))
        Y = self.ler(None, fase, self.tipo("Soil", "Y"))
        UY = self.ler(None, fase, self.tipo("Soil", "Uy"))
        UT = self.ler(None, fase, self.tipo("Soil", "Utot"))
        d = {"x": [], "uy": []}
        for x, y, uy in zip(X, Y, UY):
            yt = ytopo if not tras else _y_ter(tras, x)
            if abs(y - yt) < 1e-3 and x >= x0 - 1e-6:
                d["x"].append(x); d["uy"].append(uy)
        return _ordenar(d, "x"), max(abs(u) for u in UT) if UT else None

    def forca_ancora(self, fase, nome):
        objs = self.objetos(("NodeToNodeAnchors", "Anchors"), nome)
        if not objs:
            raise RuntimeError(f"âncora {nome} não encontrada")
        v = self.ler(objs[0], fase, self.tipo(("NodeToNodeAnchor", "Anchor"), "AnchorForce2D", "N", "AnchorForce"))
        return max(v, key=abs)

    def forca_bulbo(self, fase, nome):
        objs = self.objetos(("EmbeddedBeams", "EmbeddedBeamRows"), nome)
        if not objs:
            raise RuntimeError(f"bulbo {nome} não encontrado")
        v = self.ler(objs[0], fase, self.tipo(("EmbeddedBeam", "EmbeddedBeamRow"), "N2D", "N", "Nx2D"))
        return max(v, key=abs)


def curva_msf(g_o, ex, caso, log):
    """Curva ΣMsf × deslocamento total na fase Safety: um ponto por passo guardado (MaxStepsStored).
    Ponto de controle: topo da estaca, no solo logo atrás dela. [não testado no PLAXIS real]"""
    par = caso["parede"]
    pt = (par["x"] + par.get("largura", 0.0) + 0.25, par["topo"] - 0.25)
    seg = [f for f in g_o.Phases if str(valor(f.Identification)).split(" [")[0].strip().endswith("safety")]
    if not seg:
        return None
    utot = ex.tipo("Soil", "Utot")
    curva = {"ponto": pt, "msf": [], "u_mm": []}
    passos = list(seg[-1].Steps)
    # o Output só tem resultado nos passos guardados (MaxStepsStored); nos outros o PLAXIS responde
    # "Invalid step or phase" e cada tentativa custa tempo. Para depois de 5 falhas seguidas (ou 60 s)
    # e lê só o último passo (o do FS).
    t0, falhas, lidos = time.time(), 0, set()

    def ler(st):
        try:
            u = float(g_o.getsingleresult(st, utot, pt))
        except Exception:  # noqa: BLE001
            return False
        msf = opcional(log, "ΣMsf do passo", lambda: float(valor(st.Reached.SumMsf)),
                       lambda: float(valor(st.Info.SumMsf)))
        if msf is None:
            return False
        curva["msf"].append(msf)
        curva["u_mm"].append(abs(u) * 1000)
        return True
    for k, st in enumerate(passos):
        if falhas >= 5 or time.time() - t0 > 60:
            log.append(f"curva ΣMsf: {len(curva['msf'])} de {len(passos)} passos lidos; os demais não foram "
                       "guardados pelo PLAXIS (leitura interrompida para não demorar)")
            break
        lidos.add(k)
        falhas = 0 if ler(st) else falhas + 1
    if passos and len(passos) - 1 not in lidos:
        ler(passos[-1])
    return curva if curva["msf"] else None


def _ordenar(d, chave):
    idx = sorted(range(len(d[chave])), key=lambda i: d[chave][i])
    return {k: [v[i] for i in idx] for k, v in d.items()}


def extrair_caso(s_i, g_i, senha, pasta, host="localhost"):
    info = json.load(open(os.path.join(pasta, "modelo_info.json"), encoding="utf-8"))
    caso, nomes, log = info["caso"], info["nomes"], []
    saida = {"id": info["id"], "caso": caso, "FS": info.get("FS"), "fases": [], "faltou": []}
    tentar(log, "abrir projeto", lambda: s_i.open(info["projeto"]))
    g_i.gotostages()
    fases_in = list(g_i.Phases)
    # FS lido de novo do Input
    for f in fases_in:
        if str(valor(f.Identification)).split(" [")[0].strip().endswith("safety"):
            fs = opcional(log, "SumMsf", lambda f=f: float(valor(f.Reached.SumMsf)))
            if fs:
                saida["FS"] = fs
    # abre o Output na última fase CALCULADA (CalculationResult = 1); a Safety pode ter falhado
    calc = [f for f in fases_in[1:] if str(valor(getattr(f, "CalculationResult", ""))) in ("1", "OK", "True")]
    if not calc:
        raise RuntimeError("nenhuma fase calculada neste projeto: rode o cálculo de novo")
    porta = int(valor(tentar(log, "abrir Output", lambda: g_i.view(calc[-1]))))
    s_o, g_o = conectar(porta, senha, host)
    ex = Extrator(g_i, g_o, log)
    par = caso["parede"]
    for f in g_o.Phases:
        # o Output devolve "F07_safety [Phase_7]": tira o sufixo antes de comparar
        ident = str(valor(f.Identification)).split(" [")[0].strip()
        if ident.lower().startswith("initial") or ident.endswith("safety"):
            continue
        reg = {"nome": ident, "tirantes": {}, "bulbos": {}}

        def bloco(rotulo, fn):
            try:
                return fn()
            except Exception as e:  # noqa: BLE001
                saida["faltou"].append(f"{ident} | {rotulo}: {str(e)[:200]}")
                return None
        reg["parede"] = bloco("placa", lambda: ex.parede_placa(f, nomes["placa"]))
        sup = bloco("superfície", lambda: ex.superficie(f, par["x"] + par.get("largura", 0.0), caso["contorno"][3],
                                                                 caso.get("terreno_tras")))
        if sup:
            reg["superficie"], reg["utot_max"] = sup
        for t, n in nomes.get("tirantes", {}).items():
            v = bloco(f"âncora {t}", lambda n=n: ex.forca_ancora(f, n["ancora"]))
            if v is not None:
                reg["tirantes"][t] = v
            v = bloco(f"bulbo {t}", lambda n=n: ex.forca_bulbo(f, n["bulbo"]))
            if v is not None:
                reg["bulbos"][t] = v
        saida["fases"].append(reg)
    try:
        saida["curva_msf"] = curva_msf(g_o, ex, caso, log)
    except Exception as e:  # noqa: BLE001
        saida["faltou"].append(f"curva ΣMsf: {str(e)[:200]}")
    saida["prints"] = exportar_prints(g_o, pasta, log)
    saida["log_api"] = log
    with open(os.path.join(pasta, "resultados.json"), "w", encoding="utf-8") as fh:
        json.dump(saida, fh, ensure_ascii=False, indent=1)
    return saida




def exportar_prints(g_o, pasta, log):
    """Imagens do próprio Output (deslocamento total por fase e mecanismo na Safety). [não testado no PLAXIS real]

    Usa o gráfico aberto no Output (g_o.Plots): troca a fase e o tipo de resultado e exporta PNG. Cada passo tenta
    as grafias conhecidas; se nada funcionar, a memória fica só com os desenhos do programa."""
    destino = os.path.join(pasta, "figuras")
    os.makedirs(destino, exist_ok=True)
    plot = opcional(log, "gráfico do Output", lambda: g_o.Plots[-1], lambda: g_o.Plots[0], lambda: list(g_o.Plots)[0])
    if plot is None:
        return []
    fases = []
    for f in g_o.Phases:
        ident = str(valor(f.Identification)).split(" [")[0].strip()
        if not ident.lower().startswith("initial"):
            fases.append((ident, f))
    if not fases:
        return []
    normais = [x for x in fases if not x[0].endswith("safety")]
    seg = [x for x in fases if x[0].endswith("safety")]
    escolha = []
    if normais:
        idx = sorted({0, len(normais) // 2, len(normais) - 1})
        escolha += [(normais[i], ("Utot",), "deslocamento total |u|") for i in idx]
    if seg:
        escolha.append((seg[-1], ("dUtot", "IncrementalUtot", "Utot"), "incremento de deslocamento (mecanismo de ruptura)"))
    saida = []
    for (ident, f), nomes, rot in escolha:
        arq = os.path.join(destino, f"plaxis_output_{ident}.png")

        def _um(f=f, nomes=nomes, arq=arq):
            tentar(log, "fase do gráfico", lambda: setattr(plot, "Phase", f), lambda: plot.setproperties("Phase", f))
            rt = tentar(log, "tipo de resultado", *[lambda n=n: getattr(g_o.ResultTypes.Soil, n) for n in nomes])
            tentar(log, "resultado do gráfico", lambda: setattr(plot, "ResultType", rt),
                   lambda: plot.setproperties("ResultType", rt))
            tentar(log, "exportar imagem", lambda: plot.export(arq, 1600, 1000), lambda: plot.export(arq))
            if not os.path.exists(arq):
                raise RuntimeError("o Output não gravou a imagem")
            return arq
        if opcional(log, f"print {ident}", _um):
            saida.append({"arquivo": arq, "legenda": f"PLAXIS 2D Output, fase {ident}: {rot}"})
    return saida


def _y_ter(tras, x):
    for (x0, y0), (x1, y1) in zip(tras, tras[1:]):
        if x0 - 1e-9 <= x <= x1 + 1e-9 and x1 > x0:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return tras[-1][1]
