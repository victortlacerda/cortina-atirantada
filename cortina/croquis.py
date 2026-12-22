"""Croquis em escala da cortina atirantada: vista frontal, corte transversal e tirantes ao longo do eixo.

Módulo comum do PLAXIS e do Slide: recebe um dicionário neutro (dados_de_alternativa monta a partir do projeto)
e grava PNG com matplotlib. Mesmo estilo do memorial (Claude Doc): estacas em rosa, longarina em laranja,
cabeças e bulbos em azul rgb(21, 102, 209).

    figs = desenhar_todos(dados_de_alternativa(projeto, item), pasta, prefixo="alt")
    # -> [(arquivo, legenda), ...] para vista frontal, corte e tirantes no eixo

Dicionário neutro (unidades m, kN, kPa; profundidades positivas para baixo a partir do topo):
    titulo, H, D (ficha), D_estaca, s_estaca, q, zw (NA, None = sem NA),
    camadas: [{nome, z_topo, z_base}], phi_cunha (graus, para a cunha ativa),
    tirantes: [{nome, z, alfa, L_livre, L_bulbo, D_bulbo, s, n_cord, T, L_cunha, folga}]
"""
from __future__ import annotations

import math

from . import terreno as TER
from pathlib import Path

AZUL = (21 / 255, 102 / 255, 209 / 255)
ROSA = "#c2185b"
ROSA_CLARO = "#f8d7e3"
LARANJA = "#e07b00"
LARANJA_CLARO = "#ffe2bf"
CINZA = "#555555"
VERMELHO = "#d62828"
CORES_CAMADAS = ["#f3e9d2", "#e6d5b8", "#cdbb9a", "#b8a682", "#a3926c"]


def _plt():
    from . import estilo_fig as EF
    return EF.plt()


def br(x, n=1):
    return f"{x:.{n}f}".replace(".", ",")


# ------------------------------------------------------------------ dados
def comprimento_cunha(H, z, alfa, phi):
    """Distância da cabeça até a cunha ativa de Rankine (45 + φ/2) que parte do pé da escavação."""
    a, th = math.radians(alfa), math.radians(45 + phi / 2)
    return max((H - z) / (math.cos(a) * math.tan(th) + math.sin(a)), 0.0)


def dados_de_alternativa(p, item, titulo=None):
    """Dicionário neutro a partir do projeto (entrada) e de uma alternativa {"alt", "manual"}."""
    alt, r = item["alt"], item["manual"]
    H, D = r["H"], r["D"]
    camadas, z = [], 0.0
    for cm in p["camadas"]:
        camadas.append({"nome": cm["nome"], "z_topo": z, "z_base": z + cm["espessura"], "phi": cm["phi"], "c": cm["c"]})
        z += cm["espessura"]
    camadas[-1]["z_base"] = max(camadas[-1]["z_base"], H + D + 3.0)
    tir = []
    for li in r["linhas"]:
        tir.append({"nome": li["nome"], "z": li["z"], "alfa": alt["alfa"], "L_livre": li["L_livre"], "L_bulbo": li["L_bulbo"],
                    "D_bulbo": p["D_bulbo"], "s": alt["s"], "n_cord": li["n_cord"], "aco": li.get("aco_curto") or f"{li['n_cord']} cord.", "T": li["T"],
                    "L_cunha": li["L_cunha"], "folga": li["folga_cunha"]})
    return {"titulo": titulo or "", "H": H, "D": D, "D_estaca": p["D_estaca"], "s_estaca": p["s_estaca"],
            "q": p["q"], "zw": p["zw"] if p["zw"] < H + D + 3 else None, "camadas": camadas,
            "phi_cunha": r.get("phi_medio", camadas[0]["phi"]), "tirantes": tir,
            "viga": (p["b_viga"], p["h_viga"]) if alt.get("viga_topo") else None,
            "terreno": [(0.0, 0.0)] + TER.perfil(p, 0.0, 200.0), "terreno_txt": TER.descricao(p),
            "vista3d": _vista3d(p, item)}


def _vista3d(p, item):
    from . import vista3d
    try:
        return vista3d.do_item(p, item)
    except Exception:          # a vista 3D é só ilustração: sem ela os outros croquis seguem
        return None


# ------------------------------------------------------------------ vista frontal
def vista_frontal(d, arquivo, trecho=None):
    """Trecho da cortina visto do lado escavado: estacas, longarinas, cabeças dos tirantes e cotas."""
    plt = _plt()
    s_t = max(t["s"] for t in d["tirantes"]) if d["tirantes"] else 2.0
    trecho = trecho or max(8.0, 4 * s_t)
    De, se, H, D = d["D_estaca"], d["s_estaca"], d["H"], d["D"]
    n_est = int(round(trecho / se))
    largura = n_est * se
    zmax = H + min(D, 2.5)
    fig, ax = plt.subplots(figsize=(10, 0.62 * zmax + 2.2))
    ax.set_xlim(-2.6, largura + 3.2)
    ax.set_ylim(zmax + 0.9, -1.4)
    ax.set_aspect("equal")
    ax.axis("off")
    # fundo da escavação e solo abaixo
    ax.add_patch(plt.Rectangle((-0.2, H), largura + 0.4, zmax - H + 0.3, color="#e9e9e9", zorder=0))
    ax.plot([-0.2, largura + 0.2], [H, H], color=CINZA, lw=1)
    # estacas
    for i in range(n_est):
        xc = se / 2 + i * se
        ax.add_patch(plt.Rectangle((xc - De / 2, 0), De, zmax, facecolor=ROSA_CLARO, edgecolor=ROSA, lw=1.2, zorder=2))
    if d.get("viga"):
        ax.add_patch(plt.Rectangle((-0.1, 0), largura + 0.2, d["viga"][1], facecolor="#d9d9d9", edgecolor=CINZA,
                                   lw=1.2, zorder=3.5))
        ax.text(largura / 2, d["viga"][1] / 2, "viga de coroamento", ha="center", va="center", fontsize=8, zorder=6)
    # longarinas e cabeças (no vão entre estacas, a cada s)
    for t in d["tirantes"]:
        if d.get("viga") and t["z"] <= d["viga"][1]:
            n_cab = int(round(t["s"] / se))
            for i in range(n_est):
                if i % max(n_cab, 1) == 0 and (i + 1) * se < largura + 1e-9:
                    ax.plot((i + 1) * se, t["z"], "o", ms=9, color=AZUL, zorder=7)
            ax.text(-0.35, t["z"], f"{t['nome']} (−{br(t['z'])})", ha="right", va="center", fontsize=9, fontweight="bold")
            continue
        ax.add_patch(plt.Rectangle((0.05, t["z"] - 0.3), largura - 0.1, 0.6, facecolor=LARANJA_CLARO,
                                   edgecolor=LARANJA, lw=1.2, alpha=0.9, zorder=3))
        n_cab = int(round(t["s"] / se))
        for i in range(n_est):
            if i % max(n_cab, 1) == 0 and (i + 1) * se < largura + 1e-9:
                ax.plot((i + 1) * se, t["z"], "o", ms=9, color=AZUL, zorder=4)
        ax.text(-0.35, t["z"], f"{t['nome']} (−{br(t['z'])})", ha="right", va="center", fontsize=9, fontweight="bold")
    ax.text(-0.35, 0, "topo 0,0", ha="right", va="center", fontsize=9)
    ax.text(-0.35, H, f"fundo −{br(H)}", ha="right", va="center", fontsize=9)
    # cotas verticais à direita
    xc = largura + 0.5
    niveis = [0.0] + [t["z"] for t in d["tirantes"]] + [H]
    ax.plot([xc, xc], [0, H], color=CINZA, lw=0.8)
    for a, b in zip(niveis[:-1], niveis[1:]):
        ax.plot([xc - 0.12, xc + 0.12], [a, a], color=CINZA, lw=0.8)
        ax.text(xc + 0.2, (a + b) / 2, f"{br(b - a)} m", va="center", fontsize=9)
    ax.plot([xc - 0.12, xc + 0.12], [H, H], color=CINZA, lw=0.8)
    ax.text(xc + 0.2, H + 0.6, f"ficha {br(D)} m (até −{br(H + D)})", va="center", fontsize=9)
    # cotas horizontais no topo
    def cota_h(x1, x2, y, txt):
        ax.annotate("", (x1, y), (x2, y), arrowprops=dict(arrowstyle="<->", color=CINZA, lw=0.8))
        ax.text((x1 + x2) / 2, y - 0.15, txt, ha="center", va="bottom", fontsize=8.5)
    cota_h(se / 2, se / 2 + se, -0.45, f"{br(se)} m entre eixos")
    x0 = se / 2 + 2 * se
    cota_h(x0 - De / 2, x0 + De / 2, -0.45, f"D {br(De, 2)} m")
    cota_h(x0 + De / 2, x0 + se - De / 2, -1.05, f"vão {br(se - De, 2)} m")
    if d["tirantes"]:     # uma cota só, abaixo da última linha (todas têm o mesmo s)
        t = d["tirantes"][-1]
        n_cab = max(int(round(t["s"] / se)), 1)
        if (1 + n_cab) * se < largura:
            cota_h(se, (1 + n_cab) * se, t["z"] + 0.75, f"{br(t['s'])} m entre tirantes")
    # legenda
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color=AZUL, ms=8, label="cabeça do tirante"),
                       Patch(facecolor=LARANJA_CLARO, edgecolor=LARANJA, label="longarina"),
                       Patch(facecolor=ROSA_CLARO, edgecolor=ROSA, label=f"estacão {br(De * 100, 0)} cm")],
              loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=3, fontsize=9, frameon=False)
    n_lin = len(d["tirantes"])
    ax.set_title(f"Vista frontal: {n_lin} linha(s) de tirantes, um a cada {br(s_t)} m "
                 f"(trecho de {br(largura, 0)} m visto do lado escavado)", fontsize=11, loc="left")
    fig.tight_layout()
    fig.savefig(arquivo, dpi=150)
    plt.close(fig)
    return str(arquivo)


# ------------------------------------------------------------------ corte transversal
def corte(d, arquivo):
    """Corte em escala: camadas, NA, escavação, estaca, tirantes (livre e bulbo), cunha ativa e passiva."""
    plt = _plt()
    H, D = d["H"], d["D"]
    zmax = H + D + 1.5
    xmax = max(t["L_livre"] * math.cos(math.radians(t["alfa"])) + t["L_bulbo"] * math.cos(math.radians(t["alfa"]))
               for t in d["tirantes"]) + 2.0 if d["tirantes"] else 12.0
    xmin = -0.45 * H - 1.0
    from shapely.geometry import Polygon, box
    ter = d.get("terreno") or [(0.0, 0.0), (xmax + 1, 0.0)]
    yter = lambda x: next((y0 + (y1 - y0) * (x - x0) / (x1 - x0) for (x0, y0), (x1, y1) in zip(ter, ter[1:])
                           if x0 - 1e-9 <= x <= x1 + 1e-9 and x1 > x0), ter[-1][1])
    terz = [(x, -y) for x, y in ter if x < xmax + 1] + [(xmax + 1, -yter(xmax + 1))]
    ztop = min(0.0, min(z for _, z in terz))
    fig, ax = plt.subplots(figsize=(11, 11 * (zmax + 2 - ztop) / (xmax - xmin + 1)))
    ax.set_xlim(xmin, xmax + 1)
    ax.set_ylim(zmax, ztop - 2.2)
    ax.set_aspect("equal")
    ax.axis("off")
    solo = Polygon(terz + [(xmax + 1, zmax), (0.0, zmax)])
    # camadas (lado contido, recortado pelo terreno, e abaixo do fundo do lado escavado)
    for i, c in enumerate(d["camadas"]):
        zt, zb = c["z_topo"], min(c["z_base"], zmax)
        if zt >= zmax:
            continue
        cor = CORES_CAMADAS[i % len(CORES_CAMADAS)]
        pedaco = solo.intersection(box(0.0, ztop - 1 if i == 0 else zt, xmax + 1, zb))
        for pol in getattr(pedaco, "geoms", [pedaco]):
            if pol.geom_type == "Polygon" and pol.area > 1e-9:
                ax.add_patch(plt.Polygon(list(pol.exterior.coords), closed=True, color=cor, zorder=0))
        if zb > H:
            ax.add_patch(plt.Rectangle((xmin, max(zt, H)), -xmin, zb - max(zt, H), color=cor, zorder=0))
        # nome no pé da camada, longe das pontas dos tirantes
        ax.text(xmax + 0.8, zb - 0.25, c["nome"], ha="right", va="bottom", fontsize=8.5, color="#5b4a2f")
        if zt > 0:
            ax.plot([xmin, xmax + 1], [zt, zt], color="#8a7a5a", lw=0.6, ls="--")
    # NA
    if d.get("zw") is not None and d["zw"] < zmax:
        ax.plot([xmin, xmax + 1], [d["zw"], d["zw"]], color=AZUL, lw=1, ls="-.")
        ax.text(xmin + 0.1, d["zw"] - 0.15, f"NA −{br(d['zw'])}", color=AZUL, fontsize=8.5)
    # sobrecarga
    if d.get("q"):
        for x in range(1, int(xmax) + 1, 2):
            z0 = -yter(x)
            ax.annotate("", (x, z0), (x, z0 - 1.0), arrowprops=dict(arrowstyle="->", color=CINZA, lw=0.8))
        ax.text(xmax / 2, -yter(xmax / 2) - 1.25, f"sobrecarga q = {br(d['q'], 0)} kPa", ha="center", fontsize=8.5)
    # cunha ativa (do pé da escavação) e passiva (até a ponta)
    th = math.radians(45 + d["phi_cunha"] / 2)
    ax.fill([0, H / math.tan(th), 0], [H, 0, 0], color=VERMELHO, alpha=0.10, zorder=1)
    ax.plot([0, H / math.tan(th)], [H, 0], color=VERMELHO, lw=1.2, ls="--")
    ax.text(H / math.tan(th) * 0.35, H * 0.45, f"zona ativa\n(45 + φ/2 = {br(math.degrees(th))}°)",
            color=VERMELHO, fontsize=8.5, ha="center")
    tp = math.radians(45 - d["phi_cunha"] / 2)
    ax.fill([0, -D / math.tan(tp), 0], [H + D, H, H], color="#2e9e5b", alpha=0.12, zorder=1)
    ax.plot([0, -D / math.tan(tp)], [H + D, H], color="#2e9e5b", lw=1.2, ls="--")
    ax.text(-D / math.tan(tp) * 0.45, H + D * 0.35, "zona\npassiva", color="#2e9e5b", fontsize=8.5, ha="center")
    if d.get("viga"):
        b, h = d["viga"]
        ax.add_patch(plt.Rectangle((-b / 2, 0), b, h, facecolor="#d9d9d9", edgecolor=CINZA, lw=1.2, zorder=3.6))
    # estaca
    ax.add_patch(plt.Rectangle((-d["D_estaca"] / 2, 0), d["D_estaca"], H + D, facecolor=ROSA_CLARO,
                               edgecolor=ROSA, lw=1.2, zorder=3))
    # tirantes
    for t in d["tirantes"]:
        a = math.radians(t["alfa"])
        x1, z1 = t["L_livre"] * math.cos(a), t["z"] + t["L_livre"] * math.sin(a)
        L = t["L_livre"] + t["L_bulbo"]
        x2, z2 = L * math.cos(a), t["z"] + L * math.sin(a)
        ax.plot([0, x1], [t["z"], z1], color="k", lw=1.2, zorder=4)
        ax.plot([x1, x2], [z1, z2], color=AZUL, lw=6, solid_capstyle="round", zorder=4)
        ax.plot(0, t["z"], "o", color=AZUL, ms=7, zorder=5)
        ax.text(x2 + 0.3, z2, f"{t['nome']}: livre {br(t['L_livre'])} + bulbo {br(t['L_bulbo'])} m, "
                f"{t['alfa']:.0f}°, {t.get('aco') or str(t['n_cord']) + ' cord.'}", fontsize=8, va="center", zorder=6,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
        ax.text(-0.5, t["z"], f"{t['nome']} −{br(t['z'])}", ha="right", va="center", fontsize=8.5, fontweight="bold")
    # escavação, cotas
    ax.plot([xmin, 0], [H, H], color=CINZA, lw=1.2)
    ax.plot([x for x, _ in terz], [z for _, z in terz], color=CINZA, lw=1.2)
    if any(abs(z) > 1e-9 for _, z in terz):
        ax.text(xmax + 0.8, min(z for _, z in terz) - 0.3, "terreno: " + d.get("terreno_txt", ""), ha="right",
                va="bottom", fontsize=8, color="#5b4a2f")
    xc = xmin + 0.5
    for a, b, txt in ((0, H, f"H = {br(H)} m"), (H, H + D, f"ficha {br(D)} m")):
        ax.annotate("", (xc, a), (xc, b), arrowprops=dict(arrowstyle="<->", color=CINZA, lw=0.8))
        ax.text(xc + 0.2, (a + b) / 2, txt, fontsize=8.5, va="center")
    titulo = "Corte transversal em escala" + (f": {d['titulo']}" if d.get("titulo") else "")
    ax.set_title(titulo[:120], fontsize=10.5, loc="left")
    fig.tight_layout()
    fig.savefig(arquivo, dpi=150)
    plt.close(fig)
    return str(arquivo)


# ------------------------------------------------------------------ tirantes no eixo
def tirantes_eixo(d, arquivo):
    """Cada tirante ao longo do próprio eixo: cunha ativa, folga, mínimo, livre adotado, bulbo e total."""
    plt = _plt()
    tir = d["tirantes"]
    Lmax = max(t["L_livre"] + t["L_bulbo"] for t in tir) if tir else 10
    fig, ax = plt.subplots(figsize=(11, 1.75 * len(tir) + 0.9))
    ax.set_xlim(-4.6, Lmax + 0.8)
    ax.set_ylim(len(tir) * 2.0 - 0.3, -0.9)
    ax.axis("off")

    def cota(x1, x2, y, txt, cor=CINZA):
        ax.plot([x1, x2], [y, y], color=cor, lw=0.8)
        ax.plot([x1, x1], [y - 0.08, y + 0.08], color=cor, lw=0.8)
        ax.plot([x2, x2], [y - 0.08, y + 0.08], color=cor, lw=0.8)
        ax.text((x1 + x2) / 2, y - 0.1, txt, ha="center", va="bottom", fontsize=8.5)

    for k, t in enumerate(tir):
        y = k * 2.0 + 0.4
        L = t["L_livre"] + t["L_bulbo"]
        minimo = t["L_cunha"] + t["folga"]
        ax.plot([0, t["L_livre"]], [y, y], color="k", lw=1.3)
        ax.plot([t["L_livre"], L], [y, y], color=AZUL, lw=7, solid_capstyle="round")
        ax.plot(0, y, "o", color="white", mec="k", ms=7)
        ax.plot([t["L_cunha"]] * 2, [y - 0.25, y + 0.25], color=VERMELHO, lw=1.5, ls="--")
        ax.text(t["L_cunha"], y + 0.45, "cunha ativa", ha="center", fontsize=8, color=VERMELHO)
        ax.plot([minimo] * 2, [y - 0.25, y + 0.25], color=CINZA, lw=1, ls=":")
        ax.text(minimo, y + 0.45, f"mínimo {br(minimo, 2)}", ha="center", fontsize=8, color=CINZA)
        cota(0, t["L_livre"], y - 0.85, f"livre adotado {br(t['L_livre'])}")
        cota(t["L_livre"], L, y - 0.85, f"bulbo {br(t['L_bulbo'])} (D = {br(t['D_bulbo'], 2)} m)")
        cota(0, t["L_cunha"], y - 0.45, f"L_c = {br(t['L_cunha'], 2)}")
        cota(t["L_cunha"], minimo, y - 0.45, f"folga {br(t['folga'])}")
        cota(0, L, y + 0.8, f"comprimento total {br(L)} m")
        Ttxt = f"T = {br(t['T'], 0)} kN" if t.get("T") else ""
        ax.text(-4.5, y - 0.3, t["nome"], fontsize=11, fontweight="bold", va="center")
        ax.text(-4.5, y + 0.15, f"cabeça a −{br(t['z'])} m\nα = {t['alfa']:.0f}° · {t.get('aco') or str(t['n_cord']) + ' cord.'}\n"
                f"{Ttxt} (s = {br(t['s'])} m)", fontsize=8.5, va="top")
    ax.set_title("Tirantes ao longo do próprio eixo, em escala: o bulbo começa depois da cunha ativa mais a folga",
                 fontsize=10.5, loc="left")
    fig.tight_layout()
    fig.savefig(arquivo, dpi=150)
    plt.close(fig)
    return str(arquivo)


def desenhar_todos(d, pasta, prefixo="croqui"):
    """Grava os três croquis e devolve [(arquivo, legenda), ...]."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    return [
        (vista_frontal(d, pasta / f"{prefixo}_vista_frontal.png"),
         "Vista frontal em escala: estacas, longarinas e cabeças dos tirantes, com cotas."),
        (corte(d, pasta / f"{prefixo}_corte.png"),
         "Corte transversal em escala: camadas, NA, zonas ativa e passiva, trecho livre e bulbo de cada tirante."),
        (tirantes_eixo(d, pasta / f"{prefixo}_tirantes.png"),
         "Tirantes ao longo do eixo: cunha ativa, folga, comprimento mínimo, livre adotado e bulbo."),
    ] + _fig3d(d, pasta, prefixo)


def _fig3d(d, pasta, prefixo):
    if not d.get("vista3d"):
        return []
    from . import vista3d
    m = d["vista3d"]
    arq = vista3d.figura(m, pasta / f"{prefixo}_3d.png")
    return [(arq, f"Vista 3D de um trecho com {m['colunas']} tirantes por linha (s = {br(m['espacamento'])} m): terreno, "
                  "camadas, estacas (rosa, até a ponta), trecho livre (preto) e bulbo (azul) dos tirantes"
                  + (" e viga de coroamento (cinza)" if m.get("viga") else "") + ".")]


def grafico_viga(curvas, H, tirantes, arquivo, titulo=""):
    """Deslocamento horizontal e momento ao longo da estaca. curvas: [(rótulo, z, u_mm, M), ...]."""
    plt = _plt()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 6), sharey=True)
    for rot, z, u, M in curvas:
        a1.plot(u, z, lw=1.6, label=rot)
        if M is not None:
            a2.plot(M, z, lw=1.6, label=rot)
    for a in (a1, a2):
        a.axhline(H, color=CINZA, ls="--", lw=0.8)
        for t in tirantes:
            a.axhline(t, color=AZUL, ls=":", lw=0.8)
        a.axvline(0, color="k", lw=0.6)
        a.grid(alpha=0.3)
    a1.invert_yaxis()
    a1.set_ylabel("profundidade (m)")
    a1.set_xlabel("deslocamento horizontal (mm), + para a escavação")
    a2.set_xlabel("momento fletor (kN·m/m)")
    from . import graficos as G
    for a, i in ((a1, 2), (a2, 3)):
        for k, cv in enumerate(curvas):
            if cv[i] is not None:
                G._marca_max(a, cv[i], cv[1], f"C{k}", "mm" if i == 2 else "kN·m/m", 1 if i == 2 else 0, dy=30 * k)
        G._legenda_abaixo(a, fs=8, dy=-0.12)
    a1.text(0.02, H, " fundo", va="bottom", fontsize=8, color=CINZA, transform=a1.get_yaxis_transform())
    fig.suptitle(titulo, fontsize=10.5, x=0.02, ha="left")
    fig.tight_layout()
    fig.savefig(arquivo, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return str(arquivo)
