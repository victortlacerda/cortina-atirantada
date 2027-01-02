"""Geração e escolha das alternativas de cortina (comum ao PLAXIS e ao Slide).

1. triagem(): todas as combinações das listas "Alternativas a estudar", cada uma dimensionada à mão
   (manual.avaliar). Descarta as que não fecham (bulbo maior que o máximo, ficha maior que a máxima...).
2. deslocamento(): método da viga sobre apoio elástico em cada alternativa que fecha (estimativa de δ e M).
3. selecionar(): fronteira de Pareto custo × robustez; leva ao programa a mais barata, a mais robusta,
   a melhor de cada número de linhas e outras espalhadas na fronteira.
4. corrigir(): versões das reprovadas no programa (ficha e livre maiores, carga corrigida, mais linhas).
5. ranking(): mais econômica, equilibrada e mais conservadora entre as aprovadas.
"""
from __future__ import annotations

import csv
import hashlib
import itertools
import re
import json
import math

from . import manual as M
from . import qs as QS
from . import viga as V
from .entrada import CHAVES_VARIAR


def ident(alt):
    # "aco" só entra no id quando não é cordoalha: os ids das alternativas com cordoalha não mudam
    chaves = [k for k in CHAVES_VARIAR if k != "aco" or alt.get("aco", "cordoalha") != "cordoalha"]
    d = {k: alt.get(k) for k in chaves + ["fator_carga"]}
    if alt.get("fator_linhas"):
        d["fator_linhas"] = alt["fator_linhas"]
    for k in ("zs", "Ll_user", "Lb_user", "D_user"):      # solução própria
        if alt.get(k) is not None:
            d[k] = alt[k]
    txt = json.dumps(d, sort_keys=True)
    pref = "sol" if alt.get("forcar") else "alt"
    return f"{pref}_{int(alt['n_linhas'])}L_{hashlib.md5(txt.encode()).hexdigest()[:6]}"


def descrever(alt, r):
    lin = "; ".join(f"{li['nome']} z={li['z']:.1f} {li.get('aco_curto') or str(li['n_cord']) + 'φ'} "
                    f"Ll={li['L_livre']:.1f} Lb={li['L_bulbo']:.1f}" for li in r["linhas"])
    vt = (("com viga de coroamento (1.ª linha na viga de coroamento), " if r.get("linha_na_viga")
           else "com viga de coroamento (1.ª linha abaixo dela, em longarina), ")
          if alt.get("viga_topo") else "sem viga de coroamento, ")
    vt += "barra, " if alt.get("aco") == "barra" else ""
    return re.sub(r"(\d)\.(\d)", r"\1,\2", vt + f"{int(alt['n_linhas'])} linha(s), s = {alt['s']:.1f} m, α = {alt['alfa']:.0f}°, q_s: {QS.rotulo(alt['qs'])}, "
            f"ficha {r['D']:.1f} m | {lin}")


ESTATISTICA_TRIAGEM = {}


def triagem(perfil, grade, par, log=print):
    vistos, saida, total = set(), [], 0
    descartes, repetidas = {}, 0
    for valores in itertools.product(*[grade[k] for k in CHAVES_VARIAR]):
        alt = dict(zip(CHAVES_VARIAR, valores))
        alt["n_linhas"] = int(alt["n_linhas"])
        alt["cord_extra"] = int(alt["cord_extra"])
        alt["viga_topo"] = int(alt["viga_topo"])
        if par.get("fator_carga_inicial", 1.0) != 1.0:
            alt["fator_carga"] = par["fator_carga_inicial"]
        if alt["n_linhas"] == 1:
            alt["vao"] = 0.0
            if alt["viga_topo"] == 2:       # só a linha da viga: z1 não importa
                alt["z1"] = round(par["h_viga"] / 2, 2)
        if alt["n_linhas"] == 2 and alt["viga_topo"] == 2:
            alt["vao"] = 0.0                # linha da viga + uma linha abaixo: o vão da lista não entra
        chave = tuple(str(alt[k]) for k in CHAVES_VARIAR)
        if chave in vistos:
            repetidas += 1
            continue
        vistos.add(chave)
        total += 1
        M.DESCARTE["motivo"] = None
        r = M.avaliar(perfil, alt, par)
        if r is None:
            mot = M.DESCARTE["motivo"] or "não fecha"
            descartes[mot] = descartes.get(mot, 0) + 1
            continue
        alt["id"] = ident(alt)
        saida.append({"alt": alt, "manual": r})
    ESTATISTICA_TRIAGEM.clear()
    ESTATISTICA_TRIAGEM.update({"total": total, "repetidas": repetidas, "descartes": descartes,
                                "fecham": len(saida), "sem_alerta": sum(1 for x in saida if x["manual"]["ok"]),
                                "listas": {k: list(grade[k]) for k in CHAVES_VARIAR}})
    log(f"Triagem: {total} combinações; {len(saida)} fecham no cálculo manual; "
        f"{sum(1 for x in saida if x['manual']['ok'])} sem alerta de momento.")
    return saida, total


def deslocamento(itens, perfil, par, kh, log=print, limite=4000, avanco=None):
    """Método da método da viga sobre apoio elástico nas alternativas (as mais baratas primeiro, até `limite`).
    avanco(k, n, segundos): chamado a cada 50 alternativas, para o painel de progresso."""
    import time
    cache = {}
    ordem = sorted(itens, key=lambda x: x["manual"]["custo"]["total"])
    n_tot, t0 = min(len(ordem), limite), time.time()
    for k, x in enumerate(ordem):
        if k >= limite:
            break
        if avanco and k % 50 == 0 and k:
            avanco(k, n_tot, time.time() - t0)
        a, r = x["alt"], x["manual"]
        chave = (r["D"], a["s"], a["alfa"], tuple((li["z"], li.get("aco", li["n_cord"]), li["L_livre"], li["protensao"]) for li in r["linhas"]))
        if chave not in cache:
            cache[chave] = V.calcular(perfil, r, a, par, kh)
        w = cache[chave]
        x["viga"] = w
        if w:
            r["M_viga"] = w["M_max_estaca"]
    n = sum(1 for x in itens if x.get("viga"))
    log(f"Deslocamento pelo método da viga sobre apoio elástico: {n} alternativa(s) ({len(cache)} geometrias diferentes).")


def pareto(itens):
    ordem = sorted(itens, key=lambda x: (x["manual"]["custo"]["total"], -x["manual"]["robustez"]))
    front, melhor = [], -1e9
    for x in ordem:
        if x["manual"]["robustez"] > melhor + 1e-9:
            front.append(x)
            melhor = x["manual"]["robustez"]
    return front


def _ok_viga(x, crit_delta):
    w = x.get("viga")
    return w is None or crit_delta is None or w["delta_H_pct"] <= crit_delta * 1.5


def n_pareto(itens, crit_delta=None):
    """Quantos pontos tem a fronteira de Pareto das alternativas que fecham (as que passam no filtro da viga)."""
    ok = [x for x in itens if x["manual"]["ok"] and _ok_viga(x, crit_delta)] or [x for x in itens if x["manual"]["ok"]]
    return len(pareto(ok))


def selecionar(itens, n_max, ja=(), assinatura=None, crit_delta=None):
    """assinatura(x): o que o programa enxerga (alternativas iguais para ele não rodam duas vezes)."""
    ok = [x for x in itens if x["manual"]["ok"] and x["alt"]["id"] not in ja and _ok_viga(x, crit_delta)]
    if not ok:
        ok = [x for x in itens if x["manual"]["ok"] and x["alt"]["id"] not in ja]
    if not ok:
        return []
    assinatura = assinatura or (lambda x: (x["alt"]["n_linhas"], x["manual"]["custo"]["total"], x["manual"]["robustez"]))
    escolhidos = {}
    vistas = {assinatura(x) for x in itens if x["alt"]["id"] in ja}

    def pega(x):
        if not x or x["alt"]["id"] in escolhidos or len(escolhidos) >= n_max:
            return
        sig = assinatura(x)
        if sig in vistas:
            return
        vistas.add(sig)
        escolhidos[x["alt"]["id"]] = x

    front = pareto(ok)
    pega(front[0])
    pega(front[-1])
    # casos comparados (viga de coroamento, aço do tirante): pelo menos uma de cada vai para o programa
    for chave in (lambda x: (x["alt"].get("viga_topo"), bool(x["manual"].get("linha_na_viga"))),
                  lambda x: x["alt"].get("aco", "cordoalha")):
        grupos = sorted({chave(x) for x in ok}, key=str)
        if len(grupos) > 1:
            for g in grupos:
                f_g = pareto([x for x in ok if chave(x) == g])
                if f_g:
                    pega(min(f_g, key=lambda x: x["manual"]["custo"]["total"] / x["manual"]["robustez"]))
    for n in sorted({x["alt"]["n_linhas"] for x in ok}):
        f_n = pareto([x for x in ok if x["alt"]["n_linhas"] == n])
        if f_n:
            pega(f_n[0])
    # pontos da fronteira de Pareto: todos, se couberem; senão, espalhados ao longo dela
    resto = n_max - len(escolhidos)
    if resto >= len(front):
        for x in front:
            pega(x)
    elif resto > 0 and len(front) > 2:
        passo = max(len(front) / (resto + 1), 1)
        for k in range(1, resto + 1):
            pega(front[min(int(round(k * passo)), len(front) - 1)])
    for n in sorted({x["alt"]["n_linhas"] for x in ok}):
        f_n = pareto([x for x in ok if x["alt"]["n_linhas"] == n])
        if f_n:
            pega(min(f_n, key=lambda x: x["manual"]["custo"]["total"] / x["manual"]["robustez"]))
    for x in sorted(ok, key=lambda x: x["manual"]["custo"]["total"]):
        pega(x)
    return list(escolhidos.values())


def corrigir(item, motivos, perfil, par, razao_carga=None, razoes_linhas=None, razao_crit=None, cortes=None):
    """Versões corrigidas de uma alternativa reprovada (para a rodada seguinte). Todo acréscimo é calculado:
    razoes_linhas: força do programa / força manual de cada linha (PLAXIS); cada linha é corrigida com a sua.
    razao_crit: quanto falta no critério que reprovou = maior entre FS_min/FS, δ/δ_máx e recalque/recalque_máx.
      Com ela: fator de carga × r (mais aço e bulbo), bulbo × r, ficha × r, trecho livre × r, todos arredondados
      para cima no passo do comprimento ou da ficha; e uma linha a mais com os vãos redistribuídos.
    cortes: {linha: distância da cabeça até onde a superfície corta o tirante} (Slide), para o bulbo cortado: o
      trecho livre passa a ir até o corte mais max(1,5 m; 0,2·H) (FHWA GEC-4)."""
    alt = item["alt"]
    novas = []
    fl_atual = alt.get("fator_linhas")
    pc, pf = par["passo_comprimento"], par["passo_ficha"]
    linhas = item["manual"]["linhas"]

    def tenta(**mud):
        a = {k: alt[k] for k in CHAVES_VARIAR}
        a["fator_carga"] = alt.get("fator_carga", 1.0)
        if fl_atual:
            a["fator_linhas"] = list(fl_atual)
        a.update(mud)
        r = M.avaliar(perfil, a, par)
        if r is not None:
            a["id"] = ident(a)
            a["origem"] = f"correção de {alt['id']} ({', '.join(motivos)})"
            novas.append({"alt": a, "manual": r})

    def mais_uma_linha(fc_novo):
        """n + 1 linhas, com o vão que divide igualmente a altura abaixo da 1.ª linha livre (vão até o fundo = vão)."""
        n2 = int(alt["n_linhas"]) + 1
        livres = n2 - (1 if int(alt.get("viga_topo", 0)) == 2 else 0)
        vao = math.floor((perfil.H - alt["z1"]) / livres / 0.25) * 0.25
        if n2 <= 6 and vao > 0:
            tenta(fator_carga=fc_novo, fator_linhas=None, n_linhas=n2, vao=vao)

    fc = alt.get("fator_carga", 1.0)
    fl = fl_atual
    if any(m.startswith(("aço", "bulbo")) and "cortado" not in m for m in motivos):
        n = int(alt["n_linhas"])
        if razoes_linhas and len(razoes_linhas) == n:
            # cada linha com a sua força do programa (só sobe: a linha que o programa aliviou fica como está)
            base = fl_atual or [1.0] * n
            fl = [math.ceil(b * max(r or 1.0, 1.0) * 20) / 20 for b, r in zip(base, razoes_linhas)]
        elif razao_carga:
            fc = math.ceil(fc * razao_carga * 20) / 20
    mudou = fc != alt.get("fator_carga", 1.0) or fl != fl_atual
    r = razao_crit if razao_crit and razao_crit > 1 else None
    if r and any(m in motivos for m in ("FS", "deslocamento", "recalque")):
        D = item["manual"]["D"]
        tenta(fator_carga=fc, fator_linhas=fl, folga_ficha=alt["folga_ficha"] + M.arred(D * (r - 1), pf))
        ll = max(li["L_livre"] for li in linhas)
        tenta(fator_carga=fc, fator_linhas=fl, folga_livre=alt["folga_livre"] + M.arred(ll * (r - 1), pc))
        tenta(fator_carga=math.ceil(fc * r * 20) / 20, fator_linhas=fl)
        lb = max(li["L_bulbo"] for li in linhas)
        tenta(fator_carga=fc, fator_linhas=fl, folga_bulbo=alt["folga_bulbo"] + M.arred(lb * (r - 1), pc))
        mais_uma_linha(fc)
    elif mudou:
        tenta(fator_carga=fc, fator_linhas=fl)
    if cortes and any(m.startswith("bulbo") and "cortado" in m for m in motivos):
        folga_gec4 = max(1.5, 0.2 * perfil.H)
        faltas = [d - li["L_livre"] for li in linhas for nome, d in cortes.items()
                  if li.get("nome") == nome and d is not None]
        falta = max(faltas) if faltas else None
        if falta is not None and falta > -folga_gec4:
            tenta(folga_livre=alt["folga_livre"] + M.arred(falta + folga_gec4, pc))
    if ("momento" in motivos or "deslocamento" in motivos):
        mais_uma_linha(max(fc, max(fl or [1.0])))
    return novas


def _aprovadas_distintas(linhas):
    """Aprovadas, uma por geometria (a 'assinatura', quando houver): duas alternativas com a mesma geometria
    (ids diferentes por terem nascido de caminhos diferentes) contam uma vez só, a de maior margem."""
    vistas = {}
    for x in sorted((x for x in linhas if x.get("aprovado")), key=lambda x: (-(x["margem_min"] or 0), x["custo"])):
        vistas.setdefault(x.get("assinatura") or x["id_alt"], x)
    return list(vistas.values())


def _nota(ap):
    c0, c1 = min(x["custo"] for x in ap), max(x["custo"] for x in ap)
    m0, m1 = min(x["margem_min"] or 0 for x in ap), max(x["margem_min"] or 0 for x in ap)

    def nota(x):
        dc = (x["custo"] - c0) / (c1 - c0) if c1 > c0 else 0
        dm = (m1 - (x["margem_min"] or 0)) / (m1 - m0) if m1 > m0 else 0
        return math.hypot(dc, dm)
    return nota


def ranking(linhas):
    """linhas: dicts com id_alt, custo, aprovado, margem_min (e assinatura da geometria). Devolve as três escolhas,
    sempre alternativas DIFERENTES quando há aprovadas suficientes: mais econômica (menor custo), mais conservadora
    (maior margem, fora a econômica) e equilibrada (mais perto do ponto ideal custo × margem, fora as duas)."""
    ap = _aprovadas_distintas(linhas)
    if not ap:
        return {}
    nota = _nota(ap)
    econ = min(ap, key=lambda x: x["custo"])
    out = {"mais_economica": econ}
    resto = [x for x in ap if x is not econ]
    if resto:
        out["mais_conservadora"] = max(resto, key=lambda x: (x["margem_min"] or 0, -x["custo"]))
        resto = [x for x in resto if x is not out["mais_conservadora"]]
    if resto:
        out["equilibrada"] = min(resto, key=nota)
    return out


def ranking_completo(linhas, familia=None, n_extra=3):
    """Ranking para decisão. Além das três escolhas: mais n_extra de cada tipo (as seguintes por custo, por margem e
    por equilíbrio, sem repetir) e a melhor (equilibrada) de cada família comparada (viga, aço), se houver.
    familia: função id_alt -> rótulo da família (ou None)."""
    esc = ranking(linhas)
    ap = _aprovadas_distintas(linhas)
    usados = {v["id_alt"] for v in esc.values()}
    extras = {}
    if ap:
        nota = _nota(ap)
        ordens = {"mais_economica": sorted(ap, key=lambda x: x["custo"]),
                  "mais_conservadora": sorted(ap, key=lambda x: (-(x["margem_min"] or 0), x["custo"])),
                  "equilibrada": sorted(ap, key=nota)}
        for tipo in ("mais_economica", "equilibrada", "mais_conservadora"):
            lst = [x for x in ordens[tipo] if x["id_alt"] not in usados][:n_extra]
            usados |= {x["id_alt"] for x in lst}
            extras[tipo] = [x["id_alt"] for x in lst]
    familias = {}
    if familia:
        rot = {x["id_alt"]: familia(x["id_alt"]) for x in linhas}
        for f in sorted({r for r in rot.values() if r}):
            ap_f = [x for x in ap if rot.get(x["id_alt"]) == f]
            if ap_f:
                familias[f] = {"id": min(ap_f, key=_nota(ap_f))["id_alt"], "aprovada": True}
            else:
                todas = [x for x in linhas if rot.get(x["id_alt"]) == f]
                if todas:
                    familias[f] = {"id": max(todas, key=lambda x: (x["margem_min"] or 0, -x["custo"]))["id_alt"],
                                   "aprovada": False}
    return {k: v["id_alt"] for k, v in esc.items()}, extras, familias


def gravar_csv(caminho, linhas, campos):
    with open(caminho, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=campos, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for x in linhas:
            w.writerow({k: (f"{v:.3f}".replace(".", ",") if isinstance(v, float) else v) for k, v in x.items()})


def linha_triagem(item):
    a, r = item["alt"], item["manual"]
    w = item.get("viga") or {}
    d = {k: a.get(k) for k in CHAVES_VARIAR}
    d.update({"id": a["id"], "fator_carga": a.get("fator_carga", 1.0), "ficha": r["D"], "Dmin": r["Dmin"],
              "M_est": r["M_estaca"], "M_viga": w.get("M_max_estaca"), "u_max_mm": w.get("u_max_mm"),
              "delta_H_pct": w.get("delta_H_pct"), "robustez": r["robustez"], "custo": r["custo"]["total"],
              "alerta": "; ".join(r["motivos"] + M.alertas(r, w)), "descricao": descrever(a, r)})
    return d


CAMPOS_TRIAGEM = ["id"] + CHAVES_VARIAR + ["fator_carga", "ficha", "Dmin", "M_est", "M_viga", "u_max_mm", "delta_H_pct",
                                           "robustez", "custo", "alerta", "descricao"]
