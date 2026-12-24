"""Interpretador rápido de uma análise já calculada no PLAXIS 2D: só o que o dimensionamento usa.

Lê do PLAXIS Output, por fase:
  - estaca/parede (placa vertical): deslocamento horizontal, momento, cortante (força horizontal) e normal;
  - empuxos nas interfaces da parede: pressão efetiva e total, atrás e na frente, e a resultante;
  - força em cada tirante (node-to-node ou fixed-end anchor; se não houver âncora, embedded beam);
  - deslocamentos: da parede, recalque da superfície atrás dela e |u| máximo do modelo;
  - FS (ΣMsf) das fases de segurança, se houver.
Grava gráficos (legenda fora das curvas, máximo marcado com ponto e profundidade z), tabelas CSV e um resumo
em HTML, que abre no navegador.

Uso:  interpretar_plaxis.py [projeto.p2dx] [--espacamento S] [--porta-input 10000] [--porta-output 10001]
Sem projeto: usa o que está aberto no PLAXIS (Input em 10000 ou o Output em 10001). Se o PLAXIS estiver fechado
(ou sem o servidor de scripts), pede o .p2dx e abre o PLAXIS Input com o servidor ligado.
z = profundidade a partir do topo da parede. Placas do PLAXIS 2D são por metro; com --espacamento S
(distância entre estacas, m) os valores também saem por estaca (× S).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import getpass
import html
import math
import os
import secrets
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PLAXIS_EXE = r"C:\Program Files\Bentley\Plaxis2D\Plaxis2DXInput.exe"
SITE_PLAXIS = r"C:\ProgramData\Seequent\PLAXIS Python Distribution V3\python\Lib\site-packages"
LOG: list[str] = []


# ------------------------------------------------------------------ ajudantes da API (como em cortina/plaxis/api.py)
def valor(x):
    return getattr(x, "value", x)


def nome_de(o):
    try:
        return str(valor(o.Name))
    except Exception:  # noqa: BLE001
        return str(o)


def tentar(rotulo, *opcoes):
    erros = []
    for i, fn in enumerate(opcoes):
        try:
            r = fn()
            if i:
                LOG.append(f"{rotulo}: opção {i + 1}")
            return r
        except Exception as e:  # noqa: BLE001
            erros.append(f"{type(e).__name__}: {e}"[:160])
    raise RuntimeError(f"{rotulo}: nenhuma opção funcionou -> " + " | ".join(erros))


def opcional(rotulo, *opcoes):
    try:
        return tentar(rotulo, *opcoes)
    except RuntimeError as e:
        LOG.append(f"[ignorado] {e}"[:400])
        return None


def lista(x):
    x = valor(x)
    if isinstance(x, str):  # elemento inativo na fase: o Output devolve texto
        raise ValueError(f"sem resultado numérico ({x[:40]!r})")
    try:
        return [float(valor(v)) for v in x]
    except TypeError:
        return [float(x)]


def br(x, n=1):
    if x is None:
        return "-"
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def senha_salva(arg):
    if arg:
        p = Path(arg)
        return p.read_text(encoding="utf-8").strip() if p.exists() else arg
    if os.environ.get("PLAXIS_PASSWORD"):
        return os.environ["PLAXIS_PASSWORD"]
    for p in (AQUI / "senha_plaxis.txt", AQUI.parent / "windows" / "senha_plaxis.txt"):
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
    return None


def porta_aberta(host, porta, espera=1.0):
    import socket
    try:
        with socket.create_connection((host, porta), timeout=espera):
            return True
    except OSError:
        return False


AJUDA_SERVIDOR = """
Para ligar o servidor de scripts no PLAXIS 2D Input aberto:
  menu Expert > Configure remote scripting server > marque "Enable" (porta {porta}) e defina a senha.
  A mesma senha deve estar em interpretador_plaxis\\senha_plaxis.txt (ou digite quando o interpretador pedir).
Ou feche o PLAXIS e rode o interpretador de novo: ele abre o PLAXIS já com o servidor ligado."""


def escolher_projeto():
    """Janela para escolher o .p2dx (ou digitar o caminho, se não houver janela)."""
    try:
        import tkinter as tk
        from tkinter import filedialog
        r = tk.Tk()
        r.withdraw()
        r.attributes("-topmost", True)
        arq = filedialog.askopenfilename(title="Projeto do PLAXIS 2D já calculado",
                                         filetypes=[("PLAXIS 2D", "*.p2dx"), ("Todos", "*.*")])
        r.destroy()
    except Exception:  # noqa: BLE001
        arq = input("Caminho do projeto .p2dx: ").strip().strip('"')
    if not arq:
        raise SystemExit("Nenhum projeto escolhido.")
    return arq


def abrir_plaxis(args, senha):
    """Abre o PLAXIS 2D Input com o servidor de scripts ligado (como o botão dos outros programas) e espera a porta."""
    import subprocess
    import time
    exe = Path(args.plaxis_exe)
    if not exe.exists():
        raise SystemExit(f"Não achei o PLAXIS 2D Input em {exe}.\nIndique o executável com --plaxis-exe "
                         "\"C:\\...\\Plaxis2DXInput.exe\" ou abra o PLAXIS e ligue o servidor de scripts." +
                         AJUDA_SERVIDOR.format(porta=args.porta_input))
    print(f"O PLAXIS 2D não está com o servidor de scripts ligado na porta {args.porta_input}.")
    print(f"Abrindo {exe.name} com o servidor ligado (porta {args.porta_input})... pode levar até 2 minutos.")
    cmd = [str(exe), f"--AppServerPort={args.porta_input}", f"--AppServerPassword={senha}"]
    fl = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    try:
        subprocess.Popen(cmd, creationflags=fl | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0), close_fds=True)
    except OSError:
        subprocess.Popen(cmd, creationflags=fl, close_fds=True)
    t0 = time.time()
    while time.time() - t0 < args.espera:
        if porta_aberta(args.host, args.porta_input):
            time.sleep(3)  # a porta abre um pouco antes do servidor aceitar comandos
            return
        time.sleep(2)
    raise SystemExit(f"O PLAXIS abriu mas a porta {args.porta_input} não respondeu em {args.espera} s "
                     "(licença? janela de aviso aberta?)." + AJUDA_SERVIDOR.format(porta=args.porta_input))


def novo_servidor(args, porta, senha, rotulo):
    from plxscripting.easy import new_server
    try:
        return new_server(args.host, porta, password=senha)
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        dica = ("A senha não confere com a do servidor de scripts do PLAXIS."
                if any(k in msg.lower() for k in ("password", "senha", "decrypt", "unauthor", "401", "403", "invalid"))
                else "O servidor de scripts respondeu com erro.")
        raise SystemExit(f"Não consegui conversar com o PLAXIS {rotulo} na porta {porta}: {msg[:300]}\n{dica}" +
                         AJUDA_SERVIDOR.format(porta=porta))


def conectar(args):
    """Acha o PLAXIS (Input aberto, Output aberto ou abre o Input) e devolve
    (g_i ou None, g_o, nome do projeto, pasta do projeto ou None)."""
    projeto = args.projeto
    salva = senha_salva(args.senha)
    in_ok = porta_aberta(args.host, args.porta_input)
    out_ok = (not in_ok and not projeto) and porta_aberta(args.host, args.porta_output)
    if in_ok or out_ok:
        senha = salva or getpass.getpass("Senha do servidor de scripts do PLAXIS 2D (a que está em Expert > "
                                         "Configure remote scripting server): ")
    else:
        senha = salva or secrets.token_hex(8)  # o próprio interpretador abre o PLAXIS com esta senha
        if not projeto:
            print("O PLAXIS 2D não está aberto com o servidor de scripts. Escolha o projeto já calculado.")
            projeto = escolher_projeto()
        abrir_plaxis(args, senha)
        in_ok = True
    g_i = g_o = None
    if in_ok:
        s_i, g_i = novo_servidor(args, args.porta_input, senha, "Input")
        if projeto:
            print(f"Abrindo {projeto} no PLAXIS Input...")
            tentar("abrir projeto", lambda: s_i.open(str(Path(projeto).resolve())))
        opcional("modo fases", lambda: g_i.gotostages())
        try:
            fases = list(g_i.Phases)
        except Exception:  # noqa: BLE001
            fases = []
        if len(fases) < 2 and not projeto:
            print("O PLAXIS Input está aberto, mas sem projeto com fases. Escolha o projeto já calculado.")
            projeto = escolher_projeto()
            tentar("abrir projeto", lambda: s_i.open(str(Path(projeto).resolve())))
            opcional("modo fases", lambda: g_i.gotostages())
            fases = list(g_i.Phases)
        calc = [f for f in fases[1:] if str(valor(getattr(f, "CalculationResult", ""))) in ("1", "OK", "True")]
        if not calc:
            print("Aviso: nenhuma fase aparece como calculada; vou tentar ler assim mesmo.")
        alvo = (calc or fases[1:] or fases)[-1]
        print("Abrindo o PLAXIS Output...")
        porta = opcional("abrir Output", lambda: int(valor(g_i.view(alvo))))
        if porta:
            _, g_o = novo_servidor(args, porta, senha, "Output")
    if g_o is None:
        if not porta_aberta(args.host, args.porta_output):
            raise SystemExit("Não consegui abrir o PLAXIS Output pelo Input, nem achar um Output aberto na porta "
                             f"{args.porta_output}. Calcule o projeto e rode de novo.")
        _, g_o = novo_servidor(args, args.porta_output, senha, "Output")
    nome = Path(projeto).stem if projeto else None
    if not nome:
        for fn in (lambda: valor(g_o.Project.Title), lambda: valor(g_i.Project.Title), lambda: valor(g_o.Project.Filename)):
            try:
                t = str(fn()).strip()
                if t:
                    nome = Path(t).stem
                    break
            except Exception:  # noqa: BLE001
                pass
    pasta = Path(projeto).resolve().parent if projeto else None
    return g_i, g_o, (nome or "projeto_plaxis"), pasta


# ------------------------------------------------------------------ extração
class Leitor:
    def __init__(self, g_o):
        self.g = g_o
        self.RT = g_o.ResultTypes

    def tipo(self, grupos, *nomes):
        grupos = grupos if isinstance(grupos, tuple) else (grupos,)
        G = tentar(f"grupo {grupos[0]}", *[lambda n=n: getattr(self.RT, n) for n in grupos])
        return tentar(f"{grupos[0]}.{nomes[0]}", *[lambda n=n: getattr(G, n) for n in nomes])

    def ler(self, obj, fase, tipo):
        g = self.g
        if obj is None:
            return lista(tentar("getresults", lambda: g.getresults(fase, tipo, "node")))
        return lista(tentar("getresults objeto", lambda: g.getresults(obj, fase, tipo, "node"),
                            lambda: g.getresults(obj, fase, tipo)))

    def colecao(self, *nomes):
        for n in nomes:
            try:
                itens = list(getattr(self.g, n))
            except Exception:  # noqa: BLE001
                continue
            if itens:
                return itens
        return []


def nome_fase(f):
    return str(valor(f.Identification)).split(" [")[0].strip()


def eh_seguranca(f):
    t = str(valor(getattr(f, "DeformCalcType", "")) if hasattr(f, "DeformCalcType") else "").lower()
    n = nome_fase(f).lower()
    return "safety" in t or any(k in n for k in ("safety", "segur", "fs", "msf"))


def achar_parede(L, fase):
    """Placa vertical mais longa (agrupa os trechos de placa pela posição x)."""
    plates = L.colecao("Plates")
    tX, tY = L.tipo("Plate", "X"), L.tipo("Plate", "Y")
    grupos = {}
    for o in plates:
        try:
            X, Y = L.ler(o, fase, tX), L.ler(o, fase, tY)
        except Exception:  # noqa: BLE001
            continue
        if not X or max(X) - min(X) > 0.1 or max(Y) - min(Y) < 0.5:
            continue  # trecho horizontal ou inclinado: não é a parede
        x = round(sum(X) / len(X), 1)
        g = grupos.setdefault(x, {"objs": [], "ymin": 1e9, "ymax": -1e9})
        g["objs"].append(o)
        g["ymin"], g["ymax"] = min(g["ymin"], min(Y)), max(g["ymax"], max(Y))
    if not grupos:
        return None
    x, g = max(grupos.items(), key=lambda kv: kv[1]["ymax"] - kv[1]["ymin"])
    g["x"] = x
    if len(grupos) > 1:
        LOG.append(f"{len(grupos)} placas verticais; usada a mais longa, em x = {x}")
    return g


def media_por_z(z, *cols):
    """Junta nós repetidos (mesmo z) pela média e ordena do topo para baixo."""
    acc = {}
    for i, zz in enumerate(z):
        k = round(zz, 4)
        a = acc.setdefault(k, [0, [0.0] * len(cols)])
        a[0] += 1
        for j, c in enumerate(cols):
            a[1][j] += c[i]
    zs = sorted(acc)
    return [zs] + [[acc[k][1][j] / acc[k][0] for k in zs] for j in range(len(cols))]


def perfil_parede(L, fase, par, ytopo):
    tipos = {"Y": ("Y",), "ux": ("Ux",), "M": ("M2D", "M"), "Q": ("Q2D", "Q"), "N": ("Nx2D", "N2D", "N")}
    d = {k: [] for k in tipos}
    for o in par["objs"]:
        cols = {k: L.ler(o, fase, L.tipo("Plate", *v)) for k, v in tipos.items()}
        n = min(len(v) for v in cols.values())
        for k in d:
            d[k] += cols[k][:n]
    z = [ytopo - y for y in d["Y"]]
    # nós de elementos vizinhos repetem z com M/Q diferentes: mantém os dois (ordenados), sem média
    idx = sorted(range(len(z)), key=lambda i: z[i])
    return {"z": [z[i] for i in idx], "ux": [d["ux"][i] * 1000 for i in idx], "M": [d["M"][i] for i in idx],
            "Q": [d["Q"][i] for i in idx], "N": [d["N"][i] for i in idx]}


def empuxos(L, fase, par, ytopo):
    """Pressões normais nas interfaces da parede, por lado. Compressão positiva (o PLAXIS dá negativa)."""
    tX, tY = L.tipo("Interface", "X"), L.tipo("Interface", "Y")
    t_ef = L.tipo("Interface", "InterfaceEffectiveNormalStress", "EffectiveNormalStress", "SigmaNEffective", "SigmaN_eff")
    t_tot = opcional("tensão normal total", lambda: L.tipo("Interface", "InterfaceTotalNormalStress",
                                                             "TotalNormalStress", "SigmaNTotal", "SigmaN"))
    lados = {}
    for o in L.colecao("Interfaces"):
        try:
            X, Y = L.ler(o, fase, tX), L.ler(o, fase, tY)
            if not X or max(abs(x - par["x"]) for x in X) > 0.15 or max(Y) < par["ymin"] - 0.01:
                continue
            ef = L.ler(o, fase, t_ef)
            tot = L.ler(o, fase, t_tot) if t_tot is not None else [float("nan")] * len(ef)
        except Exception:  # noqa: BLE001 - interface inativa na fase
            continue
        nm = nome_de(o).lower()
        lado = "neg" if "neg" in nm else "pos"
        d = lados.setdefault(lado, {"z": [], "ef": [], "tot": []})
        n = min(len(Y), len(ef), len(tot))
        d["z"] += [ytopo - y for y in Y[:n]]
        d["ef"] += [-v for v in ef[:n]]
        d["tot"] += [-v for v in tot[:n]]
    out = {}
    for lado, d in lados.items():
        z, ef, tot = media_por_z(d["z"], d["ef"], d["tot"])
        out[lado] = {"z": z, "ef": ef, "tot": tot, "E_ef": integrar(z, ef), "E_tot": integrar(z, tot),
                     "z_E": centroide(z, ef)}
    return out


def integrar(z, p):
    s = 0.0
    for i in range(1, len(z)):
        if any(map(math.isnan, (p[i], p[i - 1]))):
            return None
        s += (p[i] + p[i - 1]) / 2 * (z[i] - z[i - 1])
    return s


def centroide(z, p):
    a = m = 0.0
    for i in range(1, len(z)):
        dz = z[i] - z[i - 1]
        a += (p[i] + p[i - 1]) / 2 * dz
        m += (p[i] + p[i - 1]) / 2 * dz * (z[i] + z[i - 1]) / 2
    return m / a if a else None


def tirantes(L, fase, par, ytopo):
    """Força em cada tirante: âncoras (node-to-node, fixed-end); sem âncora, embedded beams."""
    res = []
    for col, grupo, forcas in ((("NodeToNodeAnchors",), ("NodeToNodeAnchor", "Anchor"), ("AnchorForce2D", "N", "AnchorForce")),
                               (("FixedEndAnchors",), ("FixedEndAnchor",), ("AnchorForce2D", "N", "AnchorForce")),
                               (("EmbeddedBeamRows", "EmbeddedBeams"), ("EmbeddedBeamRow", "EmbeddedBeam"), ("Nx2D", "N2D", "N"))):
        if res and col[0].startswith("Embedded"):
            break  # o tirante já está nas âncoras; o bulbo (embedded) não entra
        for o in L.colecao(*col):
            try:
                X, Y = L.ler(o, fase, L.tipo(grupo, "X")), L.ler(o, fase, L.tipo(grupo, "Y"))
                F = L.ler(o, fase, L.tipo(grupo, *forcas))
            except Exception:  # noqa: BLE001 - inativo na fase
                continue
            if not F:
                continue
            i0 = min(range(len(X)), key=lambda i: abs(X[i] - par["x"]))  # extremidade junto à parede
            ia = max(range(len(X)), key=lambda i: abs(X[i] - par["x"]))
            ang = math.degrees(math.atan2(abs(Y[i0] - Y[ia]), abs(X[ia] - X[i0]) or 1e-9))
            res.append({"nome": nome_de(o), "z": ytopo - Y[i0], "F": max(F, key=abs), "x_lado": X[ia] - par["x"],
                        "ang": ang, "tipo": col[0]})
    return res


def solo(L, fase, par, ytopo, lado):
    X = L.ler(None, fase, L.tipo("Soil", "X"))
    Y = L.ler(None, fase, L.tipo("Soil", "Y"))
    UY = L.ler(None, fase, L.tipo("Soil", "Uy"))
    UT = opcional("Utot", lambda: L.ler(None, fase, L.tipo("Soil", "Utot")))
    sup = {}
    for x, y, uy in zip(X, Y, UY):
        d = (x - par["x"]) * lado
        if abs(y - ytopo) < 0.05 and d >= -1e-6:
            sup[round(d, 3)] = uy * 1000
    ds = sorted(sup)
    return {"d": ds, "uy": [sup[k] for k in ds], "utot_max": max(map(abs, UT)) * 1000 if UT else None}


def fs_fase(f, g_i):
    v = opcional("ΣMsf", lambda: float(valor(f.Reached.SumMsf)))
    if v is None and g_i is not None:
        for fi in g_i.Phases:
            if nome_fase(fi) == nome_fase(f):
                v = opcional("ΣMsf (Input)", lambda fi=fi: float(valor(fi.Reached.SumMsf)))
    return v


def extrair(g_i, g_o):
    L = Leitor(g_o)
    fases = [f for f in g_o.Phases if not nome_fase(f).lower().startswith("initial")]
    normais = [f for f in fases if not eh_seguranca(f)]
    seg = [f for f in fases if eh_seguranca(f)]
    if not normais:
        raise SystemExit("Nenhuma fase com resultado (além da inicial e das de segurança).")
    par = None
    for f in reversed(normais):
        par = achar_parede(L, f)
        if par:
            break
    if not par:
        raise SystemExit("Não achei a parede (placa vertical) no modelo.")
    ytopo = par["ymax"]
    dados = {"parede": {"x": par["x"], "ytopo": ytopo, "H": par["ymax"] - par["ymin"]}, "fases": [], "fs": [], "faltou": []}
    for f in normais:
        nm = nome_fase(f)
        print(f"  lendo {nm}...")
        reg = {"nome": nm}

        def bloco(rot, fn):
            try:
                return fn()
            except Exception as e:  # noqa: BLE001
                dados["faltou"].append(f"{nm} | {rot}: {str(e)[:200]}")
                return None
        reg["parede"] = bloco("parede", lambda: perfil_parede(L, f, par, ytopo))
        reg["empuxo"] = bloco("empuxos", lambda: empuxos(L, f, par, ytopo)) or {}
        reg["tirantes"] = bloco("tirantes", lambda: tirantes(L, f, par, ytopo)) or []
        dados["fases"].append(reg)
    # lado do solo contido (atrás): para onde vão os tirantes; sem tirante, o lado com empuxo mais perto do topo
    lado = None
    for reg in dados["fases"]:
        for t in reg["tirantes"]:
            lado = 1 if t["x_lado"] > 0 else -1
    fin = dados["fases"][-1]["empuxo"]
    if fin:
        def zmin(d):
            zs = [z for z, p in zip(d["z"], d["ef"]) if abs(p) > 0.5]
            return min(zs) if zs else 1e9
        atras = min(fin, key=lambda k: (zmin(fin[k]), -(fin[k]["E_ef"] or 0)))
    else:
        atras = None
    if lado is None:
        # sem tirante: o solo contido é o lado da superfície (y = topo) com recalque maior na última fase
        def rec(sinal):
            try:
                return max(map(abs, solo(L, normais[-1], par, ytopo, sinal)["uy"] or [0]))
            except Exception:  # noqa: BLE001
                return 0
        lado = 1 if rec(1) >= rec(-1) else -1
        LOG.append(f"sem tirantes: solo contido no lado {'+x' if lado > 0 else '-x'} (maior recalque na superfície)")
    dados["lado_atras"], dados["interface_atras"] = lado, atras
    for f, reg in zip(normais, dados["fases"]):
        try:
            reg["solo"] = solo(L, f, par, ytopo, lado)
        except Exception as e:  # noqa: BLE001
            dados["faltou"].append(f"{reg['nome']} | superfície: {str(e)[:200]}")
            reg["solo"] = None
    for f in seg:
        dados["fs"].append({"nome": nome_fase(f), "FS": fs_fase(f, g_i)})
    return dados


# ------------------------------------------------------------------ gráficos
def estilo():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
                         "mathtext.fontset": "stix", "font.size": 10, "axes.linewidth": 0.8,
                         "grid.color": "#b0b0b0", "grid.linewidth": 0.4, "savefig.facecolor": "#ffffff"})
    return plt


def cores(n):
    import matplotlib.cm as cm
    return [cm.viridis(0.1 + 0.8 * i / max(n - 1, 1)) for i in range(n)]


def legenda_abaixo(ax, ncol=1, dy=-0.14, fs=7.5):
    h, l = ax.get_legend_handles_labels()
    if h:
        ax.legend(h, l, fontsize=fs, loc="upper center", bbox_to_anchor=(0.5, dy), ncol=ncol, frameon=False)


def marca_max(ax, xs, zs, un, n=1, cor="#d62728", extra=None, coord="z", rotulo="máx"):
    """Ponto no máximo |valor| da curva com o valor e a profundidade z (perfil: valor no x, z no y)."""
    pts = [(x, z) for x, z in zip(xs, zs) if x is not None and not math.isnan(x)]
    if not pts:
        return None
    v, z = max(pts, key=lambda t: abs(t[0]))
    x0, x1 = ax.get_xlim()
    dir_ = -1 if v > (x0 + x1) / 2 else 1
    txt = f"{rotulo} {br(v, n)} {un}" + (f"\n{extra}" if extra else "") + f"\n{coord} = {br(z, 2)} m"
    ax.plot(v, z, "o", color=cor, ms=6, zorder=6, mec="white", mew=0.6)
    ax.annotate(txt, (v, z), xytext=(9 * dir_, 4), textcoords="offset points", ha="left" if dir_ > 0 else "right",
                va="center", fontsize=7.5, color=cor, zorder=7,
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=cor, lw=0.6, alpha=0.95))
    return v, z


def eixo_prof(ax, H):
    if not ax.yaxis_inverted():  # eixos com sharey: inverter uma vez só
        ax.invert_yaxis()
    ax.axhline(0, color="#404040", lw=0.6)
    ax.grid(True)
    ax.axvline(0, color="#404040", lw=0.6)


def env(fases, chave, campo, sinal=0):
    """(valor, z, fase) do máximo em todas as fases: |valor| (sinal 0), maior positivo (+1) ou maior negativo (-1)."""
    best = None
    for reg in fases:
        p = reg.get(chave)
        if not p:
            continue
        for v, z in zip(p[campo], p["z"]):
            if sinal and v * sinal <= 0:
                continue
            if best is None or abs(v) > abs(best[0]):
                best = (v, z, reg["nome"])
    return best


def figuras(dados, pasta, s):
    plt = estilo()
    figs = []
    fases = dados["fases"]
    H = dados["parede"]["H"]
    cs = cores(len(fases))
    ncol = 3 if len(fases) > 4 else 2
    por_est = (lambda v, u: f"({br(v * s, 1)} {u}/estaca)") if s else (lambda v, u: None)
    neg_esc = dados["lado_atras"] > 0  # solo contido em +x: ux negativo = parede indo para a escavação
    sentido = "negativo = para a escavação" if neg_esc else "positivo = para a escavação"

    # 1. esforços na estaca
    fig, axs = plt.subplots(1, 3, figsize=(12, 7.4), sharey=True)
    for (ax, campo, rot, un, tit) in zip(
            axs, ("M", "Q", "N"),
            ("M (kN·m por metro de parede)", "Q (kN por metro de parede)", "N (kN por metro; negativo = compressão)"),
            ("kN·m/m", "kN/m", "kN/m"),
            ("Momento fletor M", "Cortante Q\n(força horizontal que a seção transmite)", "Força normal N (axial)")):
        ax.set_title(tit, fontsize=9.5)
        for reg, c in zip(fases, cs):
            if reg["parede"]:
                ax.plot(reg["parede"][campo], reg["parede"]["z"], color=c, lw=1.4, label=reg["nome"])
        eixo_prof(ax, H)
        ax.set_xlabel(rot)
        if campo == "Q":  # cortante: máximo positivo e máximo negativo
            for sinal, cor, rot_s in ((1, "#1566d1", "positivo"), (-1, "#d62728", "negativo")):
                e = env(fases, "parede", campo, sinal)
                if e:
                    marca_max(ax, [e[0]], [e[1]], un, cor=cor, rotulo=f"máx {rot_s}",
                              extra=" ".join(filter(None, [por_est(e[0], un.split("/")[0]), e[2]])))
            continue
        e = env(fases, "parede", campo)
        if e:
            marca_max(ax, [e[0]], [e[1]], un, extra=" ".join(filter(None, [por_est(e[0], un.split("/")[0]), e[2]])))
    axs[0].set_ylabel("profundidade z a partir do topo da parede (m)")
    legenda_abaixo(axs[1], ncol=ncol, dy=-0.09)
    fig.suptitle("Figura 1 – Esforços ao longo da estaca/parede em cada fase da obra" + (
        f" (por metro de parede; × {br(s, 2)} m = por estaca)" if s else " (por metro de parede)"),
        x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    figs.append(("esforcos.png", "Esforços na estaca/parede", [
        "<b>O que mostra:</b> os esforços internos da estaca ao longo da profundidade z, uma curva por fase da obra "
        "(cor mais clara = fase mais avançada). São os valores que entram no dimensionamento à flexão (M), ao "
        "cisalhamento (Q) e à compressão (N).",
        "<b>Momento fletor M:</b> o ponto vermelho é o maior momento, em valor absoluto, de todas as fases. "
        "O sinal só indica qual face da estaca fica tracionada.",
        "<b>Cortante Q:</b> é a força horizontal que atravessa cada seção da estaca (o \"cortante\" do "
        "dimensionamento). Ele troca de sinal ao longo da estaca, por isso estão marcados o maior positivo (azul) e o "
        "maior negativo (vermelho). Para o estribo vale o maior dos dois em módulo.",
        "<b>Força normal N:</b> esforço axial da estaca (peso próprio e componente vertical dos tirantes); "
        "negativo = compressão, convenção do PLAXIS.",
        "<b>Unidades:</b> o PLAXIS 2D é um modelo por metro de parede. " + (
            f"Os valores por estaca (multiplicados pelo espaçamento de {br(s, 2)} m) aparecem entre parênteses."
            if s else "Para ter por estaca, rode de novo e informe o espaçamento entre estacas.")]))
    fig.savefig(pasta / figs[-1][0], dpi=170, bbox_inches="tight")
    plt.close(fig)

    # 2. empuxos
    fin = [r for r in fases if r["empuxo"]]
    if fin:
        lados = sorted({k for r in fin for k in r["empuxo"]}, key=lambda k: k != dados["interface_atras"])
        fig, axs = plt.subplots(1, len(lados), figsize=(5.5 * len(lados), 7), sharey=True, squeeze=False)
        for ax, lado in zip(axs[0], lados):
            atras_ = lado == dados["interface_atras"]
            nome_lado = "atrás (solo contido)" if atras_ else "na frente (ficha, abaixo do fundo)"
            best = None
            for reg, c in zip(fases, cs):
                d = reg["empuxo"].get(lado)
                if not d:
                    continue
                ax.plot(d["ef"], d["z"], color=c, lw=1.4,
                        label=f"{reg['nome']}: efetiva σ'n, força E' = {br(d['E_ef'], 0)} kN/m")
                if not all(map(math.isnan, d["tot"])) and reg is fin[-1]:
                    ax.plot(d["tot"], d["z"], color=c, lw=1.0, ls="--",
                            label=f"{reg['nome']}: total (solo + água), força E = {br(d['E_tot'], 0)} kN/m")
                for v, z in zip(d["ef"], d["z"]):
                    if best is None or abs(v) > abs(best[0]):
                        best = (v, z, reg["nome"])
            eixo_prof(ax, H)
            if best:
                marca_max(ax, [best[0]], [best[1]], "kPa", extra=best[2])
            ax.set_xlabel("pressão horizontal do solo contra a parede (kPa)")
            ax.set_title(("Empuxo ATRÁS da parede (solo contido, empurra a parede)" if atras_ else
                          "Empuxo NA FRENTE (solo da ficha, abaixo do fundo, resiste)") +
                         f"\ninterface {'negativa' if lado == 'neg' else 'positiva'} do PLAXIS", fontsize=9.5)
            legenda_abaixo(ax, ncol=1, dy=-0.09, fs=7)
        axs[0][0].set_ylabel("profundidade z a partir do topo da parede (m)")
        fig.suptitle("Figura 2 – Empuxos: pressão que o solo faz contra a parede, em cada fase", x=0.01, ha="left",
                     fontsize=11)
        fig.tight_layout()
        figs.append(("empuxos.png", "Empuxos na parede", [
            "<b>O que mostra:</b> a pressão horizontal que o solo exerce contra a parede, ao longo da profundidade z, "
            "lida nas interfaces solo-parede do PLAXIS (tensão normal σ'n, compressão positiva). À esquerda, o solo "
            "contido atrás da parede, que a empurra; à direita, o solo abaixo do fundo da escavação (ficha), que resiste.",
            "<b>Efetiva (linha cheia):</b> só a parcela do solo, sem a água. É o empuxo de terra propriamente dito. "
            "<b>Total (tracejada, última fase):</b> solo + pressão da água. Se as duas coincidem, não há poropressão "
            "junto à parede no modelo.",
            "<b>Força E' (na legenda):</b> é a área do diagrama, ou seja, a força total do empuxo por metro de parede "
            "(kN/m). Numa cortina em balanço, E' atrás e E' na frente ficam quase iguais, porque o empuxo de trás é "
            "equilibrado pelo solo da frente; com tirantes, a diferença é levada pelos tirantes.",
            "<b>Ponto vermelho:</b> a maior pressão de todas as fases. Se ele cair na ponta da estaca ou num canto, "
            "costuma ser um pico localizado da malha; para dimensionar, use a forma do diagrama.",
            "Em cada fase a curva da frente começa no fundo da escavação daquela fase, porque acima dele não há solo."]))
        fig.savefig(pasta / figs[-1][0], dpi=170, bbox_inches="tight")
        plt.close(fig)

    # 3. tirantes
    nomes = []
    for r in fases:
        for t in r["tirantes"]:
            if t["nome"] not in nomes:
                nomes.append(t["nome"])
    if nomes:
        fig, ax = plt.subplots(figsize=(max(7, 1.1 * len(fases) + 3), 5.5))
        ct = cores(len(nomes)) if len(nomes) > 1 else ["#1566d1"]
        for nome, c in zip(nomes, ct):
            xs, ys, z = [], [], None
            for i, r in enumerate(fases):
                for t in r["tirantes"]:
                    if t["nome"] == nome:
                        xs.append(i); ys.append(t["F"]); z = t["z"]
            ax.plot(xs, ys, "-", color=c, lw=1.4, marker="s", ms=3.5, label=f"{nome} (z = {br(z, 2)} m)")
            k = max(range(len(ys)), key=lambda j: abs(ys[j]))
            ax.plot(xs[k], ys[k], "o", color=c, ms=7, mec="white", mew=0.6, zorder=6)
            ax.annotate(f"máx {br(ys[k], 1)} kN\nz = {br(z, 2)} m", (xs[k], ys[k]), xytext=(0, 9),
                        textcoords="offset points", ha="center", va="bottom", fontsize=7.5, color=c,
                        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=c, lw=0.6))
        ax.set_xticks(range(len(fases)))
        ax.set_xticklabels([r["nome"] for r in fases], rotation=35, ha="right", fontsize=8)
        ax.set_ylabel("força axial no tirante (kN)")
        ax.set_xlabel("fase da obra (na ordem de execução)")
        ax.grid(True)
        ax.margins(x=0.08, y=0.25)
        legenda_abaixo(ax, ncol=min(3, len(nomes)), dy=-0.32)
        fig.suptitle("Figura 3 – Força em cada tirante ao longo das fases da obra", x=0.01, ha="left", fontsize=11)
        fig.tight_layout()
        figs.append(("tirantes.png", "Forças nos tirantes", [
            "<b>O que mostra:</b> a força axial em cada tirante em cada fase, desde a fase em que ele é instalado "
            "(protensão) até o fim da escavação. A legenda dá a profundidade z da cabeça de cada tirante.",
            "<b>Ponto:</b> a maior força de cada tirante; é a carga de trabalho que vai para o dimensionamento do aço "
            "e do bulbo. A força é a do PLAXIS (por tirante, quando o material tem espaçamento L_spacing)."]))
        fig.savefig(pasta / figs[-1][0], dpi=170, bbox_inches="tight")
        plt.close(fig)

    # 4. deslocamentos
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 6.5), gridspec_kw={"width_ratios": [1, 1.4]})
    for reg, c in zip(fases, cs):
        if reg["parede"]:
            a1.plot(reg["parede"]["ux"], reg["parede"]["z"], color=c, lw=1.4, label=reg["nome"])
        if reg.get("solo") and reg["solo"]["d"]:
            a2.plot(reg["solo"]["d"], reg["solo"]["uy"], color=c, lw=1.4, label=reg["nome"])
    eixo_prof(a1, H)
    a1.set_xlabel(f"ux (mm; {sentido})")
    a1.set_title("Deslocamento HORIZONTAL da parede\n(quanto a cortina se desloca)", fontsize=9.5)
    a1.set_ylabel("profundidade z a partir do topo da parede (m)")
    e = env(fases, "parede", "ux")
    if e:
        marca_max(a1, [e[0]], [e[1]], "mm", extra=e[2])
    best = None
    for reg in fases:
        sl = reg.get("solo")
        if sl:
            for d, u in zip(sl["d"], sl["uy"]):
                if best is None or abs(u) > abs(best[0]):
                    best = (u, d, reg["nome"])
    if best:
        a2.plot(best[1], best[0], "o", color="#d62728", ms=6, mec="white", mew=0.6, zorder=6)
        a2.annotate(f"máx {br(best[0], 1)} mm\n{best[2]}\nz = 0,00 m (superfície), a {br(best[1], 2)} m da parede",
                    (best[1], best[0]), xytext=(12, 10), textcoords="offset points", ha="left", va="bottom", fontsize=7.5,
                    color="#d62728", bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#d62728", lw=0.6))
    a2.set_xlabel("distância à parede, no terreno atrás dela (m)")
    a2.set_ylabel("uy (mm; negativo = terreno descendo)")
    a2.set_title("Recalque VERTICAL do terreno atrás da parede, na superfície (z = 0)\n(quanto o vizinho afunda)",
                 fontsize=9.5)
    a2.grid(True)
    a2.axhline(0, color="#404040", lw=0.6)
    a2.margins(y=0.12)
    legenda_abaixo(a1, ncol=2, dy=-0.1)
    legenda_abaixo(a2, ncol=ncol, dy=-0.1)
    fig.suptitle("Figura 4 – Deslocamentos: da parede (horizontal) e do terreno atrás dela (vertical)", x=0.01,
                 ha="left", fontsize=11)
    fig.tight_layout()
    figs.append(("deslocamentos.png", "Deslocamentos", [
        "<b>À esquerda, deslocamento horizontal da parede (ux):</b> quanto cada ponto da cortina se move para os "
        f"lados, ao longo da profundidade z ({sentido}). O ponto marca o maior valor, em geral no topo.",
        "<b>À direita, recalque do terreno (uy):</b> quanto a superfície do terreno atrás da parede desce, em função "
        "da distância à parede; é o que afeta vizinhos, calçadas e redes. Negativo = descendo.",
        "São duas grandezas diferentes: a primeira é a abertura da cortina, a segunda é o afundamento do terreno "
        "vizinho. Os deslocamentos são os acumulados que o PLAXIS dá em cada fase (se uma fase usa \"reset "
        "displacements to zero\", a contagem recomeça nela)."]))
    fig.savefig(pasta / figs[-1][0], dpi=170, bbox_inches="tight")
    plt.close(fig)
    return figs


# ------------------------------------------------------------------ tabelas e resumo
def tabelas(dados, pasta, s):
    fases = dados["fases"]
    linhas = []
    for r in fases:
        p, sl = r["parede"], r.get("solo") or {}

        def mx(campo):
            if not p:
                return None, None
            i = max(range(len(p[campo])), key=lambda k: abs(p[campo][k]))
            return p[campo][i], p["z"][i]
        M, zM = mx("M"); Q, zQ = mx("Q"); N, zN = mx("N"); ux, zux = mx("ux")
        ea = r["empuxo"].get(dados["interface_atras"]) if dados["interface_atras"] else None
        ef = [v for k, v in r["empuxo"].items() if k != dados["interface_atras"]]
        ef = ef[0] if ef else None
        uy = max(sl.get("uy") or [0], key=abs) if sl.get("uy") else None
        linhas.append({"fase": r["nome"], "M_max": M, "z_M": zM, "Q_max": Q, "z_Q": zQ, "N_max": N, "z_N": zN,
                       "ux_max_mm": ux, "z_ux": zux, "E_atras": ea and ea["E_ef"], "z_E_atras": ea and ea["z_E"],
                       "E_frente": ef and ef["E_ef"], "recalque_mm": uy, "utot_max_mm": sl.get("utot_max"),
                       "tirantes": "; ".join(f"{t['nome']} (z={br(t['z'], 2)}): {br(t['F'], 1)} kN" for t in r["tirantes"])})
    with open(pasta / "resumo_por_fase.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        cab = list(linhas[0].keys())
        w.writerow(cab)
        for l in linhas:
            w.writerow([br(v, 3) if isinstance(v, float) else v for v in (l[k] for k in cab)])
    with open(pasta / "perfis_parede.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["fase", "z (m)", "ux (mm)", "M (kN.m/m)", "Q (kN/m)", "N (kN/m)"] +
                   (["M (kN.m/estaca)", "Q (kN/estaca)", "N (kN/estaca)"] if s else []))
        for r in fases:
            p = r["parede"]
            if not p:
                continue
            for i in range(len(p["z"])):
                w.writerow([r["nome"]] + [br(p[k][i], 3) for k in ("z", "ux", "M", "Q", "N")] +
                           ([br(p[k][i] * s, 3) for k in ("M", "Q", "N")] if s else []))
    with open(pasta / "empuxos.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["fase", "lado", "z (m)", "p' efetiva (kPa)", "p total (kPa)"])
        for r in fases:
            for lado, d in r["empuxo"].items():
                rot = "atrás" if lado == dados["interface_atras"] else "frente"
                for z, a, b in zip(d["z"], d["ef"], d["tot"]):
                    w.writerow([r["nome"], rot, br(z, 3), br(a, 2), "" if math.isnan(b) else br(b, 2)])
    with open(pasta / "tirantes.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["fase", "tirante", "tipo no PLAXIS", "z cabeça (m)", "inclinação (°)", "força (kN)"])
        for r in fases:
            for t in r["tirantes"]:
                w.writerow([r["nome"], t["nome"], t["tipo"], br(t["z"], 2), br(t["ang"], 1), br(t["F"], 2)])
    return linhas


def envoltoria(dados, s):
    fases = dados["fases"]
    res = []
    sentido = "negativo = para a escavação" if dados["lado_atras"] > 0 else "positivo = para a escavação"
    EXPL = {"M": "maior momento da estaca, para a armadura de flexão",
            "Q": "força horizontal que a seção da estaca transmite, para o estribo",
            "N": "esforço axial da estaca (negativo = compressão)",
            "ux": f"quanto a cortina se desloca na horizontal ({sentido})"}
    for campo, rot, un in (("M", "Momento fletor", "kN·m/m"), ("Q", "Cortante (força horizontal na estaca)", "kN/m"),
                           ("N", "Força normal", "kN/m"), ("ux", "Deslocamento horizontal da parede", "mm")):
        for sinal, suf in (((1, ", maior positivo"), (-1, ", maior negativo")) if campo == "Q" else ((0, ""),)):
            e = env(fases, "parede", campo, sinal)
            if e:
                est = f"{br(e[0] * s, 1)} {un.split('/')[0]} por estaca" if s and campo != "ux" else ""
                res.append((rot + suf, f"{br(e[0], 1)} {un}", "; ".join(filter(None, [EXPL[campo], est])),
                            br(e[1], 2), e[2]))
    for lado_k, rot in ((dados["interface_atras"], "atrás"), (None, "frente")):
        best = None
        for r in fases:
            for k, d in r["empuxo"].items():
                if (lado_k is not None and k != lado_k) or (lado_k is None and k == dados["interface_atras"]):
                    continue
                for v, z in zip(d["ef"], d["z"]):
                    if best is None or abs(v) > abs(best[0]):
                        best = (v, z, r["nome"], d["E_ef"])
        if best:
            quem = ("solo contido, que empurra a parede" if rot == "atrás" else
                    "solo da ficha, abaixo do fundo, que resiste")
            res.append((f"Maior pressão do solo {'atrás' if rot == 'atrás' else 'na frente'} da parede (σ'n)", f"{br(best[0], 1)} kPa",
                        f"{quem}; força total desse lado na fase: E' = {br(best[3], 0)} kN/m", br(best[1], 2), best[2]))
    tir = {}
    for r in fases:
        for t in r["tirantes"]:
            if t["nome"] not in tir or abs(t["F"]) > abs(tir[t["nome"]][0]["F"]):
                tir[t["nome"]] = (t, r["nome"])
    for nome, (t, f) in tir.items():
        res.append((f"Força no tirante {nome}", f"{br(t['F'], 1)} kN",
                    f"maior força do tirante (carga de trabalho); inclinação {br(t['ang'], 0)}°; z = cabeça",
                    br(t["z"], 2), f))
    best = None
    for r in fases:
        sl = r.get("solo")
        if sl and sl["uy"]:
            i = max(range(len(sl["uy"])), key=lambda k: abs(sl["uy"][k]))
            if best is None or abs(sl["uy"][i]) > abs(best[0]):
                best = (sl["uy"][i], sl["d"][i], r["nome"])
    if best:
        res.append(("Recalque do terreno atrás da parede", f"{br(best[0], 1)} mm",
                    f"quanto a superfície desce (negativo = descendo), a {br(best[1], 2)} m da parede", "0,00", best[2]))
    ut = [(r["solo"]["utot_max"], r["nome"]) for r in fases if r.get("solo") and r["solo"].get("utot_max") is not None]
    if ut:
        u, f = max(ut)
        res.append(("Maior deslocamento total do modelo |u|", f"{br(u, 1)} mm",
                    "em qualquer ponto do solo (soma vetorial de ux e uy); só para conferência", "-", f))
    for x in dados["fs"]:
        res.append((f"Fator de segurança global (ΣMsf)", br(x["FS"], 3) if x["FS"] else "-",
                    "redução de c' e tan φ' até a ruptura (fase de segurança do PLAXIS)", "-", x["nome"]))
    return res


def html_resumo(dados, nome, pasta, figs, env_, s):
    e = html.escape
    lin = "".join(f"<tr><td>{e(a)}</td><td class=n>{e(b)}</td><td>{e(c)}</td><td class=n>{e(d)}</td><td>{e(f)}</td></tr>"
                  for a, b, c, d, f in env_)
    imgs = "".join(f"<h2>Figura {i}. {e(t)}</h2><figure><img src='{e(a)}'></figure>" +
                   "".join(f"<p>{p}</p>" for p in txts) for i, (a, t, txts) in enumerate(figs, 1))
    falt = ("<h2>Não lido</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in dados["faltou"]) + "</ul>") if dados["faltou"] else ""
    par = dados["parede"]
    sentido_html = "negativo = para a escavação" if dados["lado_atras"] > 0 else "positivo = para a escavação"
    txt = f"""<!DOCTYPE html><html lang=pt-BR><meta charset=utf-8><title>PLAXIS: {e(nome)}</title>
<style>body{{font-family:'Times New Roman',serif;max-width:1150px;margin:24px auto;padding:0 16px;color:#111}}
table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{border:1px solid #999;padding:4px 8px}}
th{{background:#eee}}.n{{text-align:right;white-space:nowrap}}img{{max-width:100%}}figure{{margin:22px 0}}
small{{color:#555}}.caixa{{border:1px solid #999;background:#fafafa;padding:8px 14px;font-size:15px}}
p{{font-size:15px;line-height:1.45}}h2{{margin-top:34px;border-bottom:1px solid #ccc}}</style>
<h1>Resultados para dimensionamento: {e(nome)}</h1>
<p><small>Lido do PLAXIS 2D Output em {dt.datetime.now():%d/%m/%Y %H:%M}. Parede em x = {br(par['x'], 2)} m, topo em
y = {br(par['ytopo'], 2)} m, comprimento {br(par['H'], 2)} m; z = profundidade a partir do topo. Esforços do PLAXIS 2D
por metro de parede{f'; por estaca = × {br(s, 2)} m' if s else ''}. Empuxos: compressão positiva.</small></p>
<div class=caixa><b>Como ler este resumo</b><ul>
<li><b>z</b> é a profundidade medida a partir do topo da parede (z = 0 no topo, positivo para baixo).</li>
<li>O PLAXIS 2D calcula <b>por metro de parede</b>{f'; o valor <b>por estaca</b> é o por metro × {br(s, 2)} m (espaçamento informado)' if s else ''}.</li>
<li>Cada curva dos gráficos é uma <b>fase</b> da obra; a tabela abaixo traz o pior valor de todas as fases, com a fase onde ocorreu.</li>
<li>Sinais: ux {e(sentido_html)}; uy negativo = terreno descendo; N negativo = compressão; pressões do solo positivas = compressão.</li>
<li><b>Atrás</b> = lado do solo contido; <b>na frente</b> = lado escavado (o solo da ficha, abaixo do fundo).</li></ul></div>
<h2>Piores valores de todas as fases</h2>
<table><tr><th>Grandeza</th><th>Valor</th><th>O que é / observação</th><th>z (m)</th><th>Fase</th></tr>{lin}</table>
<p><small>Tabelas completas: resumo_por_fase.csv, perfis_parede.csv, empuxos.csv, tirantes.csv (abrem no Excel).</small></p>
{imgs}{falt}</html>"""
    (pasta / "resumo.html").write_text(txt, encoding="utf-8")


# ------------------------------------------------------------------ principal
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("projeto", nargs="?", help="arquivo .p2dx (vazio: o projeto aberto no PLAXIS)")
    ap.add_argument("--espacamento", type=float, help="distância entre estacas (m); vazio = só por metro")
    ap.add_argument("--porta-input", type=int, default=10000)
    ap.add_argument("--porta-output", type=int, default=10001)
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--senha", help="senha do servidor de scripts ou arquivo .txt com ela")
    ap.add_argument("--pasta-saida")
    ap.add_argument("--plaxis-python", default=os.environ.get("PLAXIS_PYTHON", SITE_PLAXIS))
    ap.add_argument("--plaxis-exe", default=os.environ.get("PLAXIS_EXE", PLAXIS_EXE),
                    help="Plaxis2DXInput.exe, aberto com o servidor ligado se o PLAXIS estiver fechado")
    ap.add_argument("--espera", type=int, default=150, help="segundos esperando o PLAXIS abrir")
    ap.add_argument("--nao-abrir", action="store_true", help="não abrir o resumo no navegador")
    args = ap.parse_args(argv)
    if args.plaxis_python and Path(args.plaxis_python).exists() and args.plaxis_python not in sys.path:
        sys.path.append(args.plaxis_python)
    try:
        import plxscripting  # noqa: F401
    except ImportError:
        raise SystemExit(f"Não achei o pacote plxscripting. Indique a pasta site-packages do Python do PLAXIS com "
                         f"--plaxis-python (padrão: {SITE_PLAXIS}).")
    s = args.espacamento
    if s is None and sys.stdin.isatty():
        r = input("Espaçamento entre estacas em m (Enter = resultados só por metro de parede): ").strip().replace(",", ".")
        s = float(r) if r else None
    print("Procurando o PLAXIS 2D...")
    g_i, g_o, nome, pasta_proj = conectar(args)
    print(f"Projeto: {nome}. Lendo resultados:")
    dados = extrair(g_i, g_o)
    carimbo = dt.datetime.now().strftime("%Y%m%d_%H%M")
    if args.pasta_saida:
        pasta = Path(args.pasta_saida)
    elif pasta_proj:
        pasta = pasta_proj / f"{nome}_resultados_{carimbo}"
    else:
        pasta = AQUI / "resultados" / f"{nome}_{carimbo}"
    pasta.mkdir(parents=True, exist_ok=True)
    print("Gerando gráficos e tabelas...")
    figs = figuras(dados, pasta, s)
    tabelas(dados, pasta, s)
    env_ = envoltoria(dados, s)
    html_resumo(dados, nome, pasta, figs, env_, s)
    (pasta / "log_api.txt").write_text("\n".join(LOG + ["", "Não lido:"] + dados["faltou"]), encoding="utf-8")
    print("\nMÁXIMOS DE TODAS AS FASES")
    for a, b, c, d, f in env_:
        c = c.split("; ")[-1] if "por estaca" in c or "E' =" in c else ""
        print(f"  {a:<45} {b:>16}  z = {d:>6} m  {c}  [{f}]")
    if dados["faltou"]:
        print(f"\n{len(dados['faltou'])} leitura(s) não feitas: veja log_api.txt")
    print(f"\nResultados em: {pasta}")
    if not args.nao_abrir and hasattr(os, "startfile"):
        os.startfile(pasta / "resumo.html")
    return pasta


if __name__ == "__main__":
    main()
