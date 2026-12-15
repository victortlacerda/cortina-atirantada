"""Memória de cálculo passo a passo (HTML, PDF e Word), igual para o PLAXIS e para o Slide.

Ordem: método → dados informados pelo usuário → valores adotados/calculados pelo programa (com a conta) →
tensões e empuxos → triagem → TODAS as alternativas analisadas com FS e deslocamento → passo a passo completo
das três escolhidas (mais econômica, equilibrada, mais conservadora) → custos → limitações.
"""
from __future__ import annotations

import math
import time
from pathlib import Path

from . import documento as DOC
from . import entrada as E
from . import manual as MAN
from . import qs as QS

REFERENCIAS = [
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 5629**: tirantes ancorados no terreno: projeto e execução. "
    "Rio de Janeiro: ABNT, 2018.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 6118**: projeto de estruturas de concreto. Rio de Janeiro: ABNT, 2023.",
    "HACHICH, W. et al. (ed.). **Fundações**: teoria e prática. 2. ed. São Paulo: Pini, 1998.",
    "ORTIGÃO, J. A. R. Ensaios de arrancamento para projeto de solo grampeado. **Solos e Rochas**, São Paulo, v. 20, "
    "n. 1, p. 39-43, 1997.",
    "RANKINE, W. J. M. On the stability of loose earth. **Philosophical Transactions of the Royal Society of London**, "
    "London, v. 147, p. 9-27, 1857.",
    "SCHMITT, P. Méthode empirique d'évaluation du coefficient de réaction du sol vis-à-vis des ouvrages de soutènement "
    "souples. **Revue Française de Géotechnique**, Paris, n. 71, p. 3-10, 1995.",
]
REF_PROGRAMA = {
    "plaxis": ["BENTLEY SYSTEMS. **PLAXIS 2D**: reference manual. Exton: Bentley Systems, 2024."],
    "slide": ["ROCSCIENCE. **Slide**: 2D limit equilibrium slope stability analysis. Version 6.0. Toronto: Rocscience, 2010."],
}
NOMES_ESC = {"melhor_reprovada": "Melhor entre as reprovadas (NÃO aprovada)", "mais_economica": "Mais econômica", "equilibrada": "Equilibrada", "mais_conservadora": "Mais conservadora"}
br = E.br


def _valor_campo(c, v):
    if c["tipo"] == "lista":
        return ", ".join(br(x, 2) if isinstance(x, float) else str(x) for x in v)
    if c["tipo"] == "num":
        return br(v, 3).rstrip("0").rstrip(",") if isinstance(v, float) else str(v)
    return str(v) if v not in (None, "") else "—"


def secao_entradas(doc, p, programa):
    doc.h(1, "2. Dados informados pelo usuário")
    doc.p("Tudo o que está nesta seção foi digitado (ou confirmado) pelo usuário na tela de entrada. Valores em branco "
          "foram completados com o padrão mostrado na tela.")
    for gid, titulo, texto in E.GRUPOS:
        if gid in ("plaxis", "slide") and gid != programa:
            continue
        if gid == "solo":
            doc.h(2, titulo)
            doc.tab(["Camada", "Tipo", "Espessura (m)", "γ (kN/m³)", "γsat (kN/m³)", "c' (kPa)", "φ' (°)", "E (MPa)",
                     "ν", "N_SPT"],
                    [[c["nome"], c["tipo"], br(c["espessura"]), br(c["gamma"], 1), br(c.get("gamma_sat") or c["gamma"], 1),
                      br(c["c"], 1), br(c["phi"], 1), br(c["E"], 1) if c.get("E") else "pelo N", br(c.get("nu") or 0.3),
                      br(c.get("NSPT") or 0, 0)] for c in p["camadas"]],
                    "A última camada continua até o fundo do modelo.")
            continue
        if gid == "sondagem":
            if p.get("sondagem"):
                doc.h(2, titulo)
                doc.tab(["Profundidade (m)", "N_SPT"], [[br(s["prof"]), br(s["N"], 0)] for s in p["sondagem"]])
            continue
        campos = [c for c in E.CAMPOS if c["g"] == gid and c["k"] in p and c["prog"] in ("ambos", programa)]
        if not campos:
            continue
        doc.h(2, titulo)
        doc.tab(["Item", "Valor", "Unidade"], [[c["rot"], _valor_campo(c, p[c["k"]]), c["un"]] for c in campos])


def secao_adotados(doc, adot, motor, p, der):
    doc.h(1, "3. Valores adotados e calculados pelo programa")
    doc.p("Valores que o usuário não digitou: saem das entradas por fórmula (mostrada ao lado) ou são premissas do "
          "programa. Confira cada um.")
    doc.tab(["Item", "Valor", "Unidade", "Como foi obtido"],
            [[a["rot"], br(a["valor"], 3), a["un"], a["conta"]] for a in adot])
    doc.h(2, "Premissas do método manual (pré-dimensionamento)")
    doc.lista([
        "Empuxo ativo de Rankine com coesão: σ'a = Ka (q + σ'v) − 2 c' √Ka ≥ 0; peso submerso abaixo do NA.",
        f"Diagrama aparente retangular (Terzaghi e Peck; FHWA GEC-4): p_a = (fator · P'a + P_w) / H, fator = {br(p['fator_aparente'])}.",
        "Carga horizontal de cada linha pela área de influência no diagrama aparente: do meio do vão de cima ao meio do "
        "vão de baixo (a 1.ª linha começa no topo; a última vai até o meio do trecho até o fundo).",
        "Com uma linha só, a carga vem do equilíbrio horizontal do apoio livre (empuxo ativo até a ponta menos o passivo / FS).",
        f"Ficha pelo apoio livre em torno da última linha, passivo de Rankine dividido por FS = {br(p['FS_passivo'])}.",
        "Trecho livre: o bulbo começa além da cunha ativa (plano a 45° + φ'/2 a partir do pé da escavação) mais a folga "
        f"max({br(p['folga_cunha_abs'])} m; {br(p['folga_cunha_H'])} · H), e nunca menos que o livre mínimo.",
        "Bulbo: π · D · L_b · q_s / FS_b ≥ T (NBR 5629), q_s médio ao longo do bulbo pelo método da alternativa.",
        "Aço: n cordoalhas · T_adm ≥ T; T = T_h · s / cos α (força no eixo do tirante).",
        "Deslocamento e momento: viga sobre apoio elástico-plástico (Schmitt, 1995), situação final, sem sequência construtiva.",
    ])
    if motor:
        doc.h(2, f"Premissas do modelo no {motor.rotulo}")
        doc.tab(["Item", "Valor adotado", "Origem"], motor.premissas(p, der))


def secao_tensoes(doc, perfil, p):
    doc.h(1, "4. Tensões e empuxos atrás da cortina")
    zs = sorted({0.0, p["H"]} | {c["z_base"] for c in perfil.camadas[:-1] if c["z_base"] < p["H"] + p["ficha_max"]}
                | ({p["zw"]} if p["zw"] < p["H"] + p["ficha_max"] else set()))
    linhas = []
    for z in zs:
        for lado, zz in (("topo", z + 1e-6), ("base", z - 1e-6)):
            if zz < 0:
                continue
            m = perfil.mat(zz)
            ka, kp = perfil.K(m["phi"])
            sv = perfil.sv(z)
            sa = max(ka * sv - 2 * m["c"] * math.sqrt(ka), 0)
            linhas.append([br(z), m["nome"], br(ka, 3), br(sv, 1), br(sa, 1), br(perfil.u_atras(z), 1)])
    # sem repetidos
    vistos, tab = set(), []
    for l in linhas:
        if tuple(l) not in vistos:
            vistos.add(tuple(l))
            tab.append(l)
    doc.tab(["z (m)", "camada", "Ka", "σ'v (kPa)", "σ'a (kPa)", "u atrás (kPa)"], tab,
            "σ'v inclui a sobrecarga q. Em cada interface aparecem os dois valores (camada de cima e de baixo).")
    zs_, sa_, _, uw_ = perfil.tabela(p["H"])
    Pa = MAN._integra(zs_, lambda i: sa_[i], 0, p["H"])
    Pw = MAN._integra(zs_, lambda i: uw_[i], 0, p["H"])
    pap = (p["fator_aparente"] * Pa + Pw) / p["H"]
    doc.p(f"Resultante do empuxo ativo efetivo de 0 a H: P'a = ∫σ'a dz = **{br(Pa, 1)} kN/m**. "
          f"Empuxo d'água líquido de 0 a H: P_w = **{br(Pw, 1)} kN/m**.")
    doc.p(f"Diagrama aparente: p_a = ({br(p['fator_aparente'])} · {br(Pa, 1)} + {br(Pw, 1)}) / {br(p['H'])} = **{br(pap, 2)} kPa**.")


def tabela_analisadas(doc, analisadas, por_id, p, motor):
    doc.h(1, f"6. Alternativas calculadas no {motor.rotulo if motor else 'programa'}: fator de segurança e deslocamento")
    if not analisadas:
        doc.p("Nenhuma alternativa foi levada ao programa (só triagem). O deslocamento abaixo é a estimativa da viga sobre "
              "apoio elástico; o fator de segurança global sai do PLAXIS ou do Slide.")
        return
    doc.p(f"Critérios: FS ≥ {br(p['FS_min'])}; δ/H ≤ {br(p['delta_H_max_pct'])} %; recalque ≤ {br(p['recalque_max_mm'], 0)} mm "
          f"(PLAXIS); momento ≤ M_Rd = {br(p['M_Rd'], 0)} kN·m por estaca; força nos tirantes ≤ T_adm do aço e do bulbo.")
    rows = []
    for h in analisadas:
        v = h["v"]
        rows.append([h["id"], h.get("variante") or "", br(h["custo"], 0), br(v["FS"], 3),
                     br(v["u_max_mm"], 1), br(v["delta_H_pct"], 3), "PLAXIS" if v["delta_fonte"] == "programa" else "viga",
                     br(v["M_max"], 0), "aprovada" if v["aprovado"] else "reprovada: " + ", ".join(v["motivos"])])
    doc.tab(["Caso", "Variante", "Custo (R$/m)", "FS", "δ máx (mm)", "δ/H (%)", "δ por", "M (kN·m/estaca)", "Situação"], rows)
    doc.h(2, "Descrição das alternativas")
    vistos = []
    for h in analisadas:
        if h["id_alt"] not in vistos:
            vistos.append(h["id_alt"])
    doc.lista([f"**{i}**: {(por_id.get(i) or {}).get('descricao', '')}"
               + (f" ({por_id[i]['alt']['origem']})" if por_id.get(i, {}).get("alt", {}).get("origem") else "") for i in vistos])


def figuras_caso(pasta, programa, h, p, log=print):
    """Prints e desenhos do programa para um caso calculado (pasta casos/<id>)."""
    from . import figuras_programa as FP
    if not pasta or not h.get("id"):
        return []
    d = Path(pasta) / "casos" / h["id"]
    if not d.exists():
        return []
    try:
        if programa == "slide":
            if p.get("slide_capturar_tela", "não") == "sim" and h.get("principal", True):
                capturar_telas_slide(d, p, log)
            return FP.slide(d)
        if programa == "plaxis":
            return FP.plaxis(d)
    except Exception as e:  # noqa: BLE001
        log(f"  figuras do caso {h['id']} falharam: {type(e).__name__}: {e}")
    return []


def capturar_telas_slide(d, p, log=print):
    """Abre cada .slim calculado no SlideInterpret e guarda o print em <caso>/figuras (só uma vez por caso)."""
    import json
    from . import figuras_programa as FP
    arq_res = d / "resultados.json"
    try:
        res = json.loads(arq_res.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    prints = res.get("prints") or []
    feitos = {x["arquivo"] for x in prints}
    slide_exe = Path(p.get("slide_exe") or FP.Path(p.get("slide_aslide", "")).parent / "Slide.exe")
    exe = FP.interpret_slide(slide_exe)
    telas = [(slide_exe, "nao_circular", "modelo", "Tela do Slide com o modelo (geometria, materiais, estaca, tirantes e NA)")]
    for busca, rot in (("circular", "busca circular"), ("nao_circular", "busca não circular")):
        telas.append((exe, busca, f"resultado_{busca}", f"Tela do SlideInterpret com o resultado da {rot} "
                                                       "(método de Spencer: superfície crítica e mapa de FS)"))
    for exe_, busca, nome, leg in telas:
        slim = d / f"modelo_{busca}.slim"
        alvo = d / "figuras" / f"slide_tela_{nome}.png"
        if not slim.exists() or str(alvo) in feitos:
            continue
        log(f"  print do Slide: {d.name}, {nome.replace('_', ' ')}")
        if FP.capturar_slide(slim, alvo, exe_, log=log, metodo=None if nome == "modelo" else "Spencer"):
            prints.append({"arquivo": str(alvo), "legenda": leg})
    res["prints"] = prints
    arq_res.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def passo_a_passo(doc, num, titulo, item, p, par, perfil, res_prog, figs, pasta=None, programa="", log=print):
    alt, r = item["alt"], item["manual"]
    w = item.get("viga") or {}
    doc.h(1, f"{num}. {titulo}: {alt['id']}")
    doc.p(item["descricao"])
    H = r["H"]
    doc.h(2, f"{num}.1 Geometria")
    doc.tab(["Tirante", "z (m)", "α (°)", "s (m)", "Cordoalhas", "L livre (m)", "L bulbo (m)", "L total (m)", "Protensão (kN)"],
            [[li["nome"], br(li["z"]), br(alt["alfa"], 0), br(alt["s"]), li["n_cord"], br(li["L_livre"], 1),
              br(li["L_bulbo"], 1), br(li["L_livre"] + li["L_bulbo"], 1), br(li["protensao"], 0)] for li in r["linhas"]])
    doc.p(f"Estaca: D = {br(p['D_estaca'])} m a cada {br(p['s_estaca'])} m, comprimento H + ficha = {br(H)} + {br(r['D'])} = "
          f"**{br(H + r['D'])} m**. " + ("Com viga de coroamento " + f"{br(p['b_viga'])} × {br(p['h_viga'])} m"
                                         + (" e a 1.ª linha ancorada nela." if r.get("linha_na_viga")
                                            else " e a 1.ª linha abaixo dela, em longarina própria.")
                                         if alt.get("viga_topo") else "Sem viga de coroamento."))
    if alt.get("viga_topo"):
        kv = par.get("k_viga") or 0.0
        modo = par.get("viga_apoio", "nao")
        if modo == "fixo":
            doc.p("Viga como **apoio fixo no topo**: o topo não se desloca na horizontal (viga sobre apoio elástico com "
                  "mola de 10⁹ kN/m/m; no PLAXIS, âncora de ponta fixa muito rígida)." +
                  (f" No cálculo manual, o topo recebe a carga de 0 a z1/2: R = p_a · z1 / 2 = **{br(r['R_viga_topo'], 1)} kN/m**, "
                   "e o trecho acima da 1.ª linha passa a ser vão (p·z1²/8) em vez de balanço." if r.get("topo_fixo") else
                   " Com a 1.ª linha na própria viga, o cálculo manual deixa toda a carga nos tirantes (a favor da segurança)."))
        elif modo == "mola" and kv > 0:
            doc.p(f"Viga como **mola horizontal no topo**, k = {br(kv, 0)} kN/m por metro de cortina "
                  "(conta na seção de valores adotados). Entra na viga sobre apoio "
                  "elástico e no PLAXIS; o cálculo manual ignora a mola (a favor da segurança).")
        else:
            doc.p("A viga **não** foi considerada como apoio no topo (opção do usuário): o cálculo é por metro de cortina e "
                  "a viga só entra no custo.")
    doc.h(2, f"{num}.2 Carga em cada linha")
    if len(r["linhas"]) == 1:
        doc.p(f"Uma linha: equilíbrio horizontal do apoio livre, T_h = ∫(σ'a + u) dz (0 a H + D_min) − ∫σ'p/FS dz (H a H + D_min) "
              f"= **{br(r['T_1linha'], 1)} kN/m**.")
    else:
        doc.p(f"Diagrama aparente p_a = {br(r['p_aparente'], 2)} kPa. Cada linha recebe p_a vezes a altura de influência.")
    rows = []
    for li in r["linhas"]:
        a = math.radians(alt["alfa"])
        rows.append([li["nome"], f"{br(li['trecho'][0])} a {br(li['trecho'][1])}", br(li["trecho"][1] - li["trecho"][0]),
                     br(li["Th_kN_m"], 1), f"{br(li['Th_kN_m'], 1)} · {br(alt['s'])} / cos {br(alt['alfa'], 0)}° = {br(li['T'], 1)}"])
    doc.tab(["Linha", "Influência (m)", "Altura (m)", "T_h (kN/m)", "T = T_h · s / cos α (kN)"], rows,
            "Fator de carga " + br(alt.get("fator_carga", 1.0)) + (" (corrigido pelo resultado do programa)"
                                                                     if alt.get("fator_carga", 1.0) != 1.0 else ""))
    doc.h(2, f"{num}.3 Aço")
    doc.tab(["Linha", "T (kN)", "n mínimo = T / T_adm", "Cordoalhas adotadas", "T_adm aço (kN)", "T_adm / T"],
            [[li["nome"], br(li["T"], 1), br(li["T"] / par["T_adm_cordoalha"], 2), li["n_cord"], br(li["T_adm_aco"], 1),
              br(li["T_adm_aco"] / li["T"], 2)] for li in r["linhas"]],
            f"T_adm por cordoalha = {br(par['T_adm_cordoalha'], 1)} kN; mínimo {p['cord_min']} cordoalhas; "
            f"{alt['cord_extra']} cordoalha(s) extra.")
    doc.h(2, f"{num}.4 Trecho livre")
    doc.p(f"φ' médio de 0 a H = {br(r['phi_medio'], 1)}°; a cunha ativa parte do pé da escavação com θ = 45° + φ'/2 = "
          f"{br(r['theta'], 1)}°. Distância da cabeça até a cunha, ao longo do tirante: "
          f"L_c = (H − z) / (cos α · tan θ + sen α).")
    doc.tab(["Linha", "L_c (m)", "Folga (m)", "Mínimo (m)", "Folga da alternativa (m)", "L livre adotado (m)"],
            [[li["nome"], br(li["L_cunha"]), br(li["folga_cunha"]), br(li["L_livre_min"]), br(alt["folga_livre"], 1),
              br(li["L_livre"], 1)] for li in r["linhas"]],
            f"Mínimo = max(L_c + folga; {br(p['livre_min'])} m), arredondado para cima a cada {br(p['passo_comprimento'])} m.")
    doc.h(2, f"{num}.5 Bulbo")
    doc.p(f"Método de q_s: {QS.rotulo(alt['qs'])}. q_s é a média de 10 pontos ao longo do bulbo; a tabela mostra o ponto médio.")
    rows = []
    for li in r["linhas"]:
        d = li["qs_det"]
        Lb_nec = li["T"] * p["FS_bulbo"] / (math.pi * p["D_bulbo"] * li["qs"])
        rows.append([li["nome"], br(d["z_medio"]), d["solo"], br(d["N"], 1), br(d["sv"], 0), br(d["sr"], 0),
                     f"{br(d['q_ortigao'], 0)} / {br(d['q_falconi'], 0)} / {br(d['q_costa'], 0)}", br(li["qs"], 1),
                     br(Lb_nec, 2), br(li["L_bulbo"], 1), br(li["T_adm_bulbo"], 1)])
    doc.tab(["Linha", "z médio (m)", "Solo", "N_SPT", "σ'v (kPa)", "σ'r (kPa)", "Ortigão / Falconi / Costa Nunes (kPa)",
             "q_s adotado (kPa)", "L_b necessário (m)", "L_b adotado (m)", "T_adm bulbo (kN)"], rows,
            f"L_b = T · FS_b / (π · D · q_s), FS_b = {br(p['FS_bulbo'])}, D = {br(p['D_bulbo'])} m, mínimo {br(p['bulbo_min'])} m; "
            f"T_adm bulbo = π · D · L_b · q_s / FS_b.")
    doc.h(2, f"{num}.6 Ficha")
    doc.p(f"Apoio livre em torno da última linha (z_n = {br(r['linhas'][-1]['z'])} m): a ficha mínima é a menor D em que o "
          f"momento do passivo / {br(p['FS_passivo'])} iguala o do ativo + água. Com D_min = **{br(r['Dmin'])} m**: "
          f"M_ativo = {br(r['Ma_ficha'], 1)} e M_passivo/FS = {br(r['Mp_ficha'], 1)} kN·m/m.")
    doc.p(f"Ficha adotada = arredondar(max(D_min; {br(p['ficha_min'])}) + folga {br(alt['folga_ficha'], 1)}) = **{br(r['D'])} m**.")
    doc.h(2, f"{num}.7 Momento, deslocamento e forças pela viga sobre apoio elástico")
    doc.p(f"Estimativa manual do momento (comparação): balanço acima da 1.ª linha {br(r['M_bal'], 1)}, vão p·L²/10 "
          f"{br(r['M_vao'], 1)}, trecho abaixo da última linha {br(r['M_inf'], 1)} kN·m/m → {br(r['M_est'], 1)} kN·m/m = "
          f"**{br(r['M_estaca'], 1)} kN·m por estaca**.")
    if w:
        doc.p(f"Viga sobre apoio elástico: deslocamento máximo **{br(w['u_max_mm'], 1)} mm** a {br(w['z_u_max'])} m "
              f"(δ/H = {br(w['delta_H_pct'], 3)} %), no topo {br(w['u_topo_mm'], 1)} mm; momento máximo "
              f"{br(w['M_max_m'], 1)} kN·m/m = **{br(w['M_max_estaca'], 1)} kN·m por estaca**. "
              + ("Convergiu" if w["convergiu"] else "NÃO convergiu") + f" em {w['iteracoes']} iterações."
              + (f" Reação da viga no topo: **{br(w['reacao_viga_kN_m'], 1)} kN/m** (k = {br(w['k_viga'], 0)} kN/m/m)."
                 if w.get("k_viga") else ""))
        doc.tab(["Tirante", "Protensão (kN)", "Força final pela viga (kN)", "T_adm (kN)"],
                [[li["nome"], br(li["protensao"], 0), br(w["forcas_tirantes"].get(li["nome"]), 1),
                  br(min(li["T_adm_aco"], li["T_adm_bulbo"]), 1)] for li in r["linhas"]])
    doc.h(2, f"{num}.8 Resultado do programa e verificações")
    if not res_prog:
        doc.p("Esta alternativa não foi calculada no programa (só triagem).")
    for h in res_prog:
        v, res = h["v"], h["res"]
        doc.p(f"**{h['id']}** ({h.get('variante') or 'principal'}):")
        linhas = [["Fator de segurança global", br(v["FS"], 3), f"≥ {br(p['FS_min'])}",
                   "ok" if v["FS"] and v["FS"] >= p["FS_min"] else "NÃO"],
                  ["Deslocamento horizontal máximo", f"{br(v['u_max_mm'], 1)} mm ({br(v['delta_H_pct'], 3)} % de H; {v['delta_fonte']})",
                   f"≤ {br(p['delta_H_max_pct'])} %", "ok" if "deslocamento" not in v["motivos"] else "NÃO"],
                  ["Momento na estaca", f"{br(v['M_max'], 0)} kN·m ({v['M_fonte']})",
                   f"≤ {br(p['M_Rd'], 0)}" if p["M_Rd"] else "não verificado", "ok" if "momento" not in v["motivos"] else "NÃO"]]
        if v.get("recalque_mm") is not None:
            linhas.append(["Recalque atrás da cortina", f"{br(v['recalque_mm'], 1)} mm", f"≤ {br(p['recalque_max_mm'], 0)} mm",
                           "ok" if "recalque" not in v["motivos"] else "NÃO"])
        for t in v["tirantes"]:
            if t.get("T_max") is not None:
                linhas.append([f"Força no tirante {t['nome']}", f"{br(t['T_max'], 1)} kN",
                               f"≤ {br(min(t['T_adm_aco'], t['T_adm_bulbo']), 1)} kN",
                               "ok" if t["T_max"] <= min(t["T_adm_aco"], t["T_adm_bulbo"]) * 1.0001 else "NÃO"])
        for extra in res.get("linhas_memoria") or []:
            linhas.append(extra)
        doc.tab(["Verificação", "Valor", "Limite", "Situação"], linhas)
        for a in v.get("avisos") or []:
            doc.p("Aviso: " + a)
        fp = figuras_caso(pasta, programa, h, p, log)
        if fp:
            doc.p(f"Modelo, fases e resultados do caso {h['id']} no {'PLAXIS 2D' if programa == 'plaxis' else 'Slide'}:")
            for arq, leg, fonte in fp:
                doc.img(arq, leg, fonte)
    doc.h(2, f"{num}.9 Custo por metro de cortina")
    comp = MAN.composicao(r, alt["s"], par)
    doc.tab(["Item", "Quantidade", "Unidade", "Preço (R$)", "Subtotal (R$/m)"],
            [[c[0], br(c[1], 2), c[2], br(c[3], 2), br(c[4], 2)] for c in comp] +
            [["**Total**", "", "", "", f"**{br(sum(c[4] for c in comp), 2)}**"]])
    doc.h(2, f"{num}.10 Croquis")
    for arq, leg in figs or []:
        doc.img(arq, leg, "elaborada pelo programa (croqui em escala)")


def gerar(p, adot, der, par, perfil, itens, total, analisadas, esc, por_id, figs, motor, pasta, so_triagem, log=print):
    programa = motor.nome if motor else p.get("programa", "")
    rot = motor.rotulo if motor else "programa"
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
             "novembro", "dezembro"]
    t = time.localtime()
    doc = DOC.Documento(f"Memória de cálculo: {p['nome']}",
                        f"Cortina atirantada, {rot}",
                        meta={"empresa": p.get("empresa") or "", "autor": p.get("responsavel") or "",
                              "obra": p.get("obra") or "", "local": p.get("cidade") or "",
                              "data": f"{meses[t.tm_mon - 1]} de {t.tm_year}",
                              "natureza": f"Memória de cálculo de cortina de estacas atirantada: dimensionamento, "
                                          f"verificação no {rot} e escolha da alternativa. Gerada em "
                                          f"{time.strftime('%d/%m/%Y %H:%M')}."})
    doc.h(1, "1. Objetivo e método")
    doc.p(f"Estudar alternativas de cortina de estacas atirantada para escavação de H = {br(p['H'])} m e escolher a mais "
          f"econômica, a equilibrada e a mais conservadora entre as aprovadas. Combinações estudadas: **{total}**; "
          f"fecham no cálculo manual: **{len(itens)}**; calculadas no {rot}: **{len({h['id_alt'] for h in analisadas})}**.")
    doc.lista(["Triagem: cada combinação das listas da seção 11 é dimensionada à mão (seção 3).",
               "Deslocamento e momento estimados em toda alternativa pela viga sobre apoio elástico.",
               "Seleção: fronteira de Pareto custo × robustez; as escolhidas vão para o programa.",
               f"{rot}: " + (motor.descricao_metodo if motor else "não usado nesta rodada (só triagem)."),
               "As reprovadas voltam corrigidas na rodada seguinte (ficha, trecho livre, carga ou mais linhas).",
               "Ranking entre as aprovadas: mais econômica (menor custo), mais conservadora (maior margem sobre os "
               "critérios) e equilibrada (mais perto do ponto ideal custo × margem)."])
    if p.get("obs"):
        doc.p("Observações do usuário: " + p["obs"])
    secao_entradas(doc, p, programa)
    secao_adotados(doc, adot, motor, p, der)
    secao_tensoes(doc, perfil, p)
    doc.h(1, "5. Triagem")
    from .alternativas import pareto
    front = pareto([x for x in itens if x["manual"]["ok"]])
    doc.p(f"{len(itens)} alternativas fecham. Fronteira de Pareto custo × robustez com {len(front)} alternativas "
          "(robustez = menor margem entre tirantes com o q_s pessimista, ficha e momento, mais um bônus pelas folgas):")
    doc.tab(["Alternativa", "Custo (R$/m)", "Robustez", "δ viga (mm)", "δ/H (%)", "Descrição"],
            [[x["alt"]["id"], br(x["manual"]["custo"]["total"], 0), br(x["manual"]["robustez"], 2),
              br((x.get("viga") or {}).get("u_max_mm"), 1), br((x.get("viga") or {}).get("delta_H_pct"), 3),
              x["descricao"]] for x in front[:25]])
    def familia(x):
        if not x["alt"].get("viga_topo"):
            return "sem viga"
        return "com viga, 1.ª linha na viga" if x["manual"].get("linha_na_viga") else "com viga, 1.ª linha abaixo (longarina)"
    fams = sorted({familia(x) for x in itens})
    if len(fams) > 1:
        doc.h(2, "Viga de coroamento e posição da 1.ª linha")
        doc.p("Menor custo de cada família, por número de linhas. 'Com viga, 1.ª linha na viga': a viga faz o papel "
              "da longarina da 1.ª linha. 'Com viga, 1.ª linha abaixo': a viga existe e a 1.ª linha tem longarina "
              "própria abaixo dela. 'Sem viga': não paga a viga. O cálculo não dá ganho estrutural à viga.")
        rows = []
        for f in fams:
            for n in sorted({x["alt"]["n_linhas"] for x in itens}):
                xs = [x for x in itens if familia(x) == f and x["alt"]["n_linhas"] == n]
                if xs:
                    b = min(xs, key=lambda x: x["manual"]["custo"]["total"])
                    rows.append([f, n, len(xs), br(b["manual"]["custo"]["total"], 0),
                                 br((b.get("viga") or {}).get("u_max_mm"), 1), b["alt"]["id"]])
        doc.tab(["Topo", "Linhas", "Alternativas", "Menor custo (R$/m)", "δ viga (mm)", "Mais barata"], rows)
    tabela_analisadas(doc, analisadas, por_id, p, motor)
    num = 7
    if not esc or "melhor_reprovada" in esc:
        doc.h(1, f"{num}. Nenhuma alternativa aprovada")
        doc.p("Nenhuma alternativa passou em todos os critérios. Veja os motivos na seção 6 e amplie as listas "
              "(mais linhas, espaçamento menor, ficha maior) ou revise os critérios."
              + (" A seção seguinte mostra, para referência, o passo a passo da reprovada com maior margem."
                 if esc else ""))
        num += 1
    mostradas = {}
    for chave in ("mais_economica", "equilibrada", "mais_conservadora", "melhor_reprovada"):
        if chave not in esc or esc[chave] not in por_id:
            continue
        if esc[chave] in mostradas:
            doc.h(1, f"{num}. {NOMES_ESC[chave]}: {esc[chave]}")
            doc.p(f"É a mesma alternativa da seção {mostradas[esc[chave]]} ({esc[chave]}); o passo a passo está lá.")
            num += 1
            continue
        mostradas[esc[chave]] = num
        item = por_id[esc[chave]]
        res_prog = [h for h in analisadas if h["id_alt"] == esc[chave]]
        passo_a_passo(doc, num, NOMES_ESC[chave], item, p, par, perfil, res_prog, figs.get(chave), pasta, programa, log)
        num += 1
    doc.h(1, f"{num}. Limitações")
    doc.lista(["Os parâmetros do solo e os preços são do usuário; a memória mostra de onde saiu cada número adotado.",
               "A viga sobre apoio elástico analisa só a situação final; serve para comparar alternativas e para dar a "
               "ordem de grandeza do deslocamento quando o programa não o calcula (Slide).",
               "O cálculo manual supõe camadas e NA horizontais e terreno horizontal dos dois lados.",
               "Itens do PLAXIS marcados [não testado] no código registram em modelo_info.json a grafia da API usada: "
               "confira o modelo salvo (.p2dx) na primeira rodada."] + (motor.limitacoes if motor else []))
    doc.referencias(REFERENCIAS + (REF_PROGRAMA.get(programa, [])))
    pm = pasta / "memoria"
    pm.mkdir(parents=True, exist_ok=True)
    html = DOC.para_html(doc, pm / "memoria_de_calculo.html")
    arqs = {"html": html, "triagem": pasta / "triagem.csv"}
    try:
        tex = DOC.para_latex(doc, pm / "tex", "memoria_de_calculo")
        pdf, _ = DOC.para_pdf(tex, html, log)
        if pdf:
            destino = pm / "memoria_de_calculo.pdf"
            Path(pdf).replace(destino)
            arqs["pdf"] = destino
    except Exception as e:  # noqa: BLE001
        log(f"  PDF falhou: {e}")
    try:
        dx = DOC.para_docx(doc, pm / "memoria_de_calculo.docx", log)
        if dx:
            arqs["docx"] = dx
    except Exception as e:  # noqa: BLE001
        log(f"  Word falhou: {e}")
    return arqs
