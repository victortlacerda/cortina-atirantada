"""Estilo das figuras da memória: técnico, preto e branco (tons de cinza, hachuras e tipos de linha), fonte
serifada como o texto (Times New Roman), para imprimir igual em impressora monocromática."""
from __future__ import annotations

PRETO, CINZA_ESC, CINZA, CINZA_CL, BRANCO = "#000000", "#404040", "#707070", "#d9d9d9", "#ffffff"
LINHAS = ["-", "--", "-.", ":", (0, (5, 1, 1, 1, 1, 1)), (0, (8, 2))]
MARCAS = ["o", "s", "^", "v", "D", "x"]
HACHURAS = ["..", "///", "\\\\\\", "xx", "--", "++", "oo", "||"]


def plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as p
    from cycler import cycler
    p.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "font.size": 10,
        "axes.edgecolor": PRETO, "axes.labelcolor": PRETO, "xtick.color": PRETO, "ytick.color": PRETO,
        "text.color": PRETO, "axes.linewidth": 0.8, "grid.color": "#b0b0b0", "grid.linewidth": 0.4,
        "axes.prop_cycle": cycler(color=[PRETO]),
        "legend.edgecolor": PRETO, "legend.fancybox": False, "legend.framealpha": 1.0,
        "savefig.facecolor": BRANCO,
    })
    return p
