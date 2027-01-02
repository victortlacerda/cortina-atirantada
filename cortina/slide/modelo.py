"""Monta o modelo do Slide 6.0 (.slim) da cortina a partir de um caso genérico (montar_caso).

Geometria, células, NA, cargas, métodos e busca: módulo 03 do slide2-automacao (planilha_para_slim.py, v0.4,
validado no Slide). Suportes (tirante injetado e micro-estaca), linha de foco e profundidade mínima: formato
mapeado com amostras salvas pelo próprio Slide 6.0 (docs/amostras_slide). Cálculo pelo aslidew.exe
(calcular_lote.py, módulo 04). Cada valor gravado é lido de volta e conferido (registro.py).
"""
from __future__ import annotations

import importlib.util
import math
import re
import sys
from pathlib import Path

from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize, unary_union

from .registro import ErroModelo, Registro

AQUI = Path(__file__).resolve().parent
BASE_SLIM = AQUI / "vazio.slim"


def _carregar(nome, arquivo):
    if nome in sys.modules:
        return sys.modules[nome]
    spec = importlib.util.spec_from_file_location(nome, AQUI / arquivo)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nome] = mod
    spec.loader.exec_module(mod)
    return mod


P = _carregar("s2_planilha", "planilha_para_slim.py")
C = _carregar("s2_lote", "calcular_lote.py")

TIPO_SUPORTE = {"grouted_tieback": 2, "micro_pile": 6}
FA = {"ativa": 0, "passiva": 1}
CORES = ["#BCDEBB", "#FFCE9D", "#C0C0C0", "#C6D9F1", "#F2DCDB", "#E4DFEC", "#DDD9C3", "#FDE9D9"]
METODOS = ["bishop", "janbu", "janbu_corrigido", "spencer", "gle", "fellenius", "corps1", "corps2", "lowe"]
METODOS_PEDIDOS = ["spencer", "gle/morgenstern-price", "bishop simplified", "janbu simplified", "janbu corrected"]
METODOS_RIGOROSOS = ["spencer", "gle/morgenstern-price"]
BUSCAS = {
    "circular": {"tipo": "circular", "metodo": "grid", "bloco": "grid search", "foco": True, "prof_min": False},
    "nao_circular": {"tipo": "nao_circular", "metodo": "path", "otimizar": True, "bloco": "path search"},
}
GRELHA = {"x": (-1.5, 1.0), "y": (0.0, 2.0), "n": (20, 20)}   # múltiplos de H a partir da face


# ---------------------------------------------------------------------- caso a partir do projeto
def pontos_tirante(t):
    a = math.radians(t["alfa"])
    x0, y0 = t["cabeca"]
    p1 = (x0 + t["L_livre"] * math.cos(a), y0 - t["L_livre"] * math.sin(a))
    L = t["L_livre"] + t["L_bulbo"]
    return (x0, y0), p1, (x0 + L * math.cos(a), y0 - L * math.sin(a))


def montar_caso(p, item, der, ident, pess=False):
    """pess=True: q_s pessimista (menor da lista) em cada tirante (cenário de robustez)."""
    alt, r = item["alt"], item["manual"]
    H, D = r["H"], r["D"]
    a = math.radians(alt["alfa"])
    Lh = max((li["L_livre"] + li["L_bulbo"]) * math.cos(a) for li in r["linhas"])
    if p["contorno_modo"] == "múltiplos de H":
        kl, kf = p["contorno_lateral_H"], p["contorno_fundo_H"]
        xmin, xmax, ymin = -round(kl * H, 1), round(Lh + kl * H, 1), -round(H + D + kf * H, 1)
    else:   # regra do app
        xmin, xmax = -round(max(2 * H, 15.0), 1), round(max(Lh + H, 3 * H, 30.0), 1)
        ymin = -round(H + D + max(H, 6.0), 1)
    cams, z = [], 0.0
    for i, cm in enumerate(p["camadas"]):
        cams.append({"chave": f"C{i + 1}", "nome": cm["nome"], "slot": i + 1, "y_topo": -z, "y_base": -(z + cm["espessura"]),
                     "c": cm["c"], "phi": cm["phi"], "gamma": cm["gamma"],
                     "gamma_sat": cm["gamma_sat"], "cor": CORES[i % len(CORES)]})
        z += cm["espessura"]
    cams = [c for c in cams if c["y_topo"] > ymin + 1e-6]
    cams[-1]["y_base"] = ymin
    zw = p["zw"]
    if zw >= H:
        na = [(xmin, -zw), (xmax, -zw)] if zw < -ymin - 0.5 else None
    else:
        na = [(xmin, -H), (0.0, -H), (0.0, -zw), (xmax, -zw)]    # transição vertical na face
    modelo = p["slide_estaca"]
    if modelo == "espelho":                    # projetos antigos
        modelo = "volume de concreto (c e φ)"
    volume = modelo.startswith("volume")
    larg = p["D_estaca"]
    tir = []
    por_material = p.get("slide_aderencia", "").startswith("por material")
    if por_material:
        from .. import entrada as E
        from .. import qs as QS
        from ..perfil import Perfil
        perf, atr = Perfil(p), E.parametros(p)["atrito"]
        metodos = list(p["v_qs"]) if pess else [alt["qs"]]
    for li in r["linhas"]:
        qs = li["qs_pess"] if pess else li["qs"]
        fs_b = 1.0 if p["slide_forca_tirante"] == "passiva" else p["FS_bulbo"]
        bs_mat = None
        if por_material:       # um valor de aderência por solo atravessado: π · D · q_s(solo) / FS_b
            trechos = [QS.qs_por_camada(m, perf, li["z"], alt["alfa"], li["L_livre"], li["L_bulbo"], atr) for m in metodos]
            bs_mat = {i + 1: round(math.pi * p["D_bulbo"] * min(t[i][0] for t in trechos if i in t) / fs_b, 3)
                      for i in trechos[0]}
        T_aco = li["T_adm_aco"]
        bs_adm = math.pi * p["D_bulbo"] * qs / p["FS_bulbo"]
        if p["slide_forca_tirante"] == "passiva":    # capacidades últimas (Method B)
            from ..entrada import FS_ACO_USO
            cap = T_aco * FS_ACO_USO.get(p.get("tirante_uso", "permanente"), 1.75)
            bs = math.pi * p["D_bulbo"] * qs
        else:                                         # capacidades admissíveis (Method A)
            cap, bs = T_aco, bs_adm
        tir.append({"nome": li["nome"], "cabeca": (0.0, -li["z"]), "alfa": alt["alfa"], "L_livre": li["L_livre"],
                    "L_bulbo": li["L_bulbo"], "s": alt["s"], "T_manual": li["T"], "T_adm_aco": T_aco,
                    "T_adm_bulbo": bs_adm * li["L_bulbo"], "qs": qs,
                    "slide": {"tipo": "grouted_tieback", "sp": alt["s"], "cap": round(cap, 2), "pc": round(cap, 2),
                              "bs": round(bs, 3), "bl": li["L_bulbo"], "fa": p["slide_forca_tirante"],
                              "bs_mat": bs_mat}})
    q = p["q"]
    sob = {"x1": max(p["q_x1"], 0.0), "x2": min(p["q_x2"], xmax), "q": q} if q > 0 and p["q_x1"] < xmax else None
    from .. import terreno as TER
    ter = [(xmin, -H), (0.0, -H), (0.0, 0.0)] + TER.perfil(p, 0.0, xmax)
    ytop = max(y for _, y in ter)
    yfoco = lambda x: _y_em(ter, x) - 0.5
    xf = max(1.5 * H, Lh * 0.8, 10.0)
    return {"id": ident, "descricao": item.get("descricao", ""), "H": H, "contorno": (xmin, ymin, xmax, ytop),
            "terreno": ter, "camadas": cams, "nivel_agua": na, "sobrecarga": sob, "tirantes": tir,
            "estaca": {"modelo": modelo, "topo": 0.0, "ponta": -(H + D), "x_eixo": p["D_estaca"] / 2, "largura": larg,
                       "V": der["V_estaca"], "sp": p["s_estaca"], "c_concreto": p["slide_concreto_c"],
                       "phi_concreto": p["slide_concreto_phi"], "gamma_concreto": p["gamma_concreto"]},
            "prof_min": p["slide_prof_min"],
            "grelha": (GRELHA if p["slide_grelha_modo"] == "regra do app" else
                       {"x": (p["slide_grelha_x1_H"], p["slide_grelha_x2_H"]),
                        "y": (p["slide_grelha_y1_H"], p["slide_grelha_y2_H"]),
                        "n": (p["slide_grelha_n"], p["slide_grelha_n"])}),
            "foco": {"p1": (1.5, yfoco(1.5)), "p2": (xf, yfoco(xf)), "tangente": False}}


def _y_em(ter, x):
    """Cota do terreno na abscissa x (interpolação linear na poligonal)."""
    for (x0, y0), (x1, y1) in zip(ter, ter[1:]):
        if x0 - 1e-9 <= x <= x1 + 1e-9 and x1 > x0:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ter[-1][1]


# ---------------------------------------------------------------------- geometria
def dominio(caso):
    xmin, ymin, xmax, ymax = caso["contorno"]
    ter = caso.get("terreno") or [(xmin, -caso["H"]), (0.0, -caso["H"]), (0.0, 0.0), (xmax, 0.0)]
    return Polygon(ter + [(xmax, ymin), (xmin, ymin)])


def regioes(caso):
    dom = dominio(caso)
    xmin, _, xmax, _ = caso["contorno"]
    linhas = [LineString(dom.exterior.coords)] + [LineString([(xmin, c["y_base"]), (xmax, c["y_base"])])
                                                  for c in caso["camadas"][:-1]]
    concreto = None
    est = caso["estaca"]
    if est["modelo"].startswith("volume"):
        concreto = box(0.0, est["ponta"], est["largura"], 0.0)
        linhas.append(LineString(concreto.exterior.coords))
    saida = []
    for pol in polygonize(unary_union(linhas)):
        if pol.area < 1e-9 or not dom.buffer(1e-7).contains(pol):
            continue
        pt = pol.representative_point()
        if concreto is not None and concreto.buffer(1e-7).contains(pol):
            mat = "CON"
        else:
            mat = next((c["chave"] for c in caso["camadas"] if pt.y > c["y_base"]), caso["camadas"][-1]["chave"])
        pts = [(round(x, 9), round(y, 9)) for x, y in pol.exterior.coords[:-1]]
        saida.append({"material": mat, "aneis": {0: pts}})
    area = sum(Polygon(r["aneis"][0]).area for r in saida)
    if abs(area - dom.area) > 1e-6 * dom.area:
        raise ErroModelo(f"as regiões não cobrem o domínio ({area:.4f} x {dom.area:.4f})")
    return saida


def _sat(sli, mats):
    """Saturated Unit Weight (peso abaixo do NA) em cada material: 'uwbwt: γsat' logo depois de 'uw:' (token lido pelo
    aslidew.exe do Slide 6.0; conferido nos apps solo-grampeado e estabilidade-taludes)."""
    def troca(m):
        mt = next((x for x in mats.values() if x["slot"] == int(m.group(1))), None)
        if not mt or mt.get("gamma_sat") is None:
            return m.group(0)
        linha = re.sub(r"\s*uwbwt: \S+", "", m.group(0))
        return linha.replace(f"uw: {P.fmt(mt['gamma'])}", f"uw: {P.fmt(mt['gamma'])} uwbwt: {P.fmt(mt['gamma_sat'])}", 1)
    return re.sub(r"(?m)^  soil(\d+) = type:.*$", troca, sli)


def materiais(caso):
    m = {c["chave"]: {"slot": c["slot"], "c": c["c"], "phi": c["phi"], "gamma": c["gamma"],
                      "gamma_sat": c["gamma_sat"], "cor": c["cor"],
                      "nome": c["nome"]} for c in caso["camadas"]}
    est = caso["estaca"]
    if est["modelo"].startswith("volume"):
        m["CON"] = {"slot": len(caso["camadas"]) + 1, "c": est["c_concreto"],
                    "phi": est["phi_concreto"], "gamma": est["gamma_concreto"], "cor": "#808080", "nome": "Concreto (estaca)",
                    "infinito": "infinite" in est["modelo"]}
    return m


def suportes(caso):
    lista = []
    for t in caso["tirantes"]:
        cab, _, fim = pontos_tirante(t)
        lista.append({"nome": t["nome"], "props": t["slide"], "p1": cab, "p2": fim})
    est = caso["estaca"]
    if est["modelo"] == "microestaca":
        x = est["x_eixo"]
        lista.append({"nome": "Estaca", "props": {"tipo": "micro_pile", "sp": est["sp"], "mpss": round(est["V"], 1),
                                                  "fa": "passiva", "direcao": 0},
                      "p1": (x, est["topo"]), "p2": (x, est["ponta"])})
    return lista


def linha_tipo(n, props):
    f = P.fmt
    if TIPO_SUPORTE[props["tipo"]] == 2:
        return (f"  anchor{n} = type: 2 fa: {FA[props['fa']]} sp: {f(props['sp'])} cap: {f(props['cap'])} pc: {f(props['pc'])} "
                f"bst: {1 if props.get('bs_mat') else 0} bs: {f(props['bs'])} bt: 0 bl: {f(props['bl'])} shear_cap_flag: 0 shear_cap: 0 "
                f"comp_cap_flag: 0 comp_cap: 0")
    return (f"  anchor{n} = type: 6 fa: {FA[props['fa']]} sp: {f(props['sp'])} mpss: {f(props['mpss'])} "
            f"mpforcedirection: {int(props['direcao'])}")


def linha_suporte(i, n, p1, p2):
    f = P.fmt
    return (f"  {i} x1: {f(p1[0])} y1: {f(p1[1])} x2: {f(p2[0])} y2: {f(p2[1])}  material: anchor{n} "
            f"group_id: -1 index_in_group: -1")


def ler_suportes(sli):
    tipos, sups = {}, []
    for ln in C._bloco(sli, "anchor types").splitlines():
        m = re.match(r"\s*anchor(\d+) = (.*)$", ln)
        if m:
            tipos[int(m.group(1))] = {k: float(v) for k, v in re.findall(r"(\w+): (\S+)", m.group(2))}
    for ln in C._bloco(sli, "anchors").splitlines():
        m = re.match(r"\s*(\d+) x1: (\S+) y1: (\S+) x2: (\S+) y2: (\S+)\s+material: anchor(\d+)", ln)
        if m:
            sups.append({"p1": (float(m.group(2)), float(m.group(3))), "p2": (float(m.group(4)), float(m.group(5))),
                         "tipo": int(m.group(6))})
    return tipos, sups


def _na_indices(geo, pontos, caso, reg):
    idx = []
    for p in pontos:
        k = P.chave(p)
        if k in geo["vertices"]:
            idx.append(geo["vertices"].index(k) + 1)
        else:
            geo["vertices"].append(k)
            idx.append(len(geo["vertices"]))
    xs = [geo["vertices"][i - 1][0] for i in (idx[0], idx[-1])]
    if abs(xs[0] - caso["contorno"][0]) > 1e-6 or abs(xs[1] - caso["contorno"][2]) > 1e-6:
        reg.erro("o NA não começa e termina nas bordas do modelo")
    return idx


def _cargas(geo, sob):
    if not sob:
        return [], []
    ter = sorted(geo["terreno_pts"])
    lado = [(0.0, 0.0)] + [(x, y) for x, y in ter if x > 1e-9]      # terreno atrás da cortina (x > 0)
    cortes = [sob["x1"]] + sorted({x for x, y in lado if sob["x1"] + 1e-9 < x < sob["x2"] - 1e-9})
    cortes.append(sob["x2"])
    y = lambda x: _y_em(lado, x)
    forcas = [{"tipo": 0, "x1": a, "y1": round(y(a), 6), "x2": b, "y2": round(y(b), 6),
               # Distributed Load vertical: ângulo 270° absoluto (conferido em 26/12/2026 no Slide real pelo muro de
               # gravidade contra um Bishop refeito à parte: 0,2 %; os 270° + β de 22/12 davam FS errado). A carga do
               # Slide é por metro do trecho e a sobrecarga q é por metro na horizontal: no trecho de inclinação β
               # vai q · cos β (mesma força total q · Δx; num degrau vertical, zero)
               "ang": 270.0, "q": round(sob["q"] * abs(math.cos(math.atan2(y(b) - y(a), b - a))), 6)}
              for a, b in zip(cortes, cortes[1:])]
    # um grupo por trecho: o grupo do Slide leva um só valor (params), e cada trecho tem o seu q · cos β
    return forcas, [{"ini": i, "fim": i, "q": f["q"]} for i, f in enumerate(forcas)]


def grelha_circular(caso):
    H = caso["H"]
    g = caso.get("grelha") or GRELHA
    dy = max(caso["contorno"][3], 0.0)         # terreno acima do topo da cortina: a grelha sobe junto
    return (g["x"][0] * H, g["y"][0] * H + dy, g["x"][1] * H, g["y"][1] * H + dy, g["n"][0], g["n"][1])


def gerar(caso, busca_nome, destino, reg: Registro | None = None):
    reg = reg or Registro(caso["id"])
    busca = BUSCAS[busca_nome]
    regs = regioes(caso)
    if caso["nivel_agua"]:
        for p in (caso["nivel_agua"][0], caso["nivel_agua"][-1]):
            P.inserir_ponto_nos_aneis(regs, p)
    mats = materiais(caso)
    sec = {"regioes": {k: r for k, r in enumerate(regs, 1)}, "na": [], "cargas": [], "cota_real": None}
    geo = reg.tentar("geometria (slide2-automacao montar_secao)",
                     lambda: P.montar_secao(sec, {k: dict(v) for k, v in mats.items()}, "right to left"))
    for a in geo["avisos"]:
        reg.aviso(a)
    geo["na"] = _na_indices(geo, caso["nivel_agua"], caso, reg) if caso["nivel_agua"] else []
    geo["forcas"], geo["grupos"] = _cargas(geo, caso["sobrecarga"])
    geo["grelha"] = grelha_circular(caso) if busca["metodo"] == "grid" else None
    base_sli = C.membros(BASE_SLIM)[".sli"]
    p_busca = {"tipo": busca["tipo"], "metodo": busca["metodo"]}
    sli = reg.tentar("gerar_sli (slide2-automacao)", lambda: P.gerar_sli(base_sli, geo, mats, METODOS, p_busca))
    bloco = busca["bloco"]
    if busca.get("prof_min", True):
        sli, n = re.subn(rf"(?m)^({re.escape(bloco)}:\n  [^\n]*\n)",
                         lambda m: m.group(1) + f"  depth: {P.fmt(caso['prof_min'])}\n", sli, count=1)
        if n != 1:
            raise ErroModelo(f"bloco '{bloco}' não encontrado para o filtro de profundidade mínima")
        lido = re.search(rf"(?m)^{re.escape(bloco)}:\n(?:  .*\n)*?  depth: (\S+)", sli)
        reg.conferir(f"{bloco}: profundidade mínima (m)", caso["prof_min"], float(lido.group(1)) if lido else None)
    if busca.get("foco"):
        f = caso["foco"]
        (x1, y1), (x2, y2) = f["p1"], f["p2"]
        txt = (f"search focus:\n  type: line  tangent: {'yes' if f['tangente'] else 'no'}\n"
               f"  1 x: {P.fmt(x1)} y: {P.fmt(y1)}\n  2 x: {P.fmt(x2)} y: {P.fmt(y2)}")
        sli = P.trocar_secao(sli, "search focus", txt, "slope limits")
        lido = re.search(r"(?m)^search focus:\n  type: (\S+)\s+tangent: (\S+)\n  1 x: (\S+) y: (\S+)\n  2 x: (\S+) y: (\S+)", sli)
        reg.conferir("linha de foco", (x1, y1, x2, y2),
                     tuple(float(lido.group(i)) for i in range(3, 7)) if lido and lido.group(1) == "line" else None)
    if busca.get("otimizar"):
        sli = reg.definir(sli, "path search: optimize", r"(?m)(^path search:\n(?:  .*\n)*?  optimize: )\d+(\n)", 1,
                          ler=lambda t: int(re.search(r"(?m)^path search:\n(?:  .*\n)*?  optimize: (\d+)", t).group(1)))
    sups = suportes(caso)
    linhas_tipo = {n: linha_tipo(n, s["props"]) for n, s in enumerate(sups, 1)}
    sli = re.sub(r"(?m)^  anchor(\d+) = type:.*$", lambda m: linhas_tipo.get(int(m.group(1)), m.group(0)), sli)
    # aderência por material (Material Dependent): seção "bond strengths" logo depois de "anchor types"
    sli = re.sub(r"(?ms)^bond strengths:\n.*?(?=^tension crack properties:)", "", sli)
    blocos = [f"  anchor{n}:\n" + "\n".join(f"    soil{k} = {P.fmt(v)}" for k, v in sorted(s["props"]["bs_mat"].items()))
              for n, s in enumerate(sups, 1) if s["props"].get("bs_mat")]
    if blocos:
        sli, nb = re.subn(r"(?m)^tension crack properties:", lambda m: "bond strengths:\n" + "\n".join(blocos)
                          + "\n\ntension crack properties:", sli, count=1)
        if nb != 1:
            raise ErroModelo("modelo-base sem 'tension crack properties' para pôr a aderência por material")
    bloco_a = "anchors:\n" + "\n".join(linha_suporte(i, i, s["p1"], s["p2"]) for i, s in enumerate(sups, 1))
    sli = P.trocar_secao(sli, "anchors", bloco_a, "back analysis of support")
    sli = re.sub(r"(?m)^  Support (\d+)(    red:)",
                 lambda m: f"  {sups[int(m.group(1)) - 1]['nome']}{m.group(2)}" if int(m.group(1)) <= len(sups)
                 else m.group(0), sli)
    sli = _sat(sli, mats)
    # leitura de volta
    modelo = C.ler_modelo(sli)
    reg.conferir("direção", "right to left", modelo["direcao"])
    reg.conferir("busca: mode", 0 if busca["tipo"] == "circular" else 1, modelo["modo"])
    codigo = dict((k, c) for k, _, c in P.BUSCAS[busca["tipo"]])[busca["metodo"]]
    reg.conferir("busca: código", codigo, modelo["busca"])
    if geo["grelha"]:
        reg.conferir("grelha de centros", tuple(geo["grelha"]), modelo["grelhas"][0] if modelo["grelhas"] else None)
    mask = sum(v for k, _, v in P.METODOS if k in METODOS)
    reg.conferir("métodos (máscara)", mask, int(C._campo(sli, "methods")))
    for k, m in mats.items():
        lin = re.search(rf"(?m)^  soil{m['slot']} = .*$", sli).group(0)
        if m.get("infinito"):
            reg.conferir(f"material {m['nome']}", "type: 3", re.search(r"type: \d+", lin).group(0))
            continue
        lido = {c: float(re.search(rf"\b{c}:\s*(\S+)", lin).group(1)) for c in ("c", "phi", "uw")}
        reg.conferir(f"material {m['nome']}", {"c": m["c"], "phi": m["phi"], "uw": m["gamma"]}, lido)
        if m.get("gamma_sat") is not None:
            uwb = re.search(r"\buwbwt:\s*(\S+)", lin)
            reg.conferir(f"material {m['nome']}: Saturated Unit Weight", m["gamma_sat"], float(uwb.group(1)) if uwb else None)
    tipos, lidos = ler_suportes(sli)
    reg.conferir("número de suportes", len(sups), len(lidos))
    for s, l in zip(sups, lidos):
        reg.conferir(f"{s['nome']}: geometria", [*s["p1"], *s["p2"]], [*l["p1"], *l["p2"]])
        pr, t = s["props"], tipos[l["tipo"]]
        esperado = {"type": TIPO_SUPORTE[pr["tipo"]], "fa": FA[pr["fa"]], "sp": pr["sp"]}
        if pr["tipo"] == "grouted_tieback":
            esperado.update({"cap": pr["cap"], "pc": pr["pc"], "bs": pr["bs"], "bt": 0, "bl": pr["bl"],
                             "bst": 1 if pr.get("bs_mat") else 0})
        else:
            esperado.update({"mpss": pr["mpss"], "mpforcedirection": pr["direcao"]})
        reg.conferir(f"{s['nome']}: propriedades", esperado, {k: t.get(k) for k in esperado})
    if caso["nivel_agua"]:
        reg.conferir("NA (nº de pontos)", len(caso["nivel_agua"]), len(modelo["na"]))
    if caso["sobrecarga"]:
        q_lido = [float(x) for x in re.findall(r"(?m)^\s*\d+ type: 0 .*? load: (\S+)", C._bloco(sli, "forces"))]
        reg.conferir("sobrecarga (kPa por trecho)", [f["q"] for f in geo["forcas"]], q_lido)
    if reg.info["erros"]:
        raise ErroModelo("leitura de volta não confere: " + "; ".join(reg.info["erros"][:5]))
    P.gravar_slim(BASE_SLIM, Path(destino), sli)
    reg.info["aplicado"]["arquivo"] = str(destino)
    return reg
