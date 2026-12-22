"""Motor GEO5 2024: para cada alternativa escolhida, roda dois módulos do GEO5 e normaliza o resultado (fluxo.py).

1. Sheeting Check: método da viga sobre apoio elástico com as etapas construtivas (escava, instala e protende cada
   linha, escava até H). Dá o deslocamento, o momento, a força em cada tirante em cada etapa e a estabilidade
   interna dos tirantes (Kranz).
2. Slope Stability: estabilidade global na última etapa (Spencer, busca circular e poligonal otimizadas), com a
   estaca como "anti-slide pile" e os tirantes com a capacidade admissível. O menor FS governa.

Os dois usam o conjunto de configurações "Brasil" do GEO5. O GEO5 não tem API: o programa gera o arquivo GEO5 XML,
abre o GEO5, importa, calcula, exporta o relatório em texto e salva o arquivo nativo (.gp2 / .gst) para conferir.
"""
from __future__ import annotations

import json
import os
import time
import traceback
from pathlib import Path

from .. import entrada as E
from . import global_cortina as GC
from . import sheeting as S
from . import talude as TL
from .driver import PASTA_PADRAO, Geo5

br = E.br


def pasta_geo5(p):
    return p.get("geo5_pasta") or os.environ.get("GEO5_PASTA") or PASTA_PADRAO


def _ler(arq):
    try:
        return json.loads(Path(arq).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def rodar_sheeting(caso, dest, pasta_exe, log):
    xml = dest / "sheeting_check.xml"
    etapas = S.gerar_xml(caso, xml)
    g = Geo5("sheeting_check", pasta_exe, log=lambda *a: None).abrir()
    try:
        g.importar_xml(xml)
        g.abrir_analise()
        for k in range(1, len(etapas) + 1):
            g.etapa(k)
        txt = g.exportar_relatorio(dest / "sheeting_check_relatorio.txt")
        try:
            g.salvar_como(dest / "sheeting_check.gp2")
        except Exception as e:  # noqa: BLE001
            log(f"    (não salvou o .gp2: {e})")
    finally:
        g.fechar()
    r = S.ler_relatorio(Path(txt).read_text(encoding="utf-8-sig"))
    return {"etapas_nomes": etapas, "etapas": r}


def rodar_talude(modelo, dest, pasta_exe, log):
    xml = dest / "slope_stability.xml"
    TL.gerar_xml(modelo, xml)
    g = Geo5("slope_stability", pasta_exe, log=lambda *a: None).abrir()
    try:
        g.importar_xml(xml)
        g.abrir_analise_talude()
        for k in range(1, len(modelo["analises"]) + 1):
            g.analisar_talude(k)
        txt = g.exportar_relatorio(dest / "slope_stability_relatorio.txt")
        try:
            g.salvar_como(dest / "slope_stability.gst")
        except Exception as e:  # noqa: BLE001
            log(f"    (não salvou o .gst: {e})")
    finally:
        g.fechar()
    return TL.ler_relatorio(Path(txt).read_text(encoding="utf-8-sig"))


def normalizar(res, p):
    caso, sc, gl = res["caso"], res["sheeting"], res["global"]
    H = caso["H"]
    et = [e for _, e in sorted(sc["etapas"].items(), key=lambda kv: int(kv[0]))]
    out = {"avisos": [], "motivos": []}
    incompletas = [i + 1 for i, e in enumerate(et) if not e.get("completa") or e.get("M_max") is None]
    if incompletas:
        out["motivos"].append(f"Sheeting Check sem resultado nas etapas {incompletas}")
    us = [abs(e["u_max_mm"]) for e in et if e.get("u_max_mm") is not None]
    ms = [abs(e["M_max"]) for e in et if e.get("M_max") is not None]
    out["u_max_mm"] = max(us) if us else None
    out["delta_H_pct"] = out["u_max_mm"] / 10 / H if us else None
    out["M_max"] = max(ms) * p["s_estaca"] if ms else None       # GEO5: por metro de parede → por estaca
    out["tirantes"] = []
    for k, t in enumerate(caso["tirantes"], 1):
        fs_ = [a["F"] for e in et for a in e.get("tirantes", []) if a["n"] == k]
        kr = [a for e in et for a in e.get("kranz", []) if a["n"] == k and a.get("FS") is not None]
        out["tirantes"].append({"nome": t["nome"], "T_max": max(fs_) if fs_ else None, "T_manual": t["T_manual"],
                                "T_adm_aco": t["T_adm_aco"], "T_adm_bulbo": t["T_adm_bulbo"],
                                "kranz_FS": min(a["FS"] for a in kr) if kr else None})
    fin = et[-1] if et else {}
    if fin.get("perfil"):
        out["curva"] = {"z": [r[0] for r in fin["perfil"]], "u_mm": [-r[3] for r in fin["perfil"]],
                        "M": [r[6] for r in fin["perfil"]]}
    req = next((e.get("kranz_FS_req") for e in et if e.get("kranz_FS_req")), None)
    for t in out["tirantes"]:
        if t["kranz_FS"] is not None and req and t["kranz_FS"] < req:
            out["avisos"].append(f"Kranz (estabilidade interna) {t['nome']}: FS = {br(t['kranz_FS'])} < {br(req)}")
    for a in gl:
        if not a.get("FS"):
            out["avisos"].append(f"GEO5 Slope Stability: Spencer, superfície {a['superficie']}: o GEO5 não achou "
                                 "solução (o FS vem da outra análise)")
    fss = [a for a in gl if a.get("FS")]
    if fss:
        g = min(fss, key=lambda a: a["FS"])
        out["FS"] = g["FS"]
        out["governa"] = f"Spencer, superfície {g['superficie']}" + (" (corta a estaca)" if g["estaca_cortada"] else
                                                                       " (passa abaixo da ponta da estaca)")
    else:
        out["FS"] = None
    from .. import terreno as TER
    if TER.tipo_de(p) != TER.HORIZONTAL:
        out["avisos"].append(f"terreno atrás da cortina ({TER.descricao(p)}): entra no Slope Stability; no Sheeting "
                             "Check o terreno ainda vai horizontal (o tipo de terreno do Sheeting Check não foi ligado), "
                             "então o empuxo do GEO5 fica menor que o do cálculo manual")
    if caso.get("viga_coroamento"):
        out["avisos"].append("viga de coroamento com rigidez: não entra no modelo do GEO5 (a favor da segurança)")
    out["linhas_memoria"] = [
        ["Sheeting Check: etapas", "; ".join(f"{i + 1}. {n}" for i, n in enumerate(sc["etapas_nomes"])), "", ""],
        ["Sheeting Check: deslocamento máximo (todas as etapas)", f"{br(out['u_max_mm'], 1)} mm" if us else "-",
         f"δ/H = {br(out['delta_H_pct'], 3)} %" if us else "", ""],
        ["Sheeting Check: momento máximo (todas as etapas)", f"{br(max(ms), 1)} kN·m/m" if ms else "-",
         f"{br(out['M_max'], 1)} kN·m por estaca" if ms else "", ""]]
    for t in out["tirantes"]:
        cap = min(t["T_adm_aco"], t["T_adm_bulbo"])
        out["linhas_memoria"].append([f"Tirante {t['nome']}: maior força no Sheeting Check", f"{br(t['T_max'], 1)} kN",
                                      f"≤ {br(cap, 1)} kN (menor entre aço e bulbo); manual {br(t['T_manual'], 1)} kN",
                                      "ok" if t["T_max"] is not None and t["T_max"] <= cap * 1.0001 else "NÃO"])
        if t["kranz_FS"] is not None:
            out["linhas_memoria"].append([f"Tirante {t['nome']}: estabilidade interna (Kranz)", f"FS = {br(t['kranz_FS'])}",
                                          f"≥ {br(req)} (configuração Brasil do GEO5)" if req else "",
                                          "ok" if not req or t["kranz_FS"] >= req else "NÃO"])
    for a in gl:
        out["linhas_memoria"].append([f"Slope Stability: análise {a['n']} ({a['superficie']}, {a.get('metodo') or 'Spencer'})",
                                      f"FS = {br(a['FS'], 2)}" if a.get("FS") else "sem FS",
                                      f"≥ {br(p['FS_min'])}", "corta a estaca" if a["estaca_cortada"] else
                                      "passa abaixo da ponta"])
    return out


class MotorGeo5:
    nome = "geo5"
    rotulo = "GEO5 2024"
    descricao_metodo = ("GEO5 Sheeting Check (método da viga sobre apoio elástico, com as etapas construtivas: escavação, "
                        "instalação e protensão de cada linha) para deslocamento, momento e força nos tirantes, e "
                        "estabilidade interna dos tirantes (Kranz); GEO5 Slope Stability (Spencer, busca circular e "
                        "poligonal otimizadas) para o FS global na última etapa. Configuração \"Brasil\" do GEO5.")
    limitacoes = ["GEO5 Sheeting Check: a cortina de estacas entra como parede retangular de concreto com o mesmo EI "
                  "por metro (o GEO5 lê só o EI e o E na viga sobre apoio elástico).",
                  "GEO5 Slope Stability: equilíbrio limite; a estaca resiste com o cortante V e os tirantes com a "
                  "capacidade admissível quando a superfície passa além do trecho livre.",
                  "GEO5 Sheeting Design (ficha) não entra na cortina atirantada: o Sheeting Design só recebe os dados "
                  "do Sheeting Check por Copy data / Paste data, e os tirantes não vão junto (ele calcula a cortina "
                  "como em balanço). A ficha fica com o cálculo manual e com o Sheeting Check (etapas) e o Slope "
                  "Stability (global).",
                  "GEO5: sem API; o programa gera o GEO5 XML e opera a janela do GEO5 (não mexa no GEO5 enquanto roda)."]

    def __init__(self):
        self.progresso = lambda txt: None

    def abrir(self, p, log):
        self.pasta_exe = pasta_geo5(p)
        for exe in ("SheetingCheck_5_EN.exe", "SlopeStability_5_EN.exe"):
            if not (Path(self.pasta_exe) / exe).exists():
                raise RuntimeError(f"Não achei o GEO5 em {self.pasta_exe} ({exe}). Indique a pasta com --geo5.")
        log(f"GEO5 2024 em {self.pasta_exe}")

    def fechar(self):
        pass

    @staticmethod
    def assinatura(x):
        a, r = x["alt"], x["manual"]
        return (a["s"], a["alfa"], r["D"], tuple((li["z"], li.get("aco", li["n_cord"]), li["L_livre"], li["L_bulbo"], li["qs"],
                                                  li["protensao"]) for li in r["linhas"]))

    def premissas(self, p, der):
        t = (12.0 * der["EI_parede"] / (der["Ecs"] * 1000.0)) ** (1 / 3)
        return [
            ["Programa", "GEO5 2024: Sheeting Check e Slope Stability, por arquivo GEO5 XML", "sem API oficial"],
            ["Configuração (Settings)", "\"Brasil\" do GEO5: concreto NBR 6118-2014, empuxo ativo Coulomb, passivo "
             "Mazindrani (Rankine), FS de Kranz 1,50, FS global 1,50", "GEO5"],
            ["Solos", "γ, γsat, c, φ, ν e Eoed de cada camada; δ = 0 (parede lisa, como o Rankine do app); "
             "não coesivo (K0 = 1 − sen φ, como o app)", "seção 3"],
            ["Modulus Kh", "input by distribution: o kh de cada camada calculado pelo app (Schmitt), atrás e na frente",
             "seção 3"],
            ["Parede (Geometry)", f"RC rectangular wall com o mesmo EI do app: t = (12·EI/E)^(1/3) = {br(t, 3)} m, "
             f"E = {br(der['Ecs'], 0)} MPa", "seção 3"],
            ["Tirantes (Anchors)", "posição, α, trecho livre, bulbo, espaçamento e protensão do app; E = 210 GPa e "
             "diâmetro que dá a área EA/E do app", "alternativa"],
            ["Etapas", f"escava até {br(p['escavar_abaixo'])} m abaixo de cada linha, instala e protende; última "
             "escavação até H", "entrada"],
            ["Água", "NA atrás no zw; na frente, no fundo da escavação de cada etapa (se acima)", "seção 3"],
            ["Estabilidade global", "Slope Stability, Spencer, superfície circular e poligonal com otimização; estaca "
             f"como anti-slide pile (V = {br(der['V_estaca'], 1)} kN, espaçamento {br(p['s_estaca'])} m); tirantes com "
             "a capacidade admissível (menor entre aço e bulbo)", "regra do app (igual ao Slide modo ativo)"],
        ]

    def rodar(self, item, p, der, pasta, log):
        ident = item["alt"]["id"]
        dest = Path(pasta) / ident
        dest.mkdir(parents=True, exist_ok=True)
        res = _ler(dest / "resultados.json")
        if res and res.get("status") == "OK":
            log(f"    {ident}: já calculado")
        else:
            caso = S.caso_geo5(p, item, der)
            res = {"id": ident, "caso": caso, "status": "FALHOU"}
            t0 = time.time()
            try:
                self.progresso(f"{ident}: Sheeting Check (etapas)")
                res["sheeting"] = rodar_sheeting(caso, dest, self.pasta_exe, log)
                self.progresso(f"{ident}: Slope Stability (estabilidade global)")
                modelo = GC.modelo_global(p, caso, der)
                res["modelo_global"] = modelo
                res["global"] = rodar_talude(modelo, dest, self.pasta_exe, log)
                res["status"] = "OK"
            except Exception as e:  # noqa: BLE001
                res["erro"] = f"{type(e).__name__}: {e}"
                res["traceback"] = traceback.format_exc()[-3000:]
            (dest / "resultados.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str),
                                                  encoding="utf-8")
            log(f"    {ident}: {res['status']} em {time.time() - t0:.0f} s")
            if res["status"] != "OK":
                log("    " + res["erro"][:300])
                return [None]
        n = normalizar(res, p)
        n.update({"id": ident, "variante": "", "principal": True})
        return [n]
