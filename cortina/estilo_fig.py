"""Estilo das figuras da memória: coloridas (o preto e branco é só do texto), com fonte serifada como o texto
(Times New Roman). Cores do modelo seguem as do PLAXIS/Slide: camadas em tons de terra, NA azul, estaca rosa,
tirantes azuis, cunha ativa vermelha, passiva verde."""
from __future__ import annotations

PRETO, CINZA_ESC, CINZA, CINZA_CL, BRANCO = "#000000", "#404040", "#707070", "#d9d9d9", "#ffffff"
LINHAS = ["-", "--", "-.", ":", (0, (5, 1, 1, 1, 1, 1)), (0, (8, 2))]
MARCAS = ["o", "s", "^", "v", "D", "x"]
HACHURAS = ["..", "///", "\\\\\\", "xx", "--", "++", "oo", "||"]
CORES = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#e377c2", "#17becf", "#7f7f7f", "#bcbd22"]
CORES_CAMADAS = ["#f3e9d2", "#e6d5b8", "#cdbb9a", "#c9d9a6", "#b8a682", "#a3926c", "#d8c3a5", "#bfa98a"]
AZUL, ROSA, VERMELHO, VERDE = "#1566d1", "#c2185b", "#d62828", "#2e9e5b"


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
        "axes.prop_cycle": cycler(color=CORES),
        "legend.edgecolor": PRETO, "legend.fancybox": False, "legend.framealpha": 1.0,
        "savefig.facecolor": BRANCO,
    })
    return p
