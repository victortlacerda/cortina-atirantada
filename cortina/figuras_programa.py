"""Figuras do modelo, das fases e dos resultados de cada caso calculado no PLAXIS ou no Slide, para a memória.

Duas fontes, as duas gravadas em <caso>/figuras/ e listadas em <caso>/figuras.json:
1. prints dos próprios programas (quando deu para capturar):
   - PLAXIS: o Output exporta a imagem de cada fase (deslocamento total) e da fase Safety (mecanismo de ruptura)
     durante a extração (extrair.py) [não testado no PLAXIS real];
   - Slide: o programa abre o SlideInterpret com o .slim calculado, espera o desenho e copia a janela
     (capturar_slide) [não testado no Slide real].
2. desenhos do programa (sempre): geometria do modelo, fases de escavação, deslocamento, momento e forças nos
   tirantes por fase (PLAXIS) ou superfícies críticas e FS por método (Slide), lidos dos arquivos do caso.
Tudo em preto e branco.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

from . import estilo_fig as EF


def br(x, n=1):
    return f"{x:.{n}f}".replace(".", ",")


def _ler(arq):
    try:
        return json.loads(Path(arq).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _salvar(fig, arq):
    arq.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(arq, dpi=170, bbox_inches="tight")
    EF.plt().close(fig)
    return str(arq)


# ------------------------------------------------------------------ elementos comuns
def _ter(caso):
    """Terreno atrás da cortina [(x, y), ...] de x = 0 a xmax (horizontal nos casos antigos)."""
    t = caso.get("terreno_tras")
    if t:
        return [tuple(q) for q in t]
    t = caso.get("terreno")
    if t:
        return [(0.0, 0.0)] + [tuple(q) for q in t if q[0] > 1e-9]
    return [(0.0, 0.0), (caso["contorno"][2], 0.0)]


def _y_ter(tras, x):
    for (x0, y0), (x1, y1) in zip(tras, tras[1:]):
        if x0 - 1e-9 <= x <= x1 + 1e-9 and x1 > x0:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return tras[-1][1]


def _camadas(ax, camadas, xmin, xmax, ymin, escav=None, tras=None):
    """Camadas com hachuras; escav = (cota) remove o solo do lado escavado (x < 0) acima da cota; tras = terreno
    atrás da cortina (o lado contido é recortado por ele)."""
    plt = EF.plt()
    from shapely.geometry import Polygon, box
    tras = tras or [(0.0, 0.0), (xmax, 0.0)]
    tras = [q for q in tras if q[0] < xmax - 1e-9] + [(xmax, _y_ter(tras, xmax))]
    lado = Polygon(list(tras) + [(xmax, ymin), (0.0, ymin)])
    ytop = max(y for _, y in tras)
    for i, c in enumerate(camadas):
        yt, yb = c["y_topo"], max(c["y_base"], ymin)
        if i == 0:
            yt = max(yt, ytop) + 1.0
        if yt <= yb:
            continue
        h = EF.HACHURAS[i % len(EF.HACHURAS)]
        pedaco = lado.intersection(box(0.0, yb, xmax, yt))
        for pol in getattr(pedaco, "geoms", [pedaco]):
            if pol.geom_type == "Polygon" and pol.area > 1e-9:
                ax.add_patch(plt.Polygon(list(pol.exterior.coords), closed=True,
                                         facecolor=EF.CORES_CAMADAS[i % len(EF.CORES_CAMADAS)], edgecolor="#8a7a5a", lw=0.4))
        yt = min(yt, c["y_topo"]) if i else 0.0
        ye = min(yt, escav) if escav is not None else yt
        if ye > yb:
            ax.add_patch(plt.Rectangle((xmin, yb), -xmin, ye - yb, facecolor=EF.CORES_CAMADAS[i % len(EF.CORES_CAMADAS)], edgecolor="#8a7a5a", lw=0.4))
        ax.text(xmax - 0.3, (yt + yb) / 2, c.get("nome", c.get("chave", "")), ha="right", va="center", fontsize=7.5,
                bbox=dict(fc="white", ec="black", lw=0.4, pad=1.5))
    xs, ys = zip(*([(xmin, 0.0)] + list(tras)))
    ax.plot(list(xs) + [xmax, xmin, xmin], list(ys) + [ymin, ymin, 0.0], color="black", lw=0.8)


def _tirantes(ax, tirantes, ativos=None, rotulo=True):
    for t in tirantes:
        if ativos is not None and t["nome"] not in ativos:
            continue
        a = math.radians(t["alfa"])
        x0, y0 = t["cabeca"]
        x1, y1 = x0 + t["L_livre"] * math.cos(a), y0 - t["L_livre"] * math.sin(a)
        L = t["L_livre"] + t["L_bulbo"]
        x2, y2 = x0 + L * math.cos(a), y0 - L * math.sin(a)
        ax.plot([x0, x1], [y0, y1], color=EF.AZUL, lw=1.0)
        ax.plot([x1, x2], [y1, y2], color=EF.AZUL, lw=4.0, solid_capstyle="butt", alpha=0.8)
        if rotulo:
            ax.text(x2 + 0.3, y2, t["nome"], fontsize=7.5, va="center")


def _parede(ax, topo, ponta, largura=0.0, x=0.0):
    plt = EF.plt()
    if largura > 0.05:
        ax.add_patch(plt.Rectangle((x, ponta), largura, topo - ponta, facecolor="#f3b6cc", edgecolor=EF.ROSA, lw=0.8, zorder=5))
    else:
        ax.plot([x, x], [topo, ponta], color=EF.ROSA, lw=2.6, zorder=5)


def _na(ax, pts):
    if pts:
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=EF.AZUL, lw=0.9, ls=(0, (6, 3)))
        x, y = pts[-1]
        ax.plot([x - 1.0], [y + 0.25], marker="v", color=EF.AZUL, ms=5)
        ax.text(x - 1.4, y + 0.3, "NA", fontsize=7.5, ha="right")


def _sobrecarga(ax, sob, tras=None):
    if sob and sob.get("q"):
        tras = tras or [(0.0, 0.0), (sob["x2"] + 1, 0.0)]
        for x in [sob["x1"] + k * (sob["x2"] - sob["x1"]) / 8 for k in range(9)]:
            y = _y_ter(tras, x)
            ax.annotate("", (x, y), (x, y + 0.9), arrowprops=dict(arrowstyle="->", lw=0.6, color=EF.VERMELHO))
        xm = (sob["x1"] + sob["x2"]) / 2
        ax.text(xm, _y_ter(tras, xm) + 1.0, f"q = {br(sob['q'], 0)} kPa", ha="center", fontsize=7.5)


# ------------------------------------------------------------------ PLAXIS
def plaxis(caso_dir: Path):
    caso_dir = Path(caso_dir)
    info = _ler(caso_dir / "modelo_info.json") or {}
    res = _ler(caso_dir / "resultados.json") or {}
    caso = info.get("caso") or res.get("caso")
    if not caso:
        return []
    pf = caso_dir / "figuras"
    figs = []
    # prints exportados pelo Output
    for pr in res.get("prints") or []:
        if Path(pr["arquivo"]).exists():
            figs.append((pr["arquivo"], pr["legenda"], "PLAXIS 2D (Output), exportado pelo programa"))
    plt = EF.plt()
    xmin, ymin, xmax, _ = caso["contorno"]
    par = caso["parede"]
    # 1. modelo
    fig, ax = plt.subplots(figsize=(9, 5.2))
    _camadas(ax, caso["camadas"], xmin, xmax, ymin, escav=-caso["H"], tras=_ter(caso))
    _parede(ax, par["topo"], par["ponta"])
    _tirantes(ax, caso["tirantes"])
    _na(ax, caso.get("nivel_agua"))
    _sobrecarga(ax, caso.get("sobrecarga"), _ter(caso))
    if caso.get("mola_topo"):
        ax.text(-0.4, 0.2, f"mola da viga de coroamento k = {br(caso['mola_topo'], 0)} kN/m/m", ha="right", fontsize=7.5)
    for et in caso["escavacao"]:
        ax.plot([xmin, 0], [et["cota"], et["cota"]], color="#606060", lw=0.5, ls=":")
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.set_title(f"Modelo de cálculo, {caso['modelo_solo']}: geometria, camadas, estaca (placa) e tirantes", fontsize=9)
    figs.append((_salvar(fig, pf / "plaxis_modelo.png"),
                 f"Modelo do PLAXIS 2D do caso {caso['id']}: contorno, camadas, estaca, tirantes (trecho livre e bulbo), "
                 "nível d'água e cotas das etapas de escavação", "elaborada pelo programa com os dados do modelo enviado ao PLAXIS"))
    # 2. fases
    etapas = []
    ativos = []
    for et in caso["escavacao"]:
        etapas.append((f"Escavação até {br(abs(et['cota']))} m", et["cota"], list(ativos)))
        if et["tirantes"]:
            ativos += et["tirantes"]
            etapas.append((f"Instala e protende {', '.join(et['tirantes'])}", et["cota"], list(ativos)))
    etapas = [("Fase 1: estaca e sobrecarga", 0.0, [])] + etapas
    n = len(etapas)
    nc = 3
    nl = math.ceil(n / nc)
    fig, axs = plt.subplots(nl, nc, figsize=(10, 2.6 * nl), squeeze=False)
    xa, xb = max(xmin, -1.6 * caso["H"]), min(xmax, max(1.2 * caso["H"], 12))
    yb = max(ymin, par["ponta"] - 3)
    for k, (tit, cota, atv) in enumerate(etapas):
        ax = axs[k // nc][k % nc]
        _camadas(ax, caso["camadas"], xa, xb, yb, escav=cota, tras=_ter(caso))
        _parede(ax, par["topo"], par["ponta"])
        _tirantes(ax, caso["tirantes"], ativos=atv, rotulo=False)
        ax.set_xlim(xa, xb)
        ax.set_ylim(yb, 1.0)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(f"({k + 1}) {tit}", fontsize=8)
    for k in range(n, nl * nc):
        axs[k // nc][k % nc].axis("off")
    fig.tight_layout()
    figs.append((_salvar(fig, pf / "plaxis_fases.png"),
                 "Fases de cálculo (construção em etapas): escavação, instalação e protensão de cada linha, seguidas "
                 "da fase de segurança (redução de c-φ) após a última escavação", "elaborada pelo programa"))
    # 3. resultados por fase
    fases = [f for f in res.get("fases", []) if f.get("parede")]
    if fases:
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 6), sharey=True)
        sel = fases if len(fases) <= 6 else [fases[i] for i in sorted({0, len(fases) // 3, 2 * len(fases) // 3,
                                                                       len(fases) - 2, len(fases) - 1})]
        for k, f in enumerate(sel):
            pw = f["parede"]
            ls = EF.LINHAS[k % len(EF.LINHAS)]
            a1.plot([-u * 1000 for u in pw["ux"]], pw["y"], color=EF.CORES[k % len(EF.CORES)], lw=1.3, label=f["nome"])
            if pw.get("M"):
                a2.plot(pw["M"], pw["y"], color=EF.CORES[k % len(EF.CORES)], lw=1.3, label=f["nome"])
        for a in (a1, a2):
            a.axhline(-caso["H"], color="black", lw=0.5, ls="--")
            a.axvline(0, color="black", lw=0.5)
            a.grid(True)
        a1.set_ylabel("y (m)")
        a1.set_xlabel("deslocamento horizontal da estaca (mm), + para a escavação")
        a2.set_xlabel("momento fletor (kN·m/m)")
        from . import graficos as G
        k_, pw_ = len(sel) - 1, sel[-1]["parede"]
        G._marca_max(a1, [-u * 1000 for u in pw_["ux"]], pw_["y"], EF.CORES[k_ % len(EF.CORES)], "mm", coord="y")
        if pw_.get("M"):
            G._marca_max(a2, pw_["M"], pw_["y"], EF.CORES[k_ % len(EF.CORES)], "kN·m/m", 0, coord="y")
        h_, l_ = a1.get_legend_handles_labels()
        fig.legend(h_, l_, fontsize=7, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.06))
        fig.tight_layout()
        figs.append((_salvar(fig, pf / "plaxis_deslocamento_momento_fases.png"),
                     "Deslocamento horizontal e momento fletor na estaca ao longo das fases (resultados do PLAXIS 2D)",
                     "PLAXIS 2D, resultados lidos do Output pelo programa"))
        nomes = [t["nome"] for t in caso["tirantes"]]
        if nomes and any(f.get("tirantes") for f in fases):
            fig, ax = plt.subplots(figsize=(9, 4))
            x = list(range(len(fases)))
            for k, nm in enumerate(nomes):
                ys = [abs(f["tirantes"].get(nm)) if f.get("tirantes", {}).get(nm) is not None else None for f in fases]
                xs_ = [i for i, y in zip(x, ys) if y is not None]
                ax.plot(xs_, [y for y in ys if y is not None], color=EF.CORES[k % len(EF.CORES)],
                        marker=EF.MARCAS[k % 6], ms=4, lw=1, label=nm)
            ax.set_xticks(x)
            ax.set_xticklabels([f["nome"] for f in fases], rotation=35, ha="right", fontsize=7)
            ax.set_ylabel("força no tirante (kN)")
            ax.grid(True)
            for k, nm in enumerate(nomes):
                ys = [abs(f["tirantes"].get(nm)) if f.get("tirantes", {}).get(nm) is not None else None for f in fases]
                if any(y is not None for y in ys):
                    i = max((i for i, y in enumerate(ys) if y is not None), key=lambda i: ys[i])
                    ax.plot([i], [ys[i]], "o", color=EF.CORES[k % len(EF.CORES)], ms=6, zorder=6)
                    ax.annotate(f"{nm} máx {br(ys[i], 0)} kN", (i, ys[i]), xytext=(-6, 4 - 11 * k),
                                textcoords="offset points", ha="right", fontsize=6.5, color=EF.CORES[k % len(EF.CORES)])
            from . import graficos as G
            G._legenda_abaixo(ax, ncol=min(len(nomes), 6), dy=-0.38)
            fig.tight_layout()
            figs.append((_salvar(fig, pf / "plaxis_forcas_tirantes.png"),
                         "Força em cada tirante ao longo das fases (PLAXIS 2D)", "PLAXIS 2D, resultados lidos do Output"))
        fin = fases[-1]
        if fin.get("superficie"):
            s = fin["superficie"]
            fig, ax = plt.subplots(figsize=(9, 3))
            ax.plot(s["x"], [u * 1000 for u in s["uy"]], color=EF.CORES[0], lw=1.3)
            ax.axhline(0, color="black", lw=0.5)
            ax.set_xlabel("distância da face (m)")
            ax.set_ylabel("u_y (mm): − recalque, + levantamento")
            ax.grid(True)
            fig.tight_layout()
            figs.append((_salvar(fig, pf / "plaxis_recalque.png"),
                         f"Deslocamento vertical u_y da superfície atrás da cortina na última fase ({fin['nome']}): "
                         "negativo é recalque, positivo é levantamento",
                         "PLAXIS 2D, resultados lidos do Output"))
    cm = res.get("curva_msf")
    if cm and cm.get("msf"):
        fig, ax = plt.subplots(figsize=(8, 4))
        ax.plot(cm["u_mm"], cm["msf"], color=EF.CORES[0], marker="o", ms=2.5, lw=1.2)
        fs = max(cm["msf"])
        ax.axhline(fs, color=EF.CORES[1], lw=0.8, ls="--")
        ax.text(min(cm["u_mm"]), fs, f"  patamar ΣMsf = {br(fs, 3)}", va="bottom", fontsize=8)
        ax.set_xlabel(f"deslocamento total |u| no ponto de controle (mm), x = {br(cm['ponto'][0], 2)} m, "
                      f"y = {br(cm['ponto'][1], 2)} m")
        ax.set_ylabel("ΣMsf")
        ax.grid(True)
        fig.tight_layout()
        figs.append((_salvar(fig, pf / "plaxis_curva_msf.png"),
                     "Curva ΣMsf × deslocamento da fase Safety (redução de c-φ). O FS é o ΣMsf do patamar: os "
                     "deslocamentos crescem sem que ΣMsf suba. Sem patamar, o FS não está confirmado.",
                     "PLAXIS 2D, passos da fase Safety lidos do Output"))
    (caso_dir / "figuras.json").write_text(json.dumps(figs, ensure_ascii=False, indent=1), encoding="utf-8")
    return figs


# ------------------------------------------------------------------ Slide
NOMES_BUSCA = {"circular": "busca circular", "nao_circular": "busca não circular"}


def slide(caso_dir: Path, metodos=("spencer", "gle/morgenstern-price")):
    caso_dir = Path(caso_dir)
    res = _ler(caso_dir / "resultados.json") or {}
    caso = res.get("caso")
    if not caso:
        return []
    pf = caso_dir / "figuras"
    figs = []
    for pr in res.get("prints") or []:
        if Path(pr["arquivo"]).exists():
            figs.append((pr["arquivo"], pr["legenda"], "Slide 6.0, captura de tela feita pelo programa"))
    plt = EF.plt()
    xmin, ymin, xmax, _ = caso["contorno"]
    est = caso["estaca"]

    def base(ax):
        _camadas(ax, caso["camadas"], xmin, xmax, ymin, escav=-caso["H"], tras=_ter(caso))
        _parede(ax, est["topo"], est["ponta"], largura=est["largura"] if est["modelo"] != "microestaca" else 0.0)
        _tirantes(ax, caso["tirantes"])
        _na(ax, caso.get("nivel_agua"))
        _sobrecarga(ax, caso.get("sobrecarga"), _ter(caso))
        ax.set_aspect("equal")
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")

    fig, ax = plt.subplots(figsize=(9, 5.2))
    base(ax)
    f = caso.get("foco")
    if f:
        ax.plot([f["p1"][0], f["p2"][0]], [f["p1"][1], f["p2"][1]], color=EF.VERDE, lw=0.8, ls="-.")
        ax.text(f["p2"][0], f["p2"][1] - 0.4, "linha de foco", fontsize=7, ha="right", va="top")
    ax.set_title("Modelo do Slide: geometria, camadas, estaca, tirantes e NA", fontsize=9)
    figs.append((_salvar(fig, pf / "slide_modelo.png"),
                 f"Modelo do Slide do caso {caso['id']} (análise da geometria final, equilíbrio limite)",
                 "elaborada pelo programa com os dados do .slim enviado ao Slide"))
    for busca, b in (res.get("buscas") or {}).items():
        ms = b.get("metodos") or {}
        if not ms:
            continue
        fig, ax = plt.subplots(figsize=(9, 5.2))
        base(ax)
        k = 0
        for chave in metodos:
            m = ms.get(chave)
            if m and m.get("superficie"):
                xs, ys = zip(*m["superficie"])
                ax.plot(xs, ys, color=EF.CORES[[1, 3, 4, 5][k % 4]], lw=1.8, ls=EF.LINHAS[k],
                        label=f"{m['nome']}: FS = {br(m['FS'], 3)} ({m['classe']})")
                k += 1
        if k:
            ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), fontsize=7.5, frameon=False)
        ax.set_title(f"Superfície crítica, {NOMES_BUSCA.get(busca, busca)}", fontsize=9)
        figs.append((_salvar(fig, pf / f"slide_superficie_{busca}.png"),
                     f"Superfície crítica da {NOMES_BUSCA.get(busca, busca)} (Spencer e GLE/Morgenstern-Price) "
                     "sobre o modelo", "Slide, resultado lido do .s01 e desenhado pelo programa"))
    # FS por método
    linhas = [(f"{m['nome']} ({'circ.' if busca == 'circular' else 'não circ.'})", m["FS"], m["classe"])
              for busca, b in (res.get("buscas") or {}).items() for chave, m in (b.get("metodos") or {}).items()
              if busca == "circular" or chave not in ("ordinary/fellenius", "bishop simplified")]
    if linhas:
        linhas.sort(key=lambda t: t[1])
        fig, ax = plt.subplots(figsize=(8, 0.28 * len(linhas) + 1))
        ax.barh(range(len(linhas)), [t[1] for t in linhas], color=[EF.CORES[0] if t[2] == "global" else "#c7c7c7"
                                                                  for t in linhas], edgecolor="black", lw=0.6)
        ax.set_yticks(range(len(linhas)))
        ax.set_yticklabels([t[0] for t in linhas], fontsize=7.5)
        for i, t in enumerate(linhas):
            ax.text(t[1] + 0.01, i, br(t[1], 3), va="center", fontsize=7)
        ax.set_xlabel("fator de segurança (azul: superfície global; cinza: local)")
        ax.grid(True, axis="x")
        fig.tight_layout()
        figs.append((_salvar(fig, pf / "slide_fs_metodos.png"), "Fator de segurança por método e por busca",
                     "Slide, resultados lidos do .s01"))
    (caso_dir / "figuras.json").write_text(json.dumps(figs, ensure_ascii=False, indent=1), encoding="utf-8")
    return figs


# ------------------------------------------------------------------ captura de tela do Slide
INSTALACOES_SLIDE = [Path("C:/Program Files (x86)/Rocscience/Slide 6.0"), Path("C:/Program Files/Rocscience/Slide 6.0")]


def interpret_slide(slide_exe):
    """SlideInterpret.exe da mesma pasta do Slide.exe escolhido pelo usuário (sempre esse executável)."""
    return Path(slide_exe).parent / "SlideInterpret.exe"


def _env_slide():
    """PATH com a instalação do Slide 6.0 no fim: a cópia na área de trabalho acha lá as DLLs que faltam
    (ex.: htmlayout.dll), sem copiar nada para a pasta do usuário."""
    import os
    env = dict(os.environ)
    extra = [str(d) for d in INSTALACOES_SLIDE if d.exists()]
    env["PATH"] = env.get("PATH", "") + (";" + ";".join(extra) if extra else "")
    return env


def capturar_slide(slim: Path, destino: Path, exe_interpret: Path, espera=15.0, log=print, metodo=None):
    """Abre o .slim no executável dado (SlideInterpret para o resultado, Slide para o modelo), maximiza, copia a
    janela para PNG (colorido) e fecha.

    Precisa da área de trabalho livre por uns segundos (a janela vai para a frente)."""
    import ctypes
    import subprocess
    from ctypes import wintypes
    try:
        from PIL import ImageGrab
    except ImportError:
        log("  captura do Slide: falta o Pillow")
        return None
    if not Path(exe_interpret).exists():
        log(f"  captura do Slide: não achei {exe_interpret}")
        return None
    proc = subprocess.Popen([str(exe_interpret), str(slim)], env=_env_slide())
    user32 = ctypes.windll.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def janelas():
        achadas = []

        def cb(hwnd, _):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == proc.pid and user32.IsWindowVisible(hwnd):
                r = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                achadas.append((max(r.right - r.left, 0) * max(r.bottom - r.top, 0), hwnd))
            return True
        user32.EnumWindows(WNDENUMPROC(cb), 0)
        return sorted(achadas, reverse=True)
    try:
        t0 = time.time()
        js = []
        while time.time() - t0 < espera:
            js = janelas()
            if js and js[0][0] > 200 * 200:
                break
            time.sleep(0.5)
        if not js:
            log("  captura do Slide: a janela não apareceu")
            return None
        hwnd = js[0][1]
        user32.ShowWindow(hwnd, 3)          # maximiza
        user32.SetForegroundWindow(hwnd)
        time.sleep(max(espera - (time.time() - t0), 5.0))   # tempo para abrir o arquivo e desenhar o resultado
        hwnd = (janelas() or [(0, hwnd)])[0][1]
        if metodo and _escolher_metodo(hwnd, metodo):
            time.sleep(3.0)
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        img = _printwindow(hwnd)            # conteúdo da janela, mesmo atrás de outras
        if img is None:
            if not (r.right - r.left > 200 and r.bottom - r.top > 200 and r.left > -10000):
                log("  captura do Slide: janela sem tamanho válido")
                return None
            caixa = (max(r.left, 0) + 8, max(r.top, 0) + 8, r.right - 8, r.bottom - 8)
            img = ImageGrab.grab(bbox=caixa, all_screens=True)
        destino.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").save(destino)
        return str(destino)
    except Exception as e:  # noqa: BLE001
        log(f"  captura do Slide falhou: {type(e).__name__}: {e}")
        return None
    finally:
        try:
            proc.terminate()
        except Exception:  # noqa: BLE001
            pass


def _printwindow(hwnd):
    """Copia a janela pelo PrintWindow (PW_RENDERFULLCONTENT), sem depender de ela estar na frente."""
    import ctypes
    from ctypes import wintypes
    try:
        from PIL import Image
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        if w < 200 or h < 200:
            return None
        hdc_w = user32.GetWindowDC(hwnd)
        hdc = gdi32.CreateCompatibleDC(hdc_w)
        bmp = gdi32.CreateCompatibleBitmap(hdc_w, w, h)
        gdi32.SelectObject(hdc, bmp)
        ok = user32.PrintWindow(hwnd, hdc, 2)

        class BIH(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                        ("biClrImportant", wintypes.DWORD)]
        bi = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(hdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(hdc)
        user32.ReleaseDC(hwnd, hdc_w)
        if not ok:
            return None
        img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
        m = 8 if user32.IsZoomed(hwnd) else 0        # borda invisível da janela maximizada
        img = img.crop((m, m, w - m, h - m))
        if img.convert("L").getextrema()[1] < 10:     # tudo preto: a janela não desenhou
            return None
        return img
    except Exception:  # noqa: BLE001
        return None


def _escolher_metodo(hwnd, nome):
    """No SlideInterpret, escolhe o método na caixa da barra de ferramentas (ex.: 'Spencer'). True se trocou."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    CB_GETCOUNT, CB_GETLBTEXT, CB_GETLBTEXTLEN, CB_SETCURSEL = 0x0146, 0x0148, 0x0149, 0x014E
    WM_COMMAND, CBN_SELCHANGE = 0x0111, 1
    combos = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _):
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, cls, 64)
        if cls.value.lower() == "combobox":
            combos.append(h)
        return True
    user32.EnumChildWindows(hwnd, WNDENUMPROC(cb), 0)
    for c in combos:
        n = user32.SendMessageW(c, CB_GETCOUNT, 0, 0)
        for i in range(max(n, 0)):
            L = user32.SendMessageW(c, CB_GETLBTEXTLEN, i, 0)
            if L <= 0 or L > 200:
                continue
            b = ctypes.create_unicode_buffer(L + 1)
            user32.SendMessageW(c, CB_GETLBTEXT, i, b)
            if b.value.lower().startswith(nome.lower()):
                user32.SendMessageW(c, CB_SETCURSEL, i, 0)
                cid = user32.GetDlgCtrlID(c)
                user32.SendMessageW(user32.GetParent(c), WM_COMMAND, (CBN_SELCHANGE << 16) | (cid & 0xFFFF), c)
                return True
    return False


# ----------------------------------------------------------------------------- tabelas do Slide (Info Viewer)
CMD_INFO_VIEWER = 44104      # SlideInterpret: Analysis > Info Viewer
CMD_COPIAR = 57634           # Edit > Copy (copia o relatório do Info Viewer em HTML)
SECOES_INFO = {"Material Properties": "slide_tabela_materiais", "Support Properties": "slide_tabela_suportes"}


def _html_clipboard():
    import ctypes
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.GetClipboardData.restype = ctypes.c_void_p
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalSize.restype = ctypes.c_size_t
    fmt = u.RegisterClipboardFormatW("HTML Format")
    if not u.OpenClipboard(0):
        return None
    try:
        h = u.GetClipboardData(fmt)
        if not h:
            return None
        ptr = k.GlobalLock(ctypes.c_void_p(h))
        dado = ctypes.string_at(ptr, k.GlobalSize(ctypes.c_void_p(h)))
        k.GlobalUnlock(ctypes.c_void_p(h))
        return dado.decode("utf-8", "replace")
    finally:
        u.CloseClipboard()


def _secoes_info(html):
    """Corta do relatório do Info Viewer o estilo e as seções Material Properties e Support Properties."""
    import re
    estilo = re.search(r"<style.*?</style>", html, re.S)
    marcas = [(m.start(), m.group(1).strip()) for m in
              re.finditer(r'<p>(?:<br>)?<b><i><font style= "color:#000080; font-size:14pt">([^<]+)<', html)]
    out = {}
    for i, (ini, nome) in enumerate(marcas):
        if nome in SECOES_INFO:
            fim = marcas[i + 1][0] if i + 1 < len(marcas) else len(html)
            out[nome] = html[ini:fim]
    return (estilo.group(0) if estilo else ""), out


def _html_para_png(html_arq: Path, png: Path, largura=760):
    import subprocess
    from .documento import _navegador
    nav = _navegador()
    if not nav:
        return None
    subprocess.run([nav, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={largura},2400",
                    "--force-device-scale-factor=2", f"--screenshot={png}", html_arq.resolve().as_uri()],
                   capture_output=True, timeout=90)
    if not png.exists():
        return None
    from PIL import Image, ImageChops
    img = Image.open(png).convert("RGB")
    fundo = Image.new("RGB", img.size, (255, 255, 255))
    caixa = ImageChops.difference(img, fundo).getbbox()
    if caixa:
        img = img.crop((0, 0, min(img.width, caixa[2] + 24), min(img.height, caixa[3] + 24)))
    img.save(png)
    return png


def tabelas_slide(slim: Path, pasta: Path, exe_interpret: Path, espera=12.0, log=print):
    """Abre o .slim no SlideInterpret, abre o Info Viewer, copia o relatório (Edit > Copy) e transforma as tabelas
    'Material Properties' e 'Support Properties' do próprio Slide em imagens. Devolve {nome: png}."""
    import ctypes
    import subprocess
    from ctypes import wintypes
    if not Path(exe_interpret).exists():
        log(f"  tabelas do Slide: não achei {exe_interpret}")
        return {}
    u = ctypes.windll.user32
    proc = subprocess.Popen([str(exe_interpret), str(slim)], env=_env_slide())
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def janela():
        achadas = []

        def cb(hwnd, _):
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == proc.pid and u.IsWindowVisible(hwnd):
                r = wintypes.RECT()
                u.GetWindowRect(hwnd, ctypes.byref(r))
                achadas.append(((r.right - r.left) * (r.bottom - r.top), hwnd))
            return True
        u.EnumWindows(WNDENUMPROC(cb), 0)
        return max(achadas)[1] if achadas else None
    try:
        t0, hwnd = time.time(), None
        while time.time() - t0 < espera and hwnd is None:
            hwnd = janela()
            time.sleep(0.5)
        if hwnd is None:
            log("  tabelas do Slide: a janela não apareceu")
            return {}
        time.sleep(max(espera - (time.time() - t0), 4.0))
        html = None
        for _ in range(3):
            if u.OpenClipboard(0):
                u.EmptyClipboard()
                u.CloseClipboard()
            u.PostMessageW(hwnd, 0x0111, CMD_INFO_VIEWER, 0)
            time.sleep(4.0)
            u.PostMessageW(hwnd, 0x0111, CMD_COPIAR, 0)
            time.sleep(2.0)
            html = _html_clipboard()
            if html and "Material Properties" in html:
                break
        if not html:
            log("  tabelas do Slide: o Info Viewer não copiou o relatório")
            return {}
        estilo, secoes = _secoes_info(html)
        pasta.mkdir(parents=True, exist_ok=True)
        out = {}
        for nome, base in SECOES_INFO.items():
            if nome not in secoes:
                continue
            arq = pasta / f"{base}.html"
            arq.write_text(f"<!DOCTYPE html><html><head><meta charset='utf-8'>{estilo}</head><body>{secoes[nome]}"
                           "</body></html>", encoding="utf-8")
            png = _html_para_png(arq, pasta / f"{base}.png")
            if png:
                out[nome] = png
        return out
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            pass
