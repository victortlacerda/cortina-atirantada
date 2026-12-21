"""GEO5 Slope Stability (estabilidade global por equilíbrio limite): gera o GEO5 XML de um modelo 2D e lê o FS do
relatório em texto. Genérico (serve à cortina, ao talude e ao solo grampeado): quem chama monta o dicionário
`modelo` com coordenadas X para a direita e Z para cima (m):

    solos:        [{nome, gamma, gamma_sat, c, phi}]
    interfaces:   [[(x, z), ...], ...]          a primeira é o terreno; as outras, contatos entre camadas
    atribuicoes:  [(x, z, indice_do_solo)]      um ponto dentro de cada região
    agua:         [(x, z), ...] ou None         linha freática (GWT)
    sobrecargas:  [{x0, comprimento, q}]        faixa sobre o terreno, permanente
    tirantes:     [{x, z, L_livre, L_bulbo, alfa, s, F}]
    estacas:      [{x, z_topo, L, s, D, Vu}]    "antislide pile": resistência ao cisalhamento por estaca
    grampos:      [{x, z, L, alfa, s, Rt, Tp, Rf}]  "nails": cabeça (x, z), α para baixo, Rt e Rf em kN, Tp em kN/m
    analises:     [{superficie: circular | poligonal, metodo, circulo: (xc, zc, r) ou pontos}]

A configuração de cálculo é o conjunto "Brasil" do GEO5 (o mesmo bloco CalculationParameters do Sheeting Check).
"""
from __future__ import annotations

import re
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

from .sheeting import MODELO as MODELO_SC, num, numE

T = {"circular": "{C4BEC951-B37F-4157-8E73-6900A42D417F}", "poligonal": "{EBBA5774-369B-4BFA-B07C-5B7F1BD35371}",
     "Bishop": "{00535E85-8315-4DE4-8D03-37C68AE0E79F}", "Fellenius / Petterson": "{71D3BAA9-E046-401B-B64C-20257F5B15D1}",
     "Spencer circular": "{157A7B86-4A77-409F-8EF2-6718853A8391}", "Spencer": "{BD2F2764-DE86-4BEE-ADAE-839CB813E73D}",
     "Otimização": "{4198C67A-0427-4DCF-A11D-A8CE99CD89DA}", "Padrão": "{82EA9033-8B05-47FA-80B7-C334F73D9E25}",
     "GWT": "{033E4FCA-3140-443B-ADD2-0F4DDD09F5AD}", "sem água": "{5B52DC08-C2BD-4DDD-A545-9EFF126CA900}",
     "faixa": "{1B2B29A3-B224-4C8C-83F8-2110E582AA5C}", "no terreno": "{CCBB035F-8952-4D72-BA2C-43EC89F95A0E}",
     "permanente": "{1665094A-0ECE-47A1-9144-187F43C7EA3A}", "parede": "{77321DCE-B273-4DC9-B614-ABC31672F449}",
     "circular_secao": "{EDAFA00D-45B0-4116-9AD2-5109A3167211}", "constante": "{28BA256E-C792-4951-AE29-2BD7D9ECB739}",
     "perpendicular": "{3459955A-6901-40C9-B39B-6D5CFA38E799}",
     "grampo_Rt": "{6631B6A3-6D4E-45BD-9650-02C50677E46F}", "grampo_Tp": "{4C2D2FF3-902B-45E3-9FE4-D250FC5B6071}",
     "grampo_Rf": "{89DBBE18-57EC-44EE-BDF5-35AAE3B523D9}", "situacao_permanente": "{27A9ECAE-EF4D-4291-996E-04974E36A6C6}"}
NOMES_METODO = {"Spencer": ("Spencer", "Spencer"), "Bishop": ("Bishop", "Bishop")}


def _g():
    return "{" + str(uuid.uuid4()).upper() + "}"


def _sub(pai, tag, **at):
    e = ET.SubElement(pai, tag)
    for k, v in at.items():
        e.set(k, v)
    return e


def _pt(v):
    return f"{v:.2f}".replace(".", ",")


def gerar_xml(modelo, destino):
    sc = ET.parse(MODELO_SC).getroot()
    raiz = ET.Element("Geo5")
    raiz.append(sc.find("ProjectData"))
    raiz.append(sc.find("CalculationParameters"))          # configuração "Brasil"
    solos = _sub(raiz, "Soils")
    ids = []
    for s in modelo["solos"]:
        e = _sub(solos, "Soil", GUID=_g())
        ids.append(e.get("GUID"))
        pr = _sub(e, "Params")
        for gid, com, at in (
                ("{33027492-63DC-4DF8-B6F6-32E8684791DF}", "Name", {"String": s["nome"]}),
                ("{A50F5DE8-A901-4678-85BB-65CAEC97423A}", "Unit weight", {"Float": numE(s["gamma"], "Force_kN/Length_m^3")}),
                ("{65CFB646-4ACA-4478-9079-16C62D80BA77}", "Stress-state",
                 {"Enum": "{0150E96F-9FBE-4A79-9469-F693407858B5}", "EnumComment": "effective"}),
                ("{58881A7D-CEF1-4940-8D71-23F6239C880F}", "Shear strength",
                 {"Enum": "{AF9E3246-3A40-4E30-BD4B-6C0425902E8A}", "EnumComment": "Mohr-Coulomb"}),
                ("{78DEC8FD-F834-49DD-9691-6E142E273EBC}", "Angle of internal friction", {"Float": numE(s["phi"], "Angle_deg")}),
                ("{43BE2714-22C7-41CE-BA21-41F8BCD5915E}", "Cohesion of soil", {"Float": numE(s["c"], "Stress_kPa")}),
                ("{FCAA274C-9663-4712-AC65-6A7DFBAEDB82}", "Calc. mode of uplift",
                 {"Enum": "{ECE6A155-33E8-4B78-B96A-61F49C48EAD3}", "EnumComment": "standard"}),
                ("{06F4DC89-878F-4044-BED5-0587E7881493}", "Saturated unit weight",
                 {"Float": numE(s["gamma_sat"], "Force_kN/Length_m^3")}),
                ("{D2B4CFB2-D274-45C2-B6C3-141109FD95E6}", "Soil foliation",
                 {"Enum": "{F77428FF-A504-443D-83FE-BD893E8EE276}", "EnumComment": "not considered"})):
            _sub(pr, "Param", GUID=gid, Comment=com, **at)
        pa = _sub(e, "Pattern")
        _sub(pa, "Hatch", Value="GEO_SILT")
        _sub(pa, "Color", Value="$00808080")
        _sub(pa, "Background", Value="clDefault")
        _sub(pa, "Saturation", Value="50")
    st = _sub(raiz, "Stage")
    todos = [p for itf in modelo["interfaces"] for p in itf]
    xmin, xmax = min(p[0] for p in todos), max(p[0] for p in todos)
    zmin = min(p[1] for p in todos)
    itfs = _sub(st, "Interfaces", Unit="m", MinX=_pt(xmin), MaxX=_pt(xmax), Depth=_pt(zmin - modelo.get("z_fundo", 0.0)))
    for itf in modelo["interfaces"]:
        e = _sub(itfs, "Interface")
        for x, z in itf:
            _sub(e, "Point", X=_pt(x), Z=_pt(z))
    at = _sub(st, "Assignments")
    for x, z, k in modelo["atribuicoes"]:
        _sub(at, "Assignment", X=num(x, "Length_m"), Z=num(z, "Length_m"), Soil=ids[k])
    if modelo.get("tirantes"):
        an = _sub(st, "Anchors")
        for t in modelo["tirantes"]:
            a = _sub(an, "Anchor", GUID=_g())
            _sub(a, "Location", X=num(t["x"], "Length_m"), Z=num(t["z"], "Length_m"), FreeLength=num(t["L_livre"], "Length_m"),
                 RootLength=num(t["L_bulbo"], "Length_m"), Slope=num(t["alfa"], "Angle_deg"), Spacing=num(t["s"], "Length_m"))
            _sub(a, "Force", Value=num(t["F"], "Force_kN"))
    if modelo.get("estacas"):
        ap = _sub(st, "AntislidePiles")
        for e in modelo["estacas"]:
            a = _sub(ap, "AntislidePile", GUID=_g())
            _sub(a, "Location", X=num(e["x"], "Length_m"), Z=num(e["z_topo"], "Length_m"), Length=num(e["L"], "Length_m"))
            _sub(a, "Geometry", Type=T["parede"], Comment="standard wall", Spacing=num(e["s"], "Length_m"))
            _sub(a, "CrossSection", Type=T["circular_secao"], Comment="circular", Diameter=num(e["D"], "Length_m"))
            pr = _sub(a, "Parameters")
            _sub(pr, "Distribution", InputType=T["constante"], Comment="constant", Vu=num(e["Vu"], "Force_kN"))
            _sub(pr, "PassiveForceDirection", Type=T["perpendicular"], Comment="perpendicular to pile")
    if modelo.get("grampos"):                    # Nails: Rt (aço), Tp (arrancamento por metro), Rf (cabeça), todos "input"
        ng = _sub(st, "Nails")
        for t in modelo["grampos"]:
            a = _sub(ng, "Nail", GUID=_g())
            _sub(a, "Location", X=num(t["x"], "Length_m"), Z=num(t["z"], "Length_m"), Length=num(t["L"], "Length_m"),
                 Slope=num(t["alfa"], "Angle_deg"), Spacing=num(t["s"], "Length_m"))
            _sub(a, "TensionStrength", InputType=T["grampo_Rt"], Comment="input", Rt=num(t["Rt"], "Force_kN"))
            _sub(a, "PullOutResistance", InputType=T["grampo_Tp"], Comment="input", Tp=num(t["Tp"], "Force_kN/Length_m"))
            _sub(a, "HeadStrength", InputType=T["grampo_Rf"], Comment="input", Rf=num(t["Rf"], "Force_kN"))
    sb = _sub(st, "Surcharges")
    for q in modelo.get("sobrecargas") or []:
        s = _sub(sb, "Surcharge", GUID=_g())
        _sub(s, "Name", Value=f"q = {num(q['q'])} kPa")
        pr = _sub(s, "Properties", Type=T["faixa"], Comment="strip", Origin=num(q["x0"], "Length_m"),
                  Length=num(q["comprimento"], "Length_m"), Slope=num(0.0, "Angle_deg"))
        _sub(pr, "Location", Type=T["no terreno"], Comment="on terrain")
        _sub(pr, "ActionType", Type=T["permanente"], Comment="permanent")
        _sub(s, "Magnitude", Value=num(q["q"], "Force_kN/Length_m^2"))
    if modelo.get("agua"):
        w = _sub(st, "Water", Type=T["GWT"], Comment="GWT")
        g = _sub(w, "GWT", Unit="m")
        for x, z in modelo["agua"]:
            _sub(g, "Point", X=_pt(x), Z=_pt(z))
    else:
        _sub(st, "Water", Type=T["sem água"], Comment="No water")
    _sub(st, "SettingsData", DesignSituation=T["situacao_permanente"], Comment="permanent")
    an = _sub(st, "Analyses")
    for a in modelo["analises"]:
        e = _sub(an, "Analysis")
        circ = a["superficie"] == "circular"
        _sub(e, "SlipSurfaceType", Type=T["circular" if circ else "poligonal"], Comment="circular" if circ else "polygonal")
        _sub(e, "AnchorsAsInfinite", Value="false")
        if a["metodo"] == "Spencer":
            _sub(e, "Method", Type=T["Spencer circular" if circ else "Spencer"], Comment="Spencer")
        else:
            _sub(e, "Method", Type=T[a["metodo"]], Comment=a["metodo"])
        _sub(e, "AnalysisType", Type=T["Otimização"], Comment="Optimization")
        if circ:
            xc, zc, r = a["circulo"]
            _sub(e, "SlipSurface", CenterX=num(xc, "Length_m"), CenterZ=num(zc, "Length_m"), Radius=num(r, "Length_m"))
        else:
            ss = _sub(e, "SlipSurface", Unit="m")
            for x, z in a["pontos"]:
                _sub(ss, "Point", X=_pt(x), Z=_pt(z))
    ET.indent(raiz)
    ET.ElementTree(raiz).write(Path(destino), encoding="utf-8", xml_declaration=True)
    return destino


def ler_relatorio(texto):
    """Cada análise do relatório: tipo de superfície, método, FS, superfície final e forças na estaca."""
    out = []
    partes = re.split(r"\nAnalysis (\d+)\n", "\n" + texto)
    for k in range(1, len(partes) - 1, 2):
        b = partes[k + 1]
        a = {"n": int(partes[k]), "superficie": "circular" if b.lstrip().startswith("Circular") else "poligonal"}
        m = re.search(r"Slope stability verification \(([^)]*)\)\s*Factor of safety\s*=\s*([\d,]+)", b)
        if m:
            a["metodo"], a["FS"] = m.group(1), float(m.group(2).replace(",", "."))
        else:
            a["FS"] = None
        if a["superficie"] == "circular":
            c = re.search(r"Center :\s*x =\s*([\d,\-]+).*?z =\s*([\d,\-]+).*?R =\s*([\d,]+)", b, re.S)
            if c:
                a["circulo"] = tuple(float(v.replace(",", ".")) for v in c.groups())
        else:
            c = re.search(r"Coordinates of slip surface points \[m\][^\n]*\n[^\n]*\n(.*?)\n(?:The slip|Total)", b, re.S)
            if c:
                v = [float(x.replace(",", ".")) for x in c.group(1).split()]
                a["pontos"] = list(zip(v[0::2], v[1::2]))
        a["estaca_cortada"] = "do not intersect slip surface" not in b and "Horizontal active force" in b
        f = re.search(r"Depth of slip surface:\s*([\d,]+)", b)
        a["prof_corte_estaca"] = float(f.group(1).replace(",", ".")) if f else None
        out.append(a)
    return out
