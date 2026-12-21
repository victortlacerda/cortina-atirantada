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
    ("M da Plate", f"comparado ao momento da parede no {SC}"),
    ("Plate", f"Geometry no {SC}: parede de concreto com o mesmo EI por metro"),
    ("Node-to-node anchor", "Anchors no GEO5: free length e área do aço"),
    ("Embedded beam row", "Anchors no GEO5: root length"), ("Bond Length", "Anchors no GEO5: root length"),
    ("Grouted Tieback", "Anchors no GEO5"), ("Tensile Capacity", "Anchors no GEO5"),
    ("Skin resistance", f"Kranz no {SC}"), ("Bond Strength", "pull-out resistance no GEO5"),
    ("embedded beam", "Nails no GEO5"), ("Lspacing", "spacing no GEO5"), ("Out-of-Plane Spacing", "spacing no GEO5"),
    ("Mohr-Coulomb", "Mohr-Coulomb no GEO5"),
]
PROG = r"\b(?:PLAXIS|Slide|slide2[\w-]*)\b"

# frases que têm equivalente direto no GEO5 (antes da regra geral, que tira o resto)
FRASES = [
    (r"por busca no Slide", "por busca no GEO5"),
    (r"superfície no Slide", f"superfície no {SS}"),
    (r"com a sua força no PLAXIS", f"com a sua força no {SC}"),
    (r"só entra no PLAXIS, como Prestress force na fase de instalação",
     f"só entra no {SC}, como força de protensão do tirante (Anchors) na etapa de instalação"),
    (r"o cálculo manual e o Slide", "o cálculo manual e o GEO5"),
    (r"da triagem e do Slide", "da triagem e do GEO5"),
    (r",? método A do Slide,", ","),
    (r"o mesmo do Slide do app", "a regra do app"),
    (r"\s*\(a mesma do módulo slide2-automacao\)", ""),
    (r";\s*Rocscience, Soil Nail", ""),
]


def _troca(m):
    dentro = m.group(1)
    for termo, geo5 in MAPA:
        if termo in dentro:
            return f" ({geo5})" if geo5 else ""
    return ""


def traduzir(texto):
    if not texto:
        return texto
    t = texto
    for de, para in FRASES:
        t = re.sub(de, para, t)
    t = re.sub(r"PLAXIS ?/ ?Slide|Slide ?/ ?PLAXIS|PLAXIS ou (o )?Slide|PLAXIS e (o )?Slide|Slide e (o )?PLAXIS|"
               r"Slide ou (o )?PLAXIS", "GEO5", t)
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


def filtrar_documento(doc):
    """Cópia da memória (documento.Documento) com os textos traduzidos para o GEO5. Linha de tabela cujo rótulo
    some (item só do PLAXIS ou do Slide) sai; parágrafo ou item de lista vazio sai; referência ao PLAXIS ou ao
    Slide sai."""
    import copy
    novo = copy.copy(doc)
    tr = lambda x: traduzir(x) if isinstance(x, str) else x
    blocos = []
    for b in doc.blocos:
        k = b[0]
        if k == "h":
            blocos.append(("h", b[1], tr(b[2]) or b[2]))
        elif k == "p":
            t = tr(b[1])
            if t:
                blocos.append(("p", t))
        elif k == "lista":
            itens = [tr(i) for i in b[1]]
            itens = [i for i in itens if i]
            if itens:
                blocos.append(("lista", itens))
        elif k == "tab":
            linhas = []
            for l in b[2]:
                nl = [tr(c) for c in l]
                if l and str(l[0]).strip() and not str(nl[0]).strip():
                    continue
                linhas.append(nl)
            blocos.append(("tab", [tr(c) for c in b[1]], linhas, tr(b[3]), tr(b[4]), tr(b[5]) or b[5]))
        elif k == "img":
            blocos.append(("img", b[1], tr(b[2]), tr(b[3]) or None))
        else:
            blocos.append(b)
    novo.blocos = blocos
    novo.titulo, novo.subtitulo = tr(doc.titulo), tr(doc.subtitulo)
    novo.refs = [r for r in doc.refs if not re.search(r"PLAXIS|Slide|Rocscience|Bentley", r)]
    return novo
