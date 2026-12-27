"""Monta, calcula e salva a cortina atirantada no PLAXIS 2D a partir de um caso genérico (montar_caso).

Validado no PLAXIS 2D 2024.2 real (pelo plaxis2d-automacao e pelo pacote cortina-plaxis2d): projeto, unidades,
contorno, soilmat MC, polygon, waterlevel, mesh, gotostages, phase, Safety, SumMsf, save, e a ativação dos
clusters na fase inicial. [não testado] no PLAXIS real: HS, interfaces, placa, n2nanchor, embedded beam (grout
body), lineload, desativação de clusters, protensão. Cada comando tenta as grafias conhecidas e grava no log
qual funcionou (modelo_info.json).
"""
from __future__ import annotations

import json
import math
import os
import time

from .api import ErroPlaxis, achar, ativar, definir, desativar, nome_de, objeto_em_fases, opcional, tentar, valor


# ---------------------------------------------------------------------- caso a partir do projeto
def contorno(p, r, Lmax_h):
    """Contorno adotado (k = múltiplo de H, padrão 3,5): x de −max(k·H; 15) a max(L_h + H; k·H; 30);
    y de −max(k·H; H + D + max(H; 6)) a 0."""
    H, D = r["H"], r["D"]
    if p["contorno_modo"] == "múltiplos de H":
        kl, kf = p["contorno_lateral_H"], p["contorno_fundo_H"]
        return (round(-kl * H, 1), round(-(H + D + kf * H), 1), round(Lmax_h + kl * H, 1), 0.0)
    k = p["plaxis_contorno_H"]
    xmin = -max(k * H, 15.0)
    xmax = max(Lmax_h + H, k * H, 30.0)
    ymin = -max(k * H, H + D + max(H, 6.0))
    return (round(xmin, 1), round(ymin, 1), round(xmax, 1), 0.0)


def montar_caso(p, item, derivados, modelo_solo, ident):
    alt, r = item["alt"], item["manual"]
    a = math.radians(alt["alfa"])
    tir = []
    for li in r["linhas"]:
        tir.append({"nome": li["nome"], "cabeca": (0.0, -li["z"]), "alfa": alt["alfa"], "L_livre": li["L_livre"],
                    "L_bulbo": li["L_bulbo"], "s": alt["s"], "n_cord": li["n_cord"],
                    "EA": li.get("EA", li["n_cord"] * derivados["EA_cordoalha"]), "protensao": li["protensao"], "T_manual": li["T"],
                    "D_bulbo": p["D_bulbo"], "E_bulbo": p["E_bulbo"] * 1e6, "Tskin": math.pi * p["D_bulbo"] * li["qs"],
                    "T_adm_aco": li["T_adm_aco"], "T_adm_bulbo": li["T_adm_bulbo"]})
    Lh = max((li["L_livre"] + li["L_bulbo"]) * math.cos(a) for li in r["linhas"])
    cont = contorno(p, r, Lh)
    xmin, ymin, xmax, _ = cont
    cams, z = [], 0.0
    for i, cm in enumerate(p["camadas"]):
        E = derivados["camadas"][i]["E"]
        cams.append({"chave": f"C{i + 1}", "nome": cm["nome"], "y_topo": -z, "y_base": -(z + cm["espessura"]),
                     "gamma": cm["gamma"], "gamma_sat": cm["gamma_sat"], "c": cm["c"],
                     "phi": cm["phi"], "psi": derivados["camadas"][i]["psi"], "E": E, "nu": cm["nu"], "Rinter": cm["Rinter"]})
        z += cm["espessura"]
    cams = [c for c in cams if c["y_topo"] > ymin + 1e-6]
    cams[-1]["y_base"] = ymin
    zw, H = p["zw"], r["H"]
    if zw >= H:
        na = [(xmin, -zw), (xmax, -zw)] if zw < -ymin else None
    else:   # rebaixado no lado escavado até o fundo; transição vertical na face da cortina
        na = [(xmin, -H), (0.0, -H), (0.0, -zw), (xmax, -zw)]
    etapas = []
    for li in r["linhas"]:
        etapas.append({"cota": -round(min(li["z"] + p["escavar_abaixo"], H), 2), "tirantes": [li["nome"]]})
    etapas.append({"cota": -H, "tirantes": []})
    # junta etapas com a mesma cota (linha muito perto do fundo)
    unidas = []
    for e in etapas:
        if unidas and abs(unidas[-1]["cota"] - e["cota"]) < 0.05:
            unidas[-1]["tirantes"] += e["tirantes"]
        else:
            unidas.append(e)
    q = p["q"]
    sob = {"x1": max(p["q_x1"], 0.0), "x2": min(p["q_x2"], xmax), "q": q} if q > 0 and p["q_x1"] < xmax else None
    from .. import terreno as TER
    tras = [(0.0, 0.0)] + TER.perfil(p, 0.0, xmax)
    ytop = max(0.0, max(y for _, y in tras))
    cont = (xmin, ymin, xmax, round(ytop, 3))
    if cams:
        cams[0]["y_topo"] = max(cams[0]["y_topo"], ytop)
    return {"id": ident, "descricao": item.get("descricao", ""), "modelo_solo": modelo_solo, "contorno": cont,
            "terreno_tras": tras, "terreno_horizontal": all(abs(y) < 1e-9 for _, y in tras),
            "camadas": cams, "nivel_agua": na, "sobrecarga": sob, "escavacao": unidas, "tirantes": tir, "H": H,
            "parede": {"x": 0.0, "topo": 0.0, "ponta": -(H + r["D"])},
            "mola_topo": (derivados.get("k_viga") or None) if alt.get("viga_topo") else None,
            "placa": {"EA": derivados["EA_parede"], "EI": derivados["EI_parede"], "w": derivados["w_parede"], "nu": 0.2},
            "HS": {"fator_Eoed": p["hs_fator_Eoed"], "fator_Eur": p["hs_fator_Eur"], "m": p["hs_m"],
                   "pref": p["hs_pref"], "nu_ur": p["hs_nu_ur"]}}


def pontos_tirante(t):
    a = math.radians(t["alfa"])
    x0, y0 = t["cabeca"]
    p1 = (x0 + t["L_livre"] * math.cos(a), y0 - t["L_livre"] * math.sin(a))
    L = t["L_livre"] + t["L_bulbo"]
    return (x0, y0), p1, (x0 + L * math.cos(a), y0 - L * math.sin(a))


def regioes(caso):
    """Polígonos: lado escavado em fatias (uma por etapa, cortadas nas camadas) e camadas abaixo; lado contido em camadas."""
    xmin, ymin, xmax, ymax = caso["contorno"]
    cams = caso["camadas"]
    regs = []

    def pedacos(ya, yb):
        """Pedaços de [yb, ya] (ya > yb) cortados nas camadas: [(material, y_sup, y_inf)]."""
        out = []
        for c in cams:
            s, i = min(ya, c["y_topo"]), max(yb, c["y_base"])
            if s - i > 1e-6:
                out.append((c["chave"], s, i))
        return out

    topo = 0.0             # lado escavado: terreno inicial na cota do topo da cortina
    for k, et in enumerate(caso["escavacao"]):
        for mat, s, i in pedacos(topo, et["cota"]):
            regs.append({"material": mat, "pts": [(xmin, s), (0.0, s), (0.0, i), (xmin, i)], "escavacao": k})
        topo = et["cota"]
    for mat, s, i in pedacos(topo, ymin):
        regs.append({"material": mat, "pts": [(xmin, s), (0.0, s), (0.0, i), (xmin, i)]})
    tras = caso.get("terreno_tras") or [(0.0, 0.0), (xmax, 0.0)]
    if all(abs(y) < 1e-9 for _, y in tras):
        for mat, s, i in pedacos(0.0, ymin):
            regs.append({"material": mat, "pts": [(0.0, s), (xmax, s), (xmax, i), (0.0, i)]})
        return regs
    # terreno qualquer atrás da cortina: cada camada é a faixa horizontal recortada pelo terreno
    from shapely.geometry import Polygon, box
    lado = Polygon(tras + [(xmax, ymin), (0.0, ymin)])
    for c in cams:
        topo_c = c["y_topo"] if c is not cams[0] else max(ymax, c["y_topo"]) + 1.0
        pedaco = lado.intersection(box(0.0, c["y_base"], xmax, topo_c))
        for pol in getattr(pedaco, "geoms", [pedaco]):
            if pol.geom_type == "Polygon" and pol.area > 1e-6:
                pts = [(round(x, 6), round(y, 6)) for x, y in pol.exterior.coords[:-1]]
                regs.append({"material": c["chave"], "pts": pts})
    return regs


def y_terreno(tras, x):
    """Cota do terreno atrás da cortina na abscissa x."""
    for (x0, y0), (x1, y1) in zip(tras, tras[1:]):
        if x0 - 1e-9 <= x <= x1 + 1e-9 and x1 > x0:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return tras[-1][1]


# ---------------------------------------------------------------------- modelo
class CortinaPlaxis:
    def __init__(self, s_i, g_i, malha=0.05, max_passos=1000):
        self.s_i, self.g_i = s_i, g_i
        self.malha, self.max_passos = malha, max_passos
        self.log = []
        self.nomes = {}

    def _solo(self, m, modelo, HSp):
        g, log = self.g_i, self.log
        hs = modelo == "HS"
        mat = g.soilmat()
        definir(log, mat, "Identification", f"{m['chave']}_{'HS' if hs else 'MC'}")
        if hs:
            tentar(log, "SoilModel HS", lambda: mat.setproperties("SoilModel", 3),
                   lambda: mat.setproperties("SoilModel", "Hardening soil"))
        else:
            tentar(log, "SoilModel MC", lambda: mat.setproperties("SoilModel", 2))
        definir(log, mat, "DrainageType", "Drained")
        definir(log, mat, "gammaUnsat", m["gamma"])
        definir(log, mat, "gammaSat", m["gamma_sat"])
        if hs:
            e50 = m["E"]
            definir(log, mat, "E50ref", e50, ("E50Ref",))
            definir(log, mat, "EoedRef", e50 * HSp["fator_Eoed"], ("Eoedref", "EOedRef"))
            definir(log, mat, "EurRef", e50 * HSp["fator_Eur"], ("Eurref", "EURRef"))
            definir(log, mat, "powerm", HSp["m"], ("m", "Powerm"))
            opcional(log, "nuUR", lambda: definir(log, mat, "nuUR", HSp["nu_ur"], ("nu_ur", "NuUR")))
            opcional(log, "pRef", lambda: definir(log, mat, "pRef", HSp["pref"], ("Pref", "pref")))
        else:
            definir(log, mat, "ERef", m["E"], ("Eref",))
            definir(log, mat, "nu", m["nu"])
        definir(log, mat, "cRef", max(m["c"], 0.1), ("cref",))
        definir(log, mat, "phi", m["phi"])
        definir(log, mat, "psi", m["psi"])
        if m["Rinter"] < 1:
            opcional(log, f"Rinter {m['chave']}",
                     lambda: (definir(log, mat, "InterfaceStrengthDetermination", "Manual",
                                      ("InterfaceStrength", "Strength")),
                              definir(log, mat, "Rinter", m["Rinter"])))
        return mat

    def _placa_mat(self, p):
        g, log = self.g_i, self.log
        pm = g.platemat()
        definir(log, pm, "Identification", "Estacas")
        opcional(log, "MaterialType placa", lambda: definir(log, pm, "MaterialType", "Elastic", ("PlateType",)))
        opcional(log, "isotrópica", lambda: definir(log, pm, "IsIsotropic", True, ("Isotropic",)))
        definir(log, pm, "EA1", p["EA"], ("EA",))
        definir(log, pm, "EI", p["EI"])
        definir(log, pm, "w", p["w"])
        opcional(log, "nu placa", lambda: definir(log, pm, "StructNu", p["nu"], ("nu", "Nu", "StructNu12")))
        return pm

    def _ancora_mat(self, t):
        g, log = self.g_i, self.log
        am = g.anchormat()
        definir(log, am, "Identification", f"Livre_{t['nome']}")
        opcional(log, "MaterialType âncora", lambda: definir(log, am, "MaterialType", "Elastic", ("Elasticity",)))
        definir(log, am, "EA", t["EA"])
        definir(log, am, "Lspacing", t["s"], ("LSpacing",))
        return am

    def _bulbo_mat(self, t):
        g, log = self.g_i, self.log
        bm = tentar(log, "material embedded beam", lambda: g.embeddedbeammat(), lambda: g.embeddedbeamrowmat())
        definir(log, bm, "Identification", f"Bulbo_{t['nome']}")
        opcional(log, "MaterialType bulbo", lambda: definir(log, bm, "MaterialType", "Elastic"))
        definir(log, bm, "E", t["E_bulbo"], ("Eref", "E1"))
        definir(log, bm, "gamma", 0.0, ("Gamma", "w"))
        definir(log, bm, "Lspacing", t["s"], ("LSpacing",))
        definir(log, bm, "Diameter", t["D_bulbo"], ("D",))
        opcional(log, "atrito linear", lambda: definir(log, bm, "AxialSkinResistance", "Linear",
                                                        ("SkinResistance", "Distribution")))
        definir(log, bm, "TSkinStartMax", t["Tskin"], ("TskinStartMax", "Tskinstartmax"))
        definir(log, bm, "TSkinEndMax", t["Tskin"], ("TskinEndMax", "Tskinendmax"))
        opcional(log, "lateral ilimitada", lambda: definir(log, bm, "LateralResistance", "Unlimited"))
        opcional(log, "Fmax = 0", lambda: definir(log, bm, "Fmax", 0.0, ("FbaseMax", "Fbasemax")))
        return bm

    def construir(self, caso):
        g, log = self.g_i, self.log
        self.s_i.new()
        tentar(log, "plane strain / 15 nós",
               lambda: g.setproperties("ModelType", "Plane strain", "ElementType", "15-Noded"),
               lambda: (setattr(g.Project, "ModelType", "Plane strain"), setattr(g.Project, "ElementType", "15-Noded")))
        tentar(log, "unidades", lambda: g.setproperties("UnitForce", "kN", "UnitLength", "m", "UnitTime", "day",
                                                        "WaterWeight", 10.0))
        opcional(log, "título", lambda: g.setproperties("Title", caso["id"]))
        xmin, ymin, xmax, ymax = caso["contorno"]
        g.SoilContour.initializerectangular(xmin, ymin, xmax, ymax)
        mats = {c["chave"]: self._solo(c, caso["modelo_solo"], caso["HS"]) for c in caso["camadas"]}

        g.gotostructures()
        self.solos_esc = {}
        for r in regioes(caso):
            res = g.polygon(*r["pts"])
            solo = achar(res, "Soil")
            tentar(log, "atribuir material", lambda s=solo, n=r["material"]: s.setproperties("Material", mats[n]),
                   lambda s=solo, n=r["material"]: g.setmaterial(s, mats[n]))
            if "escavacao" in r:
                self.solos_esc.setdefault(r["escavacao"], []).append(solo)
        self.nomes["solos_escavacao"] = {k: [nome_de(s) for s in v] for k, v in self.solos_esc.items()}

        par = caso["parede"]
        pm = self._placa_mat(caso["placa"])
        a, b = (par["x"], par["topo"]), (par["x"], par["ponta"])
        self.placa = achar(g.plate(a, b), "Plate")
        tentar(log, "material placa", lambda: self.placa.setproperties("Material", pm),
               lambda: setattr(self.placa, "Material", pm))
        ip = opcional(log, "interface +", lambda: achar(g.posinterface(a, b), "Interface"))
        ineg = opcional(log, "interface -", lambda: achar(g.neginterface(a, b), "Interface"))
        self.interfaces = [i for i in (ip, ineg) if i is not None]
        self.nomes["placa"] = nome_de(self.placa)
        self.nomes["interfaces"] = [nome_de(i) for i in self.interfaces]

        # viga de coroamento como apoio no topo: âncora de ponta fixa horizontal com EA/(Lspacing·Leq) = k
        self.mola_topo = None
        k = caso.get("mola_topo")
        if k:
            def _mola():
                mm = g.anchormat()
                definir(log, mm, "Identification", "Viga_topo")
                opcional(log, "MaterialType viga topo", lambda: definir(log, mm, "MaterialType", "Elastic", ("Elasticity",)))
                definir(log, mm, "EA", float(k))
                definir(log, mm, "Lspacing", 1.0, ("LSpacing",))
                fa = achar(tentar(log, "fixed-end anchor", lambda: g.fixedendanchor((0.0, 0.0)),
                                  lambda: g.fixedendanchor(0.0, 0.0)), "Anchor")
                opcional(log, "direção x", lambda: definir(log, fa, "Direction_x", 1.0, ("Directionx",)))
                opcional(log, "direção y", lambda: definir(log, fa, "Direction_y", 0.0, ("Directiony",)))
                opcional(log, "comprimento equivalente", lambda: definir(log, fa, "EquivalentLength", 1.0,
                                                                         ("Equivalent_length", "Lequivalent")))
                tentar(log, "material viga topo", lambda: fa.setproperties("Material", mm),
                       lambda: setattr(fa, "Material", mm))
                return fa
            self.mola_topo = opcional(log, f"viga de coroamento como mola no topo (k = {k:.0f} kN/m/m) [não testado]", _mola)
            self.nomes["mola_topo"] = nome_de(self.mola_topo) if self.mola_topo is not None else None

        self.tirantes = {}
        for t in caso["tirantes"]:
            p0, p1, p2 = pontos_tirante(t)
            am, bm = self._ancora_mat(t), self._bulbo_mat(t)
            anc = achar(g.n2nanchor(p0, p1), "Anchor")
            tentar(log, f"material {t['nome']}", lambda a=anc, m=am: a.setproperties("Material", m),
                   lambda a=anc, m=am: setattr(a, "Material", m))
            emb = achar(tentar(log, "embedded beam", lambda: g.embeddedbeam(p1, p2),
                               lambda: g.embeddedbeamrow(p1, p2)), "Embedded")
            tentar(log, f"material bulbo {t['nome']}", lambda e=emb, m=bm: e.setproperties("Material", m),
                   lambda e=emb, m=bm: setattr(e, "Material", m))
            opcional(log, f"grout body {t['nome']}",
                     lambda e=emb: definir(log, e, "Behaviour", "Grout body", ("Behavior",)),
                     lambda e=emb: definir(log, e, "Behaviour", "Grout"))
            self.tirantes[t["nome"]] = (anc, emb)
        self.nomes["tirantes"] = {k: {"ancora": nome_de(a), "bulbo": nome_de(e)} for k, (a, e) in self.tirantes.items()}

        sc = caso.get("sobrecarga")
        self.cargas = []
        if sc and sc["q"]:      # uma carga por trecho do terreno entre x1 e x2, sobre o terreno
            tras = caso.get("terreno_tras") or [(0.0, 0.0), (xmax, 0.0)]
            xs = [sc["x1"]] + sorted({x for x, _ in tras if sc["x1"] + 1e-6 < x < sc["x2"] - 1e-6}) + [sc["x2"]]
            for a_, b_ in zip(xs, xs[1:]):
                ya, yb = y_terreno(tras, a_), y_terreno(tras, b_)
                c_ = achar(g.lineload((a_, ya), (b_, yb)), "LineLoad")
                # o Line load do PLAXIS é por metro da linha (conferido em 26/12/2026 no PLAXIS 2D real: coluna
                # elástica com topo a 36,9°, qy = −10 deu σ'yy = −12,5 kPa no fundo = 10 · 5 m / 4 m) e q é por metro
                # na horizontal: no trecho inclinado β vai q · cos β (mesma força q · Δx; num degrau vertical, zero)
                qy = -sc["q"] * (b_ - a_) / math.hypot(b_ - a_, yb - ya)
                tentar(log, "qy da sobrecarga", lambda c_=c_, qy=qy: definir(log, c_, "qy_start", qy, ("qy_start_ref", "qy")))
                self.cargas.append(c_)
            self.nomes["sobrecarga"] = [nome_de(c_) for c_ in self.cargas]

        wl = None
        if caso.get("nivel_agua"):
            g.gotoflow()
            wl = g.waterlevel(*caso["nivel_agua"])
            if isinstance(wl, (list, tuple)):
                wl = wl[0]

        g.gotomesh()
        tentar(log, "gerar malha", lambda: g.mesh(self.malha), lambda: g.mesh())

        g.gotostages()
        fi = g.InitialPhase
        # K0 procedure só vale com terreno e camadas horizontais (manual do PLAXIS); com terreno inclinado atrás da
        # cortina, as tensões iniciais saem do peso próprio (Gravity loading)
        tipo_ini = "K0 procedure" if caso.get("terreno_horizontal", True) else "Gravity loading"
        self.nomes["fase_inicial"] = tipo_ini
        definir(log, fi, "DeformCalcType", tipo_ini, ("CalculationType",))

        def _ativar_solos():   # validado no 2024.2: clusters criados por script nascem inativos
            solos = list(g.Soils)
            if not solos:
                raise ErroPlaxis("g.Soils vazio")
            for s_ in solos:
                g.activate(s_, fi)
            return len(solos)
        self.nomes["solos_ativados"] = tentar(log, "ativar solos na fase inicial", _ativar_solos,
                                              lambda: g.activate(g.Soils, fi))
        if wl is not None:
            tentar(log, "NA global",
                   lambda: g.Water.GlobalWaterLevel.__setitem__(fi, wl),
                   lambda: g.setglobalwaterlevel(wl, fi),
                   lambda: g.makeglobal(wl),
                   lambda: setattr(g.Water, "GlobalWaterLevel", wl))
        fases = []

        def nova(anterior, ident, reset=False):
            f = g.phase(anterior)
            opcional(log, f"nome {ident}", lambda: definir(log, f, "Identification", ident))
            opcional(log, "iter manual", lambda: f.Deform.setproperties("UseDefaultIterationParams", False))
            opcional(log, "max passos", lambda: f.Deform.setproperties("MaxSteps", self.max_passos))
            if reset:
                opcional(log, "zerar deslocamentos", lambda: f.Deform.setproperties("ResetDisplacementsToZero", True))
            fases.append((ident, f))
            return f

        f = nova(fi, "F01_cortina_sobrecarga")
        ativar(log, g, self.placa, f, "placa")
        if self.mola_topo is not None:      # a viga é concretada antes de escavar
            ativar(log, g, self.mola_topo, f, "viga de coroamento (mola no topo)")
        for i in self.interfaces:
            opcional(log, "ativar interface", lambda i=i: ativar(log, g, i, f))
        for c_ in self.cargas:
            ativar(log, g, c_, f, "sobrecarga")
        tir = {t["nome"]: t for t in caso["tirantes"]}
        n = 2
        for k, et in enumerate(caso["escavacao"]):
            f = nova(f, f"F{n:02d}_escavacao_{abs(et['cota']):.1f}m", reset=(k == 0))
            n += 1
            for s_ in self.solos_esc.get(k, []):
                desativar(log, g, s_, f, f"cluster de escavação {k + 1}")
            for nome in et["tirantes"]:
                f = nova(f, f"F{n:02d}_tirante_{nome}")
                n += 1
                anc, emb = self.tirantes[nome]
                ativar(log, g, anc, f, f"âncora {nome}")
                ativar(log, g, emb, f, f"bulbo {nome}")
                a_f = objeto_em_fases(g, anc)
                F = tir[nome]["protensao"]
                tentar(log, f"protensão {nome} = {F} kN",
                       lambda a=a_f, fz=f, F=F: (a.AdjustPrestress.__setitem__(fz, True), a.PrestressForce.__setitem__(fz, F)),
                       lambda a=a_f, fz=f, F=F: (g.set(a.AdjustPrestress, fz, True), g.set(a.PrestressForce, fz, F)),
                       lambda a=anc, fz=f, F=F: (a.AdjustPrestress.__setitem__(fz, True), a.PrestressForce.__setitem__(fz, F)))
        fs = nova(f, f"F{n:02d}_safety", reset=True)
        definir(log, fs, "DeformCalcType", "Safety", ("CalculationType",))
        opcional(log, "passos safety", lambda: fs.Deform.setproperties("MaxSteps", self.max_passos))
        # guarda os passos da Safety para a curva ΣMsf × deslocamento (Max number of steps stored)
        opcional(log, "passos guardados safety", lambda: fs.setproperties("MaxStepsStored", 250),
                 lambda: setattr(fs, "MaxStepsStored", 250))
        self.fases = fases
        self.nomes["fases"] = [i for i, _ in fases]
        return fases

    def calcular(self):
        t0 = time.time()
        tentar(self.log, "calcular", lambda: self.g_i.calculate())
        res = []
        fases = list(self.fases)
        try:                                   # a fase inicial também: no Gravity loading o terreno pode colapsar
            fases.insert(0, ("Initial phase", self.g_i.InitialPhase))
        except Exception:  # noqa: BLE001
            pass
        for ident, f in fases:
            r = {"fase": ident, "resultado": str(valor(getattr(f, "CalculationResult", None)))}
            try:
                r["LogInfo"] = str(valor(f.LogInfo))
            except Exception:  # noqa: BLE001
                pass
            if ident.endswith("safety"):
                r["SumMsf"] = opcional(self.log, "SumMsf", lambda f=f: float(valor(f.Reached.SumMsf)))
            res.append(r)
        return res, round(time.time() - t0, 1)


def rodar_caso(s_i, g_i, caso, pasta_resultados, malha=0.05):
    pasta = os.path.join(pasta_resultados, caso["id"])
    os.makedirs(pasta, exist_ok=True)
    proj = os.path.abspath(os.path.join(pasta, caso["id"] + ".p2dx"))
    m = CortinaPlaxis(s_i, g_i, malha=malha)
    info = {"id": caso["id"], "caso": caso, "projeto": proj, "inicio": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        m.construir(caso)
        tentar(m.log, "salvar", lambda: g_i.save(proj), lambda: s_i.save(proj))
        info["fases_calc"], info["t_calc_s"] = m.calcular()
        tentar(m.log, "salvar resultados", lambda: g_i.save(proj), lambda: s_i.save(proj))
        fs = [r.get("SumMsf") for r in info["fases_calc"] if r.get("SumMsf")]
        info["FS"] = fs[-1] if fs else None
        ruins = [r for r in info["fases_calc"]
                 if (r["resultado"] not in ("1", "OK", "True") and not (r["fase"] == "Initial phase"
                                                                       and r["resultado"] == "None"))
                 or r.get("LogInfo") not in (None, "0", "None")]
        info["ok"] = not ruins
        if ruins:
            r0 = ruins[0]
            info["erro"] = (f"fase {r0['fase']} não calculou (resultado {r0['resultado']}, LogInfo {r0.get('LogInfo')}); "
                            f"{len(ruins)} fase(s) sem resultado"
                            + ("; LogInfo 111 = o solo colapsa (Soil body seems to collapse): confira trechos do "
                               "terreno mais íngremes que φ' (avisos do cálculo manual) e a sobrecarga sobre eles"
                               if any(r.get("LogInfo") == "111" for r in ruins) else ""))
    except Exception as e:  # noqa: BLE001
        info["ok"] = False
        info["erro"] = f"{type(e).__name__}: {e}"[:2000]
    info["nomes"] = m.nomes
    info["log_api"] = m.log
    with open(os.path.join(pasta, "modelo_info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1, default=str)
    return info
