"""Textos da entrada no programa do GEO5: troca os nomes do PLAXIS e do Slide pelos nomes reais do GEO5.

Cada parêntese que cita o PLAXIS ou o Slide vira o nome equivalente do GEO5 quando ele existe (tabela abaixo,
na ordem: o primeiro termo achado vale) e some quando não existe (malha, Hardening Soil, mola da viga de coroamento,
grelha do Slide...). Frases que ainda citem o PLAXIS ou o Slide saem.
"""
from __future__ import annotations

import re

SC, SS = "Sheeting Check", "Slope Stability"
MAPA = [
    ("Fixed-end anchor", None),                      # a viga de coroamento com rigidez não entra no GEO5
    ("Hardening Soil", None), ("Mesh", None), ("Material model", None), ("Grid", None), ("Radius Increment", None),
    ("Slices", None), ("Minimum Depth", None), ("Initial phase", None), ("u_y", None), ("Strength: Manual", None),
    ("Force Application", None),
    ("Unit Weight of Water", "o GEO5 usa o seu γw"), ("WaterWeight", "o GEO5 usa o seu γw"),
    ("|u_x| da Plate", f"deslocamento da parede no {SC}"), ("|u|", None),
    ("ΣMsf", f"Factor of safety do {SS}"), ("Factor of Safety", f"Factor of safety do {SS}"),
    ("Staged construction", f"Stages de escavação no {SC}"),
    ("Model contour", f"Interface no {SS}"), ("External Boundary", f"Interface no {SS}"),
    ("Soil polygons", f"Interface no {SS}"),
    ("Line load", "Surcharge, strip, no GEO5"), ("Distributed Load", "Surcharge, strip, no GEO5"),
    ("Water level", "Water, GWT, no GEO5"), ("Water Table", "Water, GWT, no GEO5"),
    ("Pile Shear Strength", f"Shear strength da Anti-slide pile no {SS}"),
    ("Micro Pile", f"Anti-slide pile no {SS}"),
    ("Unit Weight do concreto", None), ("w da Plate", None),
    ("Plate", f"Geometry no {SC}: parede de concreto com o mesmo EI por metro"),
    ("Node-to-node anchor", "Anchors no GEO5: free length e área do aço"),
    ("Embedded beam row", "Anchors no GEO5: root length"), ("Bond Length", "Anchors no GEO5: root length"),
    ("Grouted Tieback", "Anchors no GEO5"), ("Tensile Capacity", "Anchors no GEO5"),
    ("Skin resistance", f"Kranz no {SC}"), ("Bond Strength", "pull-out resistance no GEO5"),
    ("embedded beam", "Nails no GEO5"), ("Lspacing", "spacing no GEO5"), ("Out-of-Plane Spacing", "spacing no GEO5"),
    ("Mohr-Coulomb", "Mohr-Coulomb no GEO5"),
]
PROG = r"\b(?:PLAXIS|Slide)\b"


def _troca(m):
    dentro = m.group(1)
    for termo, geo5 in MAPA:
        if termo in dentro:
            return f" ({geo5})" if geo5 else ""
    return ""


def traduzir(texto):
    if not texto:
        return texto
    t = re.sub(r"PLAXIS ?/ ?Slide|Slide ?/ ?PLAXIS|PLAXIS ou (o )?Slide|PLAXIS e (o )?Slide|Slide e (o )?PLAXIS|"
               r"Slide ou (o )?PLAXIS", "GEO5", texto)
    t = re.sub(r"\s*\(([^()]*" + PROG + r"[^()]*)\)", _troca, t)
    vistos, saida = set(), []
    for parte in re.split(r"(\s*\([^()]*\))", t):        # o mesmo nome do GEO5 de novo (ou contido no anterior): sai
        p = parte.strip()
        if p.startswith("("):
            if any(v.startswith(p[1:-1]) for v in vistos):
                continue
            vistos.add(p[1:-1])
        saida.append(parte)
    t = "".join(saida)
    frases = re.split(r"(?<=[.;])\s+", t)
    return " ".join(f for f in frases if not re.search(PROG, f)).strip()
