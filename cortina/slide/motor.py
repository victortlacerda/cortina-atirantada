"""Motor Slide 6.0: gera os .slim (busca circular e não circular), calcula com o aslidew.exe, lê o .s01,
separa superfícies globais de locais e normaliza o resultado de uma alternativa (usado por fluxo.py).

O caso só fica OK depois de conferir que o .s01 foi gravado depois do cálculo, que o FS foi lido para os
métodos pedidos e que houve superfícies válidas.
"""
from __future__ import annotations

import json
import math
import time
import traceback
from pathlib import Path

from shapely.geometry import LineString

from .. import entrada as E
from . import modelo as MOD
from .registro import Registro

br = E.br
NOMES = {"ordinary/fellenius": "Fellenius", "bishop simplified": "Bishop simplificado",
         "janbu simplified": "Janbu simplificado", "janbu corrected": "Janbu corrigido", "spencer": "Spencer",
         "corp of eng#1": "Corps #1", "corp of eng#2": "Corps #2", "corps of engineers #1": "Corps #1",
         "corps of engineers #2": "Corps #2", "lowe-karafiath": "Lowe-Karafiath",
         "gle/morgenstern-price": "GLE / Morgenstern-Price"}
# Fellenius e Bishop simplificado só equilibram momentos em torno do centro de um círculo: o Slide até
# calcula os dois numa superfície não circular (com um centro arbitrário), mas o resultado não vale.
SO_CIRCULAR = {"ordinary/fellenius", "bishop simplified"}


def metodos_validos(busca, metodos):
    """Tira da busca não circular os métodos que só valem para superfície circular."""
    if busca == "circular":
        return dict(metodos)
    return {k: v for k, v in metodos.items() if k not in SO_CIRCULAR}


CAMPOS_BOLT = ("x1", "y1", "x2", "y2", "exists", "xi", "yi", "F", "Fx", "Fy", "F1", "F2", "F3")


def ler_bolts(s01):
    linhas = s01.replace("\r\n", "\n").split("\n")
    saida, metodo, i = {}, None, 0
    while i < len(linhas):
        ln = linhas[i].strip()
        if ln == "* method" and i + 1 < len(linhas):
            metodo = linhas[i + 1].strip().lower()
            i += 2
            continue
        if ln.startswith("* minimum bolt data") and metodo:
            j, lista = i + 1, []
            while j < len(linhas) and linhas[j].strip() and not linhas[j].startswith("*"):
                lista.append(dict(zip(CAMPOS_BOLT, [float(v) for v in linhas[j].split()])))
                j += 1
            saida[metodo] = lista
            i = j
            continue
        if ln.startswith("* bolt force diagram"):
            break
        i += 1
    return saida


def ler(slim):
    m = MOD.C.membros(slim)
    if ".s01" not in m:
        raise RuntimeError(f"{slim}: sem resultado (.s01). O cálculo não rodou.")
    res = MOD.C.ler_resultado(m[".s01"])
    res["bolts"] = ler_bolts(m[".s01"])
    return res


def _intersecoes(sup, a, b):
    if len(sup) < 2:
        return []
    g = LineString(sup).intersection(LineString([a, b]))
    pts = [g] if g.geom_type == "Point" else list(getattr(g, "geoms", []))
    return sorted([(p.x, p.y) for p in pts if p.geom_type == "Point"], key=lambda q: -q[1])


def classificar(sup, largura):
    """('global' | 'local', motivo): local = lente na face que não chega ao terreno ou fica dentro da estaca."""
    if not sup:
        return "local", "sem superfície"
    xs, ys = [p[0] for p in sup], [p[1] for p in sup]
    if min(xs) < -1e-3:
        return "global", "passa pela frente da cortina (zona passiva)"
    if max(ys) < -0.05:
        return "local", "não chega ao terreno (lente na face)"
    if max(xs) <= largura + 1e-6:
        return "local", "fica dentro da largura da estaca"
    return "global", "atravessa a cortina e sai no terreno atrás dela"


def analisar_metodo(caso, metodo, res):
    sup = []
    for x, y in res["fatias"].get(metodo, []):
        if not sup or math.hypot(x - sup[-1][0], y - sup[-1][1]) > 1e-9:
            sup.append((x, y))
    bolts = res["bolts"].get(metodo, [])
    tir = []
    for k, t in enumerate(caso["tirantes"]):
        cab, ini, fim = MOD.pontos_tirante(t)
        b = bolts[k] if k < len(bolts) else None
        corta = bool(b and b["exists"] >= 0.5)
        xi, yi = (b["xi"], b["yi"]) if corta else (None, None)
        if not corta:
            geo = _intersecoes(sup, cab, fim)
            if geo:
                xi, yi = geo[0]
        d = math.hypot(xi - cab[0], yi - cab[1]) if xi is not None else None
        if d is None:
            sit, fora = "superfície não cruza o tirante", True
        elif d < t["L_livre"] - 1e-6:
            sit, fora = f"corta o trecho livre a {br(d)} m da cabeça", True
        else:
            sit, fora = f"corta o BULBO a {br(d - t['L_livre'])} m do início", False
        F = b["F"] * t["s"] if b else None
        # o Slide (equilíbrio limite) não calcula a DEMANDA do tirante: a força que ele mostra é a mobilizada, igual
        # à capacidade informada (mín. entre Tensile Capacity, Bond Strength · L_b e Plate Capacity). A demanda é a
        # carga de projeto do cálculo manual (T_demanda); T_max fica vazio para não comparar a capacidade com ela mesma.
        tir.append({"nome": t["nome"], "T_max": None, "T_slide": F, "T_demanda": t["T_manual"],
                    "T_manual": t["T_manual"], "T_adm_aco": t["T_adm_aco"],
                    "T_adm_bulbo": t["T_adm_bulbo"], "bulbo_fora": fora, "situacao": sit,
                    "d_corte": round(d, 3) if d is not None else None})
    est = caso["estaca"]
    sup_est = None
    if est["modelo"] == "microestaca" and len(bolts) > len(caso["tirantes"]):
        b = bolts[len(caso["tirantes"])]
        sup_est = {"corta": b["exists"] >= 0.5, "F_estaca": b["F"] * est["sp"], "V": est["V"]}
    classe, motivo = classificar(sup, est["largura"])
    return {"superficie": sup, "classe": classe, "motivo": motivo, "tirantes": tir, "estaca": sup_est}


def rodar_caso(caso, aslide, timeout, pasta):
    """Gera, calcula e lê as duas buscas. Grava modelo_info.json e resultados.json."""
    pasta.mkdir(parents=True, exist_ok=True)
    reg = Registro(caso["id"])
    out = {"id": caso["id"], "caso": caso, "buscas": {}}
    try:
        for busca in MOD.BUSCAS:
            slim = pasta / f"modelo_{busca}.slim"
            MOD.gerar(caso, busca, slim, reg)
            dt = MOD.C.calcular(Path(aslide), slim, timeout)
            res = ler(slim)
            faltam = [m for m in MOD.METODOS_PEDIDOS if m not in res["minimos"]]
            if faltam:
                reg.erro(f"{busca}: FS não lido para {faltam}")
            sem_validas = [m for m, (ok, _) in res["contadores"].items() if ok == 0]
            if sem_validas:
                reg.aviso(f"{busca}: nenhuma superfície válida em {sem_validas}")
            metodos = {}
            for m, v in res["minimos"].items():
                if v["fs"] <= 0 or (busca != "circular" and m in SO_CIRCULAR):
                    continue
                metodos[m] = {"nome": NOMES.get(m, m), "FS": v["fs"], **analisar_metodo(caso, m, res)}
            out["buscas"][busca] = {"segundos": round(dt, 1), "metodos": metodos}
        reg.info["status"] = "OK" if not reg.info["erros"] else "FALHOU"
    except Exception as e:  # noqa: BLE001
        reg.erro(f"{type(e).__name__}: {e}")
        reg.info["traceback"] = traceback.format_exc()[-3000:]
        reg.info["status"] = "FALHOU"
    reg.gravar(pasta)
    out["status"], out["erros"], out["avisos"] = reg.info["status"], reg.info["erros"], reg.info["avisos"]
    (pasta / "resultados.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return out


def governa(out):
    g = None
    for busca, b in out["buscas"].items():
        for chave in MOD.METODOS_RIGOROSOS:
            m = b["metodos"].get(chave)
            if m and m["classe"] == "global" and (g is None or m["FS"] < g["FS"]):
                g = {"busca": busca, "metodo": chave, "FS": m["FS"], "dados": m}
    return g


class MotorSlide:
    nome = "slide"
    rotulo = "Slide"
    descricao_metodo = ("equilíbrio limite (Spencer e GLE/Morgenstern-Price governam; Bishop, Janbu e os demais como "
                        "informação; Fellenius e Bishop simplificado só na busca circular, porque só valem para "
                        "círculo), busca circular (Grid Search + linha de foco) e não circular (Path Search + "
                        "Optimize); tirantes como Grouted Tieback e estaca como Micro Pile ou volume de concreto. "
                        "O Slide não calcula deslocamento: o deslocamento mostrado é o do método da viga sobre apoio elástico.")
    limitacoes = ["Slide: o equilíbrio limite não usa rigidez nem etapas construtivas e não enxerga a protensão.",
                  "Slide: superfícies que não chegam ao terreno atrás da cortina (lentes na face) não governam."]

    def abrir(self, p, log):
        self.aslide = p["slide_aslide"]
        if not str(self.aslide).endswith(".py") and not Path(self.aslide).exists():
            raise RuntimeError(f"Não achei o motor do Slide: {self.aslide} (ajuste na seção 14)")
        log(f"Motor do Slide: {self.aslide}")

    def fechar(self):
        pass

    @staticmethod
    def assinatura(x):
        a, r = x["alt"], x["manual"]
        return (a["s"], a["alfa"], r["D"], tuple((li["z"], li.get("aco", li["n_cord"]), li["L_livre"], li["L_bulbo"], li["qs"])
                                                 for li in r["linhas"]))

    def premissas(self, p, der):
        return [
            ["Programa", "Slide 6.0 pelo aslidew.exe (arquivo .slim gerado pelo programa)", "slide2-automacao"],
            ["Métodos", "9 do Slide 6.0; governa o menor entre Spencer e GLE nas superfícies globais", "equilíbrio de forças e momentos"],
            ["Busca circular", "Grid Search: centros de −1,5H a +1,0H da face, y de 0 a 2H, 20 × 20; linha de foco 0,5 m "
             "abaixo do terreno, de 1,5 m até max(1,5H; 0,8 L_h; 10) m atrás da face", "obriga o círculo a cortar o terreno contido"],
            ["Busca não circular", f"Path Search com Optimize Surfaces; profundidade mínima {br(p['slide_prof_min'])} m", "entrada"],
            ["Estaca", (f"Micro Pile no eixo (x = D/2), resistência ao cisalhamento {br(der['V_estaca'], 1)} kN por estaca, "
                        f"espaçamento {br(p['s_estaca'])} m, força passiva") if p["slide_estaca"] == "microestaca"
             else (f"volume de concreto com o material Infinite Strength do Slide, largura D = {br(p['D_estaca'], 2)} m"
                   if "infinite" in p["slide_estaca"] else
                   f"volume de concreto (Mohr-Coulomb, c = {br(p['slide_concreto_c'], 0)} kPa, "
                   f"φ = {br(p['slide_concreto_phi'], 0)}°, γ = {br(p['gamma_concreto'], 0)} kN/m³) com largura "
                   f"D = {br(p['D_estaca'], 2)} m"), "entrada / seção 3"],
            ["Tirantes", "Grouted Tieback; " + ("força ativa (Method A): tração = T_adm do aço, aderência = π·D·q_s/FS_b"
                                                if p["slide_forca_tirante"] == "ativa" else
                                                "força passiva (Method B): capacidades últimas (tração = FS_aço · T_adm; aderência = π·D·q_s)"),
             "entrada"],
            ["Água", "linha piezométrica; no lado escavado no fundo (se acima), com transição vertical na face", "seção 3"],
            ["Contorno (External Boundary)", ("frente a máx(2H; 15 m), atrás a máx(L_h + H; 3H; 30 m), fundo a "
                                              "H + ficha + máx(H; 6 m) (regra do app)")
             if p["contorno_modo"] != "múltiplos de H" else
             (f"frente a {br(p['contorno_lateral_H'])}·H, atrás a {br(p['contorno_lateral_H'])}·H além do tirante mais "
              f"longo, fundo a {br(p['contorno_fundo_H'])}·H abaixo da ponta da estaca"), "entrada"],
            ["Grelha de centros (Grid)", ("x de −1,5H a 1,0H, y de 0 a 2,0H, 20 × 20 (regra do app)"
                                          if p["slide_grelha_modo"] == "regra do app" else
                                          f"x de {br(p['slide_grelha_x1_H'])}H a {br(p['slide_grelha_x2_H'])}H, y de "
                                          f"{br(p['slide_grelha_y1_H'])}H a {br(p['slide_grelha_y2_H'])}H, "
                                          f"{p['slide_grelha_n']} × {p['slide_grelha_n']}"), "entrada"],
            ["Bulbo cortado", "reprova" if p["slide_exigir_bulbo_fora"] == "sim" else "só aviso", "entrada (GEC-4)"],
            ["q_s pessimista", "roda de novo com o menor q_s da lista (robustez)" if p["slide_qs_pessimista"] == "sim" else "não",
             "entrada"],
        ]

    def rodar(self, item, p, der, pasta, log):
        variantes = [("", False)]
        if p["slide_qs_pessimista"] == "sim" and any(li["qs_pess"] < li["qs"] - 0.5 for li in item["manual"]["linhas"]):
            variantes.append(("_pess", True))
        saida = []
        fs_pess = None
        for suf, pess in reversed(variantes):     # pessimista primeiro, para levar o FS dele à principal
            ident = item["alt"]["id"] + suf
            caso = MOD.montar_caso(p, item, der, ident, pess)
            dest = pasta / ident
            out = None
            try:
                out = json.loads((dest / "resultados.json").read_text(encoding="utf-8"))
                if out.get("status") != "OK":
                    out = None
                else:
                    log(f"    {ident}: já calculado")
            except (OSError, ValueError):
                pass
            if out is None:
                t0 = time.time()
                getattr(self, "progresso", lambda t: None)(f"{ident}: buscas circular e não circular no Slide")
                out = rodar_caso(caso, self.aslide, int(p["slide_timeout"]), dest)
                log(f"    {ident}: {out['status']} em {time.time() - t0:.0f} s")
                if out["status"] != "OK":
                    log("    " + "; ".join(out["erros"])[:300])
                    saida.append(None)
                    continue
            g = governa(out)
            n = {"id": ident, "variante": "q_s pessimista" if pess else "q_s de projeto", "principal": not pess,
                 "FS": g["FS"] if g else None, "motivos": [], "avisos": list(out.get("avisos", []))}
            if not g:
                n["motivos"].append("sem superfície global")
            else:
                n["tirantes"] = g["dados"]["tirantes"]
                n["governa"] = f"{NOMES.get(g['metodo'])}, busca {g['busca'].replace('_', ' ')}"
                for t in n["tirantes"]:
                    if not t["bulbo_fora"]:
                        (n["motivos"] if p["slide_exigir_bulbo_fora"] == "sim" else n["avisos"]).append(
                            f"bulbo {t['nome']} cortado pela superfície")
                est = g["dados"].get("estaca")
                if est and est["corta"] and est["F_estaca"] >= est["V"] * 0.999:
                    n["avisos"].append("estaca com 100% da resistência ao cisalhamento mobilizada")
                n["linhas_memoria"] = [["Superfície que governa", n["governa"], "", g["dados"]["motivo"]]]
                for busca, b in out["buscas"].items():
                    fs = {NOMES.get(m, m): v["FS"] for m, v in metodos_validos(busca, b["metodos"]).items()
                          if v["classe"] == "global"}
                    if fs:
                        n["linhas_memoria"].append([f"FS por método, busca {busca.replace('_', ' ')}",
                                                    "; ".join(f"{k} {br(v, 3)}" for k, v in sorted(fs.items(), key=lambda x: x[1])),
                                                    "", "superfícies globais"])
                passiva = p["slide_forca_tirante"] == "passiva"
                for t in n["tirantes"]:
                    cap = min(t["T_adm_aco"], t["T_adm_bulbo"])
                    n["linhas_memoria"].append([
                        f"Tirante {t['nome']}: demanda (carga de projeto do cálculo manual)", f"{br(t['T_demanda'], 1)} kN",
                        f"≤ {br(cap, 1)} kN (capacidade admissível: menor entre aço e bulbo)",
                        "ok" if t["T_demanda"] <= cap * 1.0001 else "NÃO"])
                    if t.get("T_slide") is not None:
                        n["linhas_memoria"].append([
                            f"Tirante {t['nome']}: força no Slide (Support Force, mobilizada)", f"{br(t['T_slide'], 1)} kN",
                            "capacidade " + ("última (Passive, Method B)" if passiva else "admissível (Active, Method A)"),
                            "não é demanda"])
                    n["linhas_memoria"].append([f"Superfície × tirante {t['nome']}", t["situacao"], "bulbo fora",
                                                "ok" if t["bulbo_fora"] else "NÃO"])
            if pess:
                fs_pess = n["FS"]
            else:
                n["FS_pess"] = fs_pess
                if fs_pess is not None:
                    n["linhas_memoria"] = (n.get("linhas_memoria") or []) + [
                        ["FS com o q_s pessimista", br(fs_pess, 3), f"≥ {br(p['FS_min'])}", "robustez (não reprova)"]]
            saida.append(n)
        return list(reversed(saida))
