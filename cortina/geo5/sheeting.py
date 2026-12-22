"""GEO5 Sheeting Check (verificação de cortina pelo método da viga sobre apoio elástico, com etapas construtivas):
gera o arquivo GEO5 XML de uma alternativa do app e lê o relatório em texto que o GEO5 exporta.

O modelo parte de modelos/sheeting_check_brasil.xml, exportado do próprio GEO5 2024 com o conjunto de configurações
"Brasil" (nº 32: concreto NBR 6118-2014, aço CA-50). Tudo o que muda por projeto é escrito aqui, com o valor do app:

* solos: γ, γsat, c, φ, ν de cada camada; ângulo de atrito estrutura-solo δ = 0 (o app usa Rankine, parede lisa);
* Modulus Kh ("input by distribution"): o kh de cada camada calculado pelo app (Schmitt), atrás e na frente;
* Geometry: "RC rectangular wall" com o mesmo EI por metro da cortina do app (espessura equivalente
  t = (12·EI/E)^(1/3), E = Ecs do concreto do app);
* etapas: as mesmas do PLAXIS (escava até z + escavar_abaixo, instala e protende a linha, ...; a última até H);
* tirantes: posição, ângulo, trecho livre, bulbo, espaçamento, protensão e a rigidez EA do app (o GEO5 pede E e
  diâmetro: E = 210 GPa e o diâmetro que dá a mesma área EA/E).
"""
from __future__ import annotations

import copy
import math
import re
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

MODELO = Path(__file__).resolve().parent / "modelos" / "sheeting_check_brasil.xml"

# GUIDs de valores de listas do GEO5 (lidos de arquivos exportados pelo próprio GEO5 2024)
SOLO_COESIVO = "{375322F4-635C-4314-AC86-C9DCA79BCA06}"
SOLO_NAO_COESIVO = "{84BCBB38-8265-46BA-BC75-F152554A0131}"
RECALQUE_EOED = "{CC5AB7A5-DDAE-4431-8A62-A67879398EBC}"   # Settlement analysis: input Eoed
TERRENO_GERAL = "{07E95362-BB34-467D-B050-547494860EB4}"   # Terrain1D_Type terrain_general (SheetingCheck_5.dll)
AGUA_NENHUMA = "{A3F291EC-3AAA-405B-83AF-47C27E8A7EE9}"
AGUA_ATRAS_E_FRENTE = "{F1A31325-F3B6-4E9F-8FCA-94EBA41F6482}"
E_ACO_TIRANTE = 210000.0     # MPa (aço do tirante; a área é ajustada para dar o EA do app)

P = {"nome": "{33027492-63DC-4DF8-B6F6-32E8684791DF}", "gamma": "{A50F5DE8-A901-4678-85BB-65CAEC97423A}",
     "phi": "{78DEC8FD-F834-49DD-9691-6E142E273EBC}", "c": "{43BE2714-22C7-41CE-BA21-41F8BCD5915E}",
     "delta": "{25723172-C57E-476F-9954-BCA9955F58A4}", "tipo": "{84DC9D28-B755-43BC-A165-362E8299E705}",
     "nu": "{809AD64F-A0F3-4E71-AC98-7C4D33CE606A}", "gamma_sat": "{06F4DC89-878F-4044-BED5-0587E7881493}",
     "recalque": "{E02BC29B-02A9-4435-A76F-FEC32416B9E1}", "Eoed": "{9EFDD245-438C-4E78-9F2C-096096EE0B68}"}


def num(v, unidade=None, casas=2):
    s = f"{v:.{casas}f}".replace(".", ",")
    return f"{s}[{unidade}]" if unidade else s


def numE(v, unidade):
    return f"{v:.3E}".replace(".", ",") + f"[{unidade}]"


def guid():
    return "{" + str(uuid.uuid4()).upper() + "}"


def _val(e, tag, valor):
    x = e.find(tag)
    if x is None:
        raise KeyError(f"{e.tag}/{tag} não existe no modelo do GEO5")
    x.set("Value", valor)


def _terreno(p, H):
    """Terreno atrás da cortina, do topo (0, 0) até depois da sobrecarga (None se horizontal)."""
    from .. import terreno as TER
    if TER.tipo_de(p) == TER.HORIZONTAL:
        return None
    return [(0.0, 0.0)] + TER.perfil(p, 0.0, max(p["q_x2"], 6.0 * H))


def caso_geo5(p, item, der):
    """Dados do modelo, só com valores do app (sem nada fixo)."""
    alt, r = item["alt"], item["manual"]
    H, D = r["H"], r["D"]
    tir = []
    for li in r["linhas"]:
        EA = li.get("EA", li["n_cord"] * der["EA_cordoalha"])
        tir.append({"nome": li["nome"], "z": li["z"], "alfa": alt["alfa"], "L_livre": li["L_livre"],
                    "L_bulbo": li["L_bulbo"], "s": alt["s"], "EA": EA, "protensao": li["protensao"], "T_manual": li["T"],
                    "T_adm_aco": li["T_adm_aco"], "T_adm_bulbo": li["T_adm_bulbo"]})
    etapas = []
    for li in r["linhas"]:
        etapas.append({"z": round(min(li["z"] + p["escavar_abaixo"], H), 2), "tirantes": [li["nome"]]})
    etapas.append({"z": H, "tirantes": []})
    unidas = []
    for e in etapas:
        if unidas and abs(unidas[-1]["z"] - e["z"]) < 0.05:
            unidas[-1]["tirantes"] += e["tirantes"]
        else:
            unidas.append(e)
    cams, z = [], 0.0
    for i, cm in enumerate(p["camadas"]):
        cams.append({"nome": cm["nome"], "z": z, "esp": cm["espessura"], "gamma": cm["gamma"],
                     "gamma_sat": cm["gamma_sat"], "c": cm["c"], "phi": cm["phi"], "nu": cm["nu"],
                     "kh": der["camadas"][i]["kh"], "Eoed": der["camadas"][i]["Eoed"]})
        z += cm["espessura"]
    E = der["Ecs"]                                   # MPa
    t = (12.0 * der["EI_parede"] / (E * 1000.0)) ** (1.0 / 3.0)
    return {"H": H, "L": H + D, "D": D, "tirantes": tir, "etapas": unidas, "camadas": cams,
            "parede": {"E": E, "G": E / (2 * (1 + 0.2)), "t": t, "EI": der["EI_parede"]},
            "zw": p["zw"], "q": p["q"], "q_x1": p["q_x1"], "q_x2": p["q_x2"],
            "terreno": _terreno(p, H),
            "estaca": {"D": p["D_estaca"], "s": p["s_estaca"], "V": der["V_estaca"]},
            "viga_coroamento": bool(alt.get("viga_topo")) and bool(der.get("k_viga"))}


def gerar_xml(caso, destino):
    arv = ET.parse(MODELO)
    raiz = arv.getroot()
    # ---------- solos
    solos = raiz.find("Soils")
    molde = solos.find("Soil")
    solos.clear()
    solos.set("Comment", f"Count: {len(caso['camadas'])}")
    ids = []
    for c in caso["camadas"]:
        s = copy.deepcopy(molde)
        s.set("GUID", guid())
        ids.append(s.get("GUID"))
        pr = {x.get("GUID"): x for x in s.find("Params")}
        pr[P["nome"]].set("String", c["nome"])
        pr[P["gamma"]].set("Float", numE(c["gamma"], "Force_kN/Length_m^3"))
        pr[P["gamma_sat"]].set("Float", numE(c["gamma_sat"], "Force_kN/Length_m^3"))
        pr[P["phi"]].set("Float", numE(c["phi"], "Angle_deg"))
        pr[P["c"]].set("Float", numE(c["c"], "Stress_kPa"))
        pr[P["delta"]].set("Float", numE(0.0, "Angle_deg"))
        pr[P["nu"]].set("Float", numE(c["nu"], "Dimensionless"))
        # não coesivo: K0 = 1 − sen φ (Jaky), o mesmo do app
        pr[P["tipo"]].set("Enum", SOLO_NAO_COESIVO)
        pr[P["tipo"]].set("EnumComment", "cohesionless")
        # a configuração Brasil pede o módulo oedométrico de cada solo (o do app: Eoed da camada)
        prs = s.find("Params")
        i_tipo = list(prs).index(pr[P["tipo"]])
        for k, (chave, atrib) in enumerate(((P["recalque"], {"Comment": "Settlement analysis", "Enum": RECALQUE_EOED,
                                                              "EnumComment": "input E\\_oed\\-"}),
                                            (P["Eoed"], {"Comment": "Oedometric modulus",
                                                         "Float": numE(c["Eoed"] / 1000.0, "Stress_MPa")}))):
            if chave not in pr:
                prs.insert(i_tipo + 1 + k, ET.Element("Param", {"GUID": chave, **atrib}))
        solos.append(s)
    # ---------- Kh: o kh de cada camada, constante na camada (profundidade a partir do topo da cortina)
    kh = raiz.find("SheetingCheckModulusKh")
    pts = []
    for i, c in enumerate(caso["camadas"]):
        z0 = c["z"] + (0.01 if i else 0.0)
        z1 = c["z"] + c["esp"] if i < len(caso["camadas"]) - 1 else max(c["z"] + c["esp"], caso["L"])
        pts += [(z0, c["kh"] / 1000.0), (z1, c["kh"] / 1000.0)]
    for lado in ("SheetingCheckModulusKhInfront", "SheetingCheckModulusKhBehind"):
        e = kh.find(lado)
        e.find("Count").set("Value", str(len(pts)))
        lst = e.find("Points")
        modelo_pt = copy.deepcopy(lst[0])
        lst.clear()
        for x, k in pts:
            q = copy.deepcopy(modelo_pt)
            q.set("X", num(x, "Length_m"))
            q.set("Z", num(k, "Force_MN/Length_m^3"))
            lst.append(q)
    # ---------- parede
    g = raiz.find("SheetingCheckGeometrySections/SheetingCheckGeometrySection")
    pa, L = caso["parede"], caso["L"]
    nome = f"RC rectangular wall h = {num(pa['t'])} m"
    _val(g, "Comment", "Name: " + nome)
    _val(g, "Name", nome)
    _val(g, "SheetingCheckGeometry_LengthSection", num(L, "Length_m"))
    _val(g, "SheetingCheckGeometry_WallThick", num(pa["t"], "Length_m", 3))
    _val(g, "SheetingCheckGeometry_E", num(pa["E"], "Stress_MPa"))
    _val(g, "SheetingCheckGeometry_G", num(pa["G"], "Stress_MPa"))
    for tag, x, zz in (("Pt_LD", -pa["t"], L), ("Pt_LH", -pa["t"], 0.0), ("Pt_PD", 0.0, L), ("Pt_PH", 0.0, 0.0)):
        e = g.find("SheetingCheckGeometry_" + tag)
        e.set("X", num(x, "Length_m", 3))
        e.set("Z", num(zz, "Length_m"))
    # ---------- etapas
    stages = raiz.find("Stages")
    molde_et = stages.find("Stage")
    molde_anc = copy.deepcopy(molde_et.find("Anchors1D")[0])
    stages.clear()
    tir = {t["nome"]: dict(t, guid=guid()) for t in caso["tirantes"]}
    ativos, lista = [], []
    for e in caso["etapas"]:
        lista.append((e["z"], list(ativos), f"escavação até {num(e['z'])} m"))
        if e["tirantes"]:
            ativos += e["tirantes"]
            lista.append((e["z"], list(ativos), "instala e protende " + ", ".join(e["tirantes"])))
    stages.set("Comment", f"Count: {len(lista)}")
    for k, (zexc, nomes, desc) in enumerate(lista, 1):
        st = copy.deepcopy(molde_et)
        st.set("Comment", f"No. {k}")
        st.set("GUID", guid())
        # sobrecarga
        sc = st.find("Surcharges1D")
        s1 = sc.find("Surcharge1D")
        if caso["q"] > 0:
            sc.set("Comment", f"Stage: {k}, Count: 1")
            s1.set("GUID", guid())
            _val(s1, "Name", "q")
            _val(s1, "Surcharge_Value_q1", num(caso["q"], "Force_kN/Length_m^2"))
        else:
            sc.remove(s1)
            sc.set("Comment", f"Stage: {k}, Count: 0")
        # tirantes
        an = st.find("Anchors1D")
        for x in list(an):
            an.remove(x)
        for i, nm in enumerate(nomes, 1):
            an.append(_tirante(molde_anc, tir[nm], i))
        an.set("Comment", f"Stage: {k}, Count: {len(nomes)}")
        # perfil
        pf = st.find("Profile1D")
        mi = copy.deepcopy(pf[0])
        pf.clear()
        for c, gid in zip(caso["camadas"], ids):
            q = copy.deepcopy(mi)
            q.set("Z", num(c["z"]))
            q.set("Soil", gid)
            pf.append(q)
        # água
        w = st.find("Water1D")
        if caso["zw"] >= L:
            w.find("Water1D_Type").set("InputType", AGUA_NENHUMA)
            w.find("Water1D_Type").set("Comment", "water_none")
        else:   # atrás no NA; na frente rebaixado até o fundo da escavação da etapa (como no PLAXIS)
            w.find("Water1D_Type").set("InputType", AGUA_ATRAS_E_FRENTE)
            w.find("Water1D_Type").set("Comment", "water_impermeable2")
            _val(w, "Water1D_DepthBehind", num(caso["zw"], "Length_m"))
            _val(w, "Water1D_DepthFront", num(max(caso["zw"], zexc), "Length_m"))
        _val(st.find("FrontFace1D"), "FrontFace1D_DepthTerrain", num(zexc, "Length_m"))
        # terreno atrás da cortina: forma geral (Terrain1D_InputShape) com os pontos do tipo escolhido no app
        # [não testado no GEO5 real: GUID do tipo 'terrain_general' lido do SheetingCheck_5.dll, convenção z para
        # baixo; o mesmo da cortina em balanço]
        if caso.get("terreno"):
            tr = st.find("Terrain1D")
            tr.find("Terrain1D_Type").set("InputType", TERRENO_GERAL)
            tr.find("Terrain1D_Type").set("Comment", "terrain_general")
            shp = tr.find("Terrain1D_InputShape")
            pts = shp.find("Points")
            molde_pt = copy.deepcopy(pts[0])
            for x in list(pts):
                pts.remove(x)
            for x, y in caso["terreno"]:
                q = copy.deepcopy(molde_pt)
                q.set("X", num(x, "Length_m"))
                q.set("Z", num(0.0 - y, "Length_m"))   # 0.0 - y: evita "-0,00" no topo
                pts.append(q)
            _val(shp, "Count", str(len(caso["terreno"])))
        for tag in ("Earthquake1D", "CalculationParamsPhase", "Terrain1D", "Water1D", "FrontFace1D", "PressureDetermPhase"):
            x = st.find(tag)
            if x is not None:
                x.set("Comment", f"Stage: {k}")
        for tag in ("AppliedForcesSheeting1D", "Supports1D", "Props1D"):
            x = st.find(tag)
            if x is not None:
                x.set("Comment", f"Stage: {k}, Count: {len(x)}")
        st.set("Name", desc)
        stages.append(st)
    for st in stages:
        st.attrib.pop("Name", None)
    destino = Path(destino)
    arv.write(destino, encoding="utf-8", xml_declaration=True)
    return [d for _, _, d in lista]


def _tirante(molde, t, i):
    a = copy.deepcopy(molde)
    a.set("Comment", f"No. {i}")
    a.set("GUID", t["guid"])
    for n in a.findall("Name"):
        n.set("Value", t["nome"])
    al = math.radians(t["alfa"])
    a.find("OriginPt").set("Z", num(t["z"], "Length_m"))
    a.find("OriginPt").set("X", num(0.0, "Length_m"))
    Lf = t["L_livre"]
    a.find("EndPt1D").set("X", num(Lf * math.cos(al), "Length_m"))
    a.find("EndPt1D").set("Z", num(t["z"] + Lf * math.sin(al), "Length_m"))
    a.find("EndPt2D").set("X", num(Lf * math.cos(al), "Length_m"))
    a.find("EndPt2D").set("Z", num(t["z"] - Lf * math.sin(al), "Length_m"))
    A = t["EA"] / (E_ACO_TIRANTE * 1000.0)               # m²
    d = math.sqrt(4 * A / math.pi) * 1000.0               # mm
    for tag, v in (("AnchorInput_Force", num(t["protensao"], "Force_kN")), ("AnchorInput_Angle", num(t["alfa"], "Angle_deg")),
                   ("AnchorInput_LengthRoot", num(t["L_bulbo"], "Length_m")),
                   ("AnchorInput_LengthFree", num(Lf, "Length_m")), ("Length", num(Lf, "Length_m")),
                   ("Angle", num(t["alfa"], "Angle_deg")), ("Spacing", num(t["s"], "Length_m")),
                   ("Force", num(t["protensao"], "Force_kN")), ("E", num(E_ACO_TIRANTE, "Stress_MPa")),
                   ("Dintern", num(d, "Length_mm", 2)), ("AnchorLengthRoot", num(t["L_bulbo"], "Length_m"))):
        _val(a, tag, v)
    return a


# ------------------------------------------------------------------ leitura do relatório em texto
def _f(s):
    return float(s.strip().replace(",", "."))


def ler_relatorio(texto):
    """Por etapa: momento, cortante e deslocamento máximos, forças nos tirantes e a estabilidade interna (Kranz)."""
    partes = re.split(r"Analysis results \(Stage of construction (\d+)\)", texto)
    etapas = {}
    for k in range(1, len(partes) - 1, 2):
        n, bloco = int(partes[k]), partes[k + 1].split("Input data (Stage of construction")[0]
        e = {"completa": "not completed" not in bloco}
        m = re.search(r"Maximum values of internal forces acting on the structure\s*"
                      r"Maximum shear force\s*=\s*([\d,.\-]+).*?Maximum moment\s*=\s*([\d,.\-]+).*?"
                      r"Maximum displacement\s*=\s*([\d,.\-]+)", bloco, re.S)
        if m:
            e["V_max"], e["M_max"], e["u_max_mm"] = _f(m.group(1)), _f(m.group(2)), _f(m.group(3))
        pr = re.search(r"Distribution of pressures acting on the structure \(in front and behind the wall\)\s*"
                       r"Depth[^\n]*\n[^\n]*\n(.*?)\nDistributions of the modulus", bloco, re.S)
        if pr:   # profundidade, Ta,p, Tk,p, Tp,p, Ta,z (ativo atrás), Tk,z, Tp,z [kPa]
            e["pressoes"] = [[_f(x) for x in ln.split()] for ln in pr.group(1).strip().splitlines() if ln.strip()]
        tab = re.search(r"Distributions of the modulus of subsoil reaction and internal forces on the structure\s*"
                        r".*?\[m\][^\n]*\n(.*?)\nMaximum values", bloco, re.S)
        if tab:
            e["perfil"] = [[_f(x) for x in ln.split()] for ln in tab.group(1).strip().splitlines() if ln.strip()]
        af = re.search(r"Anchors forces\s*No\.[^\n]*\n[^\n]*\n(.*?)\n(?:Internal stability|$)", bloco, re.S)
        if af:
            e["tirantes"] = []
            for ln in af.group(1).strip().splitlines():
                c = ln.split("\t")
                if len(c) >= 4 and c[0].strip().isdigit():
                    e["tirantes"].append({"n": int(c[0]), "z": _f(c[1]), "u_mm": _f(c[2]), "F": _f(c[3])})
        kr = re.search(r"Verification of internal stability of anchors\s*No\.[^\n]*\n[^\n]*\n(.*?)\n(?:Decisive|Required|Overall)",
                       bloco, re.S)
        fs_req = re.search(r"Required safety fact\. FS=\s*([\d,.]+)", bloco)
        e["kranz_FS_req"] = _f(fs_req.group(1)) if fs_req else None
        if kr:
            e["kranz"] = []
            for ln in kr.group(1).strip().splitlines():
                c = [x.strip() for x in ln.split("\t")]
                if len(c) >= 3 and c[0].isdigit():
                    d = {"n": int(c[0]), "F": _f(c[1]), "F_max": _f(c[2])}
                    if len(c) >= 4 and re.fullmatch(r"[\d,.]+", c[3]):      # configuração Brasil: fator de segurança
                        d["FS"] = _f(c[3])
                        d["ok"] = e["kranz_FS_req"] is None or d["FS"] >= e["kranz_FS_req"] - 1e-9
                    else:
                        d["ok"] = "is satisfactory" in ln.lower()
                    e["kranz"].append(d)
        if "Overall verification of internal stability" in bloco:
            e["kranz_ok"] = "internal stability is SATISFACTORY" in bloco
        elif e.get("kranz"):
            e["kranz_ok"] = all(d["ok"] for d in e["kranz"])
        else:
            e["kranz_ok"] = None
        etapas[n] = e
    return etapas
