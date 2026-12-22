"""Vista 3D (axonométrica) de uma contenção para a memória de cálculo: o corte 2D extrudado fora do plano, com as
camadas, o paramento, as cabeças e os elementos (grampos, tirantes) dentro do solo. Par de interface/vista3d.js e,
como ele, sem nada específico do solo grampeado: serve aos outros apps mudando só o modelo.

    figura(modelo, arquivo, titulo="")
    modelo = {terreno: [(x, y), ...] (da esquerda para a direita, passando pela face), fundo: y_min,
              camadas: [{"y_topo", "y_base", "cor"}], paramento: [(x0, y0), (x1, y1)],
              elementos: [((x1, y1), (x2, y2)), ...], espacamento: S_h, colunas: 5}

do_item(p, item) monta o modelo a partir de uma alternativa da cortina atirantada: estacas (cinza-rosado, até a
ponta), tirantes (trecho livre fino, bulbo grosso) e viga de coroamento, se houver.
"""
from __future__ import annotations

import math

from . import estilo_fig as EF


def _faixa(pol, yb, yt):
    """Polígono recortado à faixa yb ≤ y ≤ yt (Sutherland–Hodgman)."""
    def corta(pts, dentro, cruza):
        out = []
        for i, a in enumerate(pts):
            b = pts[(i + 1) % len(pts)]
            if dentro(a):
                out.append(a)
            if dentro(a) != dentro(b):
                out.append(cruza(a, b))
        return out
    em = lambda y0: (lambda a, b: (a[0] + (b[0] - a[0]) * (y0 - a[1]) / (b[1] - a[1]), y0))
    r = corta(pol, lambda q: q[1] >= yb - 1e-9, em(yb))
    return corta(r, lambda q: q[1] <= yt + 1e-9, em(yt)) if r else r


def do_item(p, item, colunas=4):
    """Modelo da vista 3D de uma alternativa da cortina atirantada: terreno (seção 2), escavação, estacas,
    viga de coroamento (se houver) e tirantes (trecho livre e bulbo), num trecho com `colunas` tirantes por linha."""
    from . import terreno as TER
    alt, r = item["alt"], item["manual"]
    H, D = r["H"], r["D"]
    a = math.radians(alt["alfa"])
    xp = max([(li["L_livre"] + li["L_bulbo"]) * math.cos(a) for li in r["linhas"]] + [H])
    xmin, xmax = -0.6 * H, xp + 0.3 * H
    ter = [(xmin, -H), (0.0, -H), (0.0, 0.0)] + TER.perfil(p, 0.0, xmax)
    fundo = -(H + D) - 1.0
    ytopo = max(y for _, y in ter)
    cams, z = [], 0.0
    for k, cm in enumerate(p["camadas"]):
        cams.append({"y_topo": ytopo + 1 if k == 0 else -z, "y_base": max(-(z + cm["espessura"]), fundo),
                     "cor": EF.CORES_CAMADAS[k % len(EF.CORES_CAMADAS)]})
        z += cm["espessura"]
    cams[-1]["y_base"] = fundo
    els = []
    for li in r["linhas"]:
        L1, L = li["L_livre"], li["L_livre"] + li["L_bulbo"]
        c0 = (0.0, -li["z"])
        els.append({"p1": c0, "p2": (L1 * math.cos(a), -li["z"] - L1 * math.sin(a)), "tipo": "livre"})
        els.append({"p1": (L1 * math.cos(a), -li["z"] - L1 * math.sin(a)),
                    "p2": (L * math.cos(a), -li["z"] - L * math.sin(a)), "tipo": "bulbo"})
    return {"terreno": ter, "fundo": fundo, "camadas": cams, "paramento": [(0.0, -H), (0.0, 0.0)],
            "elementos": els, "espacamento": alt["s"], "colunas": colunas,
            "estacas": {"x": 0.0, "topo": 0.0, "ponta": -(H + D), "D": p["D_estaca"], "espacamento": p["s_estaca"]},
            "viga": (p["b_viga"], p["h_viga"]) if alt.get("viga_topo") else None}


def figura(m, arq, titulo="", azim=-128, elev=22):
    plt = EF.plt()
    from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection
    Z = m["colunas"] * m["espacamento"]
    ter, yb = m["terreno"], m["fundo"]
    xmin, xmax = ter[0][0], ter[-1][0]
    solo = ter + [(xmax, yb), (xmin, yb)]
    fig = plt.figure(figsize=(8.0, 5.6))
    ax = fig.add_subplot(projection="3d")
    # eixos do matplotlib: x = corte, y = fora do plano, z = para cima
    P = lambda x, y, z: (x, z, y)
    faces, cores, bordas = [], [], []
    for z in (0.0, Z):
        for c in m["camadas"]:
            pol = _faixa(solo, max(c["y_base"], yb), c["y_topo"])
            if len(pol) >= 3:
                faces.append([P(x, y, z) for x, y in pol]); cores.append(c["cor"]); bordas.append("#7a6a4a")
    par = m.get("paramento")
    for a, b in zip(ter, ter[1:]):
        e_par = par and abs(a[0] - par[0][0]) < 1e-6 and abs(a[1] - par[0][1]) < 1e-6 and \
            abs(b[0] - par[1][0]) < 1e-6 and abs(b[1] - par[1][1]) < 1e-6
        faces.append([P(a[0], a[1], 0), P(b[0], b[1], 0), P(b[0], b[1], Z), P(a[0], a[1], Z)])
        cores.append("#b9bcc2" if e_par else "#e8d89a"); bordas.append("#e53935" if e_par else "#9a8a5a")
    for quad in ([(xmax, ter[-1][1]), (xmax, yb)], [(xmin, yb), (xmax, yb)], [(xmin, ter[0][1]), (xmin, yb)]):
        (x0, y0), (x1, y1) = quad
        faces.append([P(x0, y0, 0), P(x1, y1, 0), P(x1, y1, Z), P(x0, y0, Z)]); cores.append("#cdbb9a"); bordas.append("#7a6a4a")
    linhas, larg, corl, cab = [], [], [], []
    for el in m["elementos"]:
        (x1, y1), (x2, y2) = el["p1"], el["p2"]
        for k in range(m["colunas"]):
            z = (k + 0.5) * m["espacamento"]
            linhas.append([P(x1, y1, z), P(x2, y2, z)])
            larg.append(3.2 if el.get("tipo") == "bulbo" else 1.0)
            corl.append("#1565c0" if el.get("tipo") == "bulbo" else "#111111")
            if el.get("tipo") != "bulbo":
                cab.append(P(x1 - 0.03, y1, z))
    est = m.get("estacas")
    if est:
        n = max(int(Z / est["espacamento"] + 1e-6), 1)
        for j in range(n):
            z = (j + 0.5) * est["espacamento"]
            linhas.append([P(est["x"], est["topo"], z), P(est["x"], est["ponta"], z)])
            larg.append(5.0)
            corl.append("#d81b60")
    if m.get("viga"):
        b, h = m["viga"]
        for x0, x1_ in ((-b / 2, b / 2),):
            faces.append([P(x0, 0, 0), P(x1_, 0, 0), P(x1_, 0, Z), P(x0, 0, Z)]); cores.append("#9e9e9e"); bordas.append("#555555")
            faces.append([P(x0, -h, 0), P(x0, 0, 0), P(x0, 0, Z), P(x0, -h, Z)]); cores.append("#bdbdbd"); bordas.append("#555555")
    ax.computed_zorder = False      # solo semitransparente por baixo, grampos e cabeças por cima
    ax.add_collection3d(Poly3DCollection(faces, facecolors=cores, edgecolors=bordas, linewidths=0.5, alpha=0.5,
                                         zorder=1))
    ax.add_collection3d(Line3DCollection(linhas, colors=corl, linewidths=larg, zorder=2))
    xs, ys, zs = zip(*cab)
    ax.scatter(xs, ys, zs, s=10, color="#0d1b7a", depthshade=False, zorder=3)
    ytop = max(y for _, y in ter)
    ax.set_xlim(xmin, xmax); ax.set_ylim(0, Z); ax.set_zlim(yb, ytop)
    ax.set_box_aspect((xmax - xmin, Z, ytop - yb))
    ax.view_init(elev=elev, azim=azim)
    ax.set_xlabel("x (m)", fontsize=7); ax.set_ylabel("fora do plano (m)", fontsize=7); ax.set_zlabel("y (m)", fontsize=7)
    ax.tick_params(labelsize=6)
    if titulo:
        ax.set_title(titulo, fontsize=9)
    fig.savefig(arq, dpi=170, bbox_inches="tight")
    plt.close(fig)
    return str(arq)
