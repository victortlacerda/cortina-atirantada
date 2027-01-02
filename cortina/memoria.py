"""Memória de cálculo passo a passo (HTML, PDF e Word), igual para o PLAXIS e para o Slide.

Ordem: método → dados informados pelo usuário → valores adotados/calculados pelo programa (com a conta) →
tensões e empuxos → triagem → TODAS as alternativas analisadas com FS e deslocamento → passo a passo completo
das três escolhidas (mais econômica, equilibrada, mais conservadora) → custos → limitações.
"""
from __future__ import annotations

import math
import re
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
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 7483**: cordoalhas de aço para estruturas de concreto protendido: "
    "especificação. Rio de Janeiro: ABNT, 2021.",
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 11682**: estabilidade de encostas. Rio de Janeiro: ABNT, 2009.",
    "JÁKY, J. A nyugalmi nyomás tényezője [O coeficiente de empuxo em repouso]. **Magyar Mérnök- és Építész-Egylet "
    "Közlönye**, Budapest, p. 355-358, 1944.",
    "SABATINI, P. J.; PASS, D. G.; BACHUS, R. C. **Ground anchors and anchored systems**. Washington, DC: Federal "
    "Highway Administration, 1999. (Geotechnical Engineering Circular No. 4, FHWA-IF-99-015).",
    "TEIXEIRA, A. H.; GODOY, N. S. Análise, projeto e execução de fundações rasas. In: HACHICH, W. et al. (ed.). "
    "**Fundações**: teoria e prática. 2. ed. São Paulo: Pini, 1998.",
    "TERZAGHI, K.; PECK, R. B.; MESRI, G. **Soil mechanics in engineering practice**. 3. ed. New York: John Wiley & "
    "Sons, 1996.",
    "HACHICH, W. et al. (ed.). **Fundações**: teoria e prática. 2. ed. São Paulo: Pini, 1998.",
    "ORTIGÃO, J. A. R. Ensaios de arrancamento para projeto de solo grampeado. **Solos e Rochas**, São Paulo, v. 20, "
    "n. 1, p. 39-43, 1997.",
    "RANKINE, W. J. M. On the stability of loose earth. **Philosophical Transactions of the Royal Society of London**, "
    "London, v. 147, p. 9-27, 1857.",
    "SCHMITT, P. Méthode empirique d'évaluation du coefficient de réaction du sol vis-à-vis des ouvrages de soutènement "
    "souples. **Revue Française de Géotechnique**, Paris, n. 71, p. 3-10, 1995.",
]
REF_PROGRAMA = {
    "plaxis": ["BENTLEY SYSTEMS. **PLAXIS 2D**: reference manual. Exton: Bentley Systems, 2024.",
               "BOLTON, M. D. The strength and dilatancy of sands. **Géotechnique**, v. 36, n. 1, p. 65-78, 1986."],
    "slide": ["ROCSCIENCE. **Slide**: 2D limit equilibrium slope stability analysis. Version 6.0. Toronto: Rocscience, 2010."],
}
NOMES_ESC = {"solucao": "Solução própria (montada pelo usuário)", "melhor_reprovada": "Melhor entre as reprovadas (NÃO aprovada)", "mais_economica": "Mais econômica", "equilibrada": "Equilibrada", "mais_conservadora": "Mais conservadora"}
br = E.br


def L(x, n=2):
    """Número para dentro de uma equação LaTeX (vírgula decimal sem espaço)."""
    return br(x, n).replace(".", "{.}").replace(",", "{,}")


def _valor_campo(c, v):
    if c["tipo"] == "lista":
        return ", ".join(br(x, 2) if isinstance(x, float) else str(x) for x in v)
    if c["tipo"] == "num":
        return br(v, 3).rstrip("0").rstrip(",") if isinstance(v, float) else str(v)
    if c.get("rotulos") and v in c["rotulos"]:
        return c["rotulos"][v]
    return str(v) if v not in (None, "") else "—"


def secao_entradas(doc, p, programa):
    doc.h(1, "2. Dados informados pelo usuário")
    doc.p("Tudo o que está nesta seção foi digitado (ou confirmado) pelo usuário na tela de entrada. Nenhum campo "
          "fica em branco: campo vazio é erro e o cálculo não roda.")
    n = 0

    def sub(titulo):
        nonlocal n
        n += 1
        t = titulo.split(". ", 1)[1] if titulo[:1].isdigit() else titulo
        doc.h(2, f"2.{n} {t}")
    for gid, titulo, texto in E.GRUPOS:
        if gid in ("plaxis", "slide") and gid != programa:
            continue
        if gid == "solo":
            sub(titulo)
            doc.tab(["Camada", "Tipo", "Espessura (m)", "γ (kN/m³)", "γsat (kN/m³)", "c' (kPa)", "φ' (°)", "E (MPa)",
                     "ν", "N_SPT"],
                    [[c["nome"], c["tipo"], br(c["espessura"]), br(c["gamma"], 1), br(c.get("gamma_sat") or c["gamma"], 1),
                      br(c["c"], 1), br(c["phi"], 1), br(c["E"], 1) if c.get("E") else "pelo N", br(c.get("nu")),
                      br(c.get("NSPT") or 0, 0)] for c in p["camadas"]],
                    "A última camada continua até o fundo do modelo.")
            continue
        if gid == "sondagem":
            if p.get("sondagem"):
                sub(titulo)
                doc.tab(["Profundidade (m)", "N_SPT"], [[br(s["prof"]), br(s["N"], 0)] for s in p["sondagem"]])
            continue
        campos = [c for c in E.CAMPOS if c["g"] == gid and c["k"] in p and c["prog"] in ("ambos", programa)
                  and E.visivel(c, p)]
        if not campos:
            continue
        sub(titulo)
        doc.tab(["Item", "Valor", "Unidade"], [[E.so_programa(c["rot"], programa), _valor_campo(c, p[c["k"]]), c["un"]] for c in campos])


def secao_variar(p, programa):
    """Número da subseção 'Alternativas a estudar' dentro da seção 2 (mesma contagem de secao_entradas)."""
    n = 0
    for gid, _, _ in E.GRUPOS:
        if gid in ("plaxis", "slide") and gid != programa:
            continue
        if gid == "sondagem" and not p.get("sondagem"):
            continue
        if gid not in ("solo", "sondagem") and not any(c["g"] == gid and c["k"] in p and c["prog"] in ("ambos", programa)
                                                      for c in E.CAMPOS):
            continue
        n += 1
        if gid == "variar":
            return n
    return n


def secao_adotados(doc, adot, motor, p, der):
    doc.h(1, "3. Valores adotados e calculados pelo programa")
    doc.p("Valores que o usuário não digitou: saem das entradas por fórmula (mostrada ao lado) ou são premissas do "
          "programa. Confira cada um.")
    prog = motor.nome if motor else p.get("programa", "")
    outro = {"plaxis": "Slide", "slide": "PLAXIS"}.get(prog, "#")
    doc.tab(["Item", "Valor", "Unidade", "Como foi obtido"],
            [[E.so_programa(a["rot"], prog), br(a["valor"], 3), a["un"], E.so_programa(a["conta"], prog)]
             for a in adot if outro not in a["rot"]])
    doc.h(2, "Premissas do método manual (pré-dimensionamento)")
    doc.lista([
        f"Empuxo ativo de Rankine com coesão: σ'a = Ka (q + σ'v) − 2 c' √Ka, no mínimo {br(p['sigma_a_min'], 2)} (q + σ'v); "
        "peso submerso abaixo do NA.",
        f"Diagrama aparente retangular (Terzaghi e Peck; FHWA GEC-4): p_a = (fator · P'a + P_w) / H, fator = {br(p['fator_aparente'])}.",
        "Carga horizontal de cada linha pela área de influência no diagrama aparente: do meio do vão de cima ao meio do "
        "vão de baixo (a 1.ª linha começa no topo; a última vai até o meio do trecho até o fundo).",
        "Com uma linha só, a carga vem do equilíbrio horizontal do apoio livre (empuxo ativo até a ponta menos o passivo / FS).",
        f"Ficha pelo apoio livre em torno da última linha, passivo de Rankine dividido por FS = {br(p['FS_passivo'])}.",
        "Trecho livre: o bulbo começa além da cunha ativa (plano a 45° + φ'/2 a partir do pé da escavação) mais a folga "
        f"max({br(p['folga_cunha_abs'])} m; {br(p['folga_cunha_H'])} · H), e nunca menos que o livre mínimo.",
        "Bulbo: π · D · L_b · q_s / FS_b ≥ T (NBR 5629), q_s médio ao longo do bulbo pelo método da alternativa.",
        "Aço: n cordoalhas · T_adm ≥ T (ou a barra do catálogo com carga de trabalho ≥ T); T = T_h · s / cos α "
        "(força no eixo do tirante); T_adm = 0,9 · f_yk · A / FS, FS = 1,75 (permanente) ou 1,50 (provisório).",
        "Deslocamento e momento: método da viga sobre apoio elástico-plástico (Schmitt, 1995), situação final, sem sequência construtiva.",
    ])
    if motor:
        doc.h(2, f"Premissas do modelo no {motor.rotulo}")
        doc.tab(["Item", "Valor adotado", "Origem"], motor.premissas(p, der))


ROT_VARIAR = {"n_linhas": "Número de linhas", "z1": "Profundidade da 1.ª linha z₁ (m)", "vao": "Vão vertical entre linhas (m)",
              "s": "Espaçamento horizontal s (m)", "alfa": "Inclinação α (°)", "qs": "Método do q_s",
              "folga_livre": "Folga no trecho livre (m)", "folga_bulbo": "Folga no bulbo (m)",
              "cord_extra": "Cordoalhas ou bitolas extras", "f_protensao": "Protensão / carga de projeto",
              "folga_ficha": "Folga na ficha (m)", "viga_topo": "Viga de coroamento", "aco": "Aço do tirante"}
VIGA_TXT = {0: "sem viga de coroamento", 1: "com viga de coroamento, 1.ª linha abaixo dela",
            2: "com viga de coroamento, 1.ª linha na viga de coroamento"}


def secao_triagem_passos(doc, p, par, programa):
    """Passo a passo da triagem: o que varia, quantas combinações, a conta de cada uma e por que foram descartadas."""
    from .alternativas import ESTATISTICA_TRIAGEM as st
    from . import qs as QS
    if not st:
        return
    doc.h(2, "5.1 O que a triagem varia")
    doc.p("Cada combinação das listas abaixo (seção 2." + str(secao_variar(p, programa)) + ") é uma alternativa. "
          "O número de combinações é o produto dos tamanhos das listas, menos as repetidas (por exemplo, com 1 linha "
          "o vão não importa).")
    rows = []
    for k, vals in st["listas"].items():
        if k == "viga_topo":
            txt = [VIGA_TXT.get(int(v), str(v)) for v in vals]
        elif k == "qs":
            txt = [QS.rotulo(v) for v in vals]
        else:
            txt = [(br(v, 2).rstrip("0").rstrip(",") if isinstance(v, float) else str(v)) for v in vals]
        rows.append([ROT_VARIAR.get(k, k), "; ".join(txt), len(vals)])
    doc.tab(["Parâmetro", "Valores estudados", "Quantidade"], rows)
    doc.p(f"Combinações distintas: **{st['total']}** ({st['repetidas']} repetidas ignoradas). Fecham no cálculo "
          f"manual: **{st['fecham']}**; sem alerta de momento: **{st['sem_alerta']}**. Fator de carga inicial: "
          f"{br(par.get('fator_carga_inicial', 1.0), 2)}.")
    doc.h(2, "5.2 Conta feita em cada combinação")
    doc.lista([
        "**1. Empuxo.** Tensões verticais efetivas e empuxo ativo de Rankine camada a camada (seção 4), mais a água: "
        "P_a = ∫ σ_a dz e P_w = ∫ u dz de 0 a H.",
        f"**2. Diagrama aparente.** p_a = (f_ap · P_a + P_w) / H, com f_ap = {br(par['fator_aparente'], 2)}.",
        "**3. Carga de cada linha.** T_h = p_a × altura de influência (metade do vão acima até metade do vão abaixo); "
        "no eixo do tirante, T = T_h · s / cos α · fator de carga.",
        "**4. Aço.** Cordoalha: n = máx(⌈T / T_adm,1⌉; mínimo) + extras. Barra: a de menor carga de trabalho do "
        "catálogo que atende T (mais as bitolas extras). Descarta se passar do máximo.",
        "**5. Trecho livre.** Comprimento até a cunha de Rankine (θ = 45° + φ_médio/2) mais a folga da cunha, com o "
        "mínimo da norma, mais a folga da lista; arredondado ao passo de comprimento.",
        "**6. Bulbo.** L_b = T · FS_b / (π · D · q_s) + folga, com q_s pela correlação escolhida ao longo do bulbo "
        "(iterado, porque o q_s muda com L_b). Descarta se passar do bulbo máximo.",
        "**7. Ficha.** Apoio livre abaixo da última linha: menor ficha com momento passivo / FS_p ≥ momento ativo, "
        "mais a folga da lista, com o mínimo e o máximo do projeto. Descarta se não fechar ou passar do máximo.",
        "**8. Momento.** Maior entre o balanço acima da 1.ª linha, o vão (p_a · vão² / 10) e o trecho abaixo da "
        "última linha; comparado ao M_Rd da estaca (alerta).",
        "**9. Robustez.** Menor margem entre tirantes (com o q_s pessimista), ficha e momento, mais um bônus pelas folgas.",
        "**10. Custo** por metro de cortina (seção de custo de cada alternativa).",
        "**11. Deslocamento.** Método da método da viga sobre apoio elástico para as alternativas que fecham (seção 6).",
        "**12. Seleção.** Fronteira de Pareto custo × robustez; os pontos dela vão para o programa (até o limite "
        f"da rodada 1, {p.get('pareto_max', 20)}), mais os extremos, os casos comparados e um por número de linhas."])
    doc.p("Significado das listas que não são geometria direta:")
    termos = ([
        "**Folga do bulbo:** metros somados ao bulbo calculado, L_b = T · FS_b / (π · D · q_s) + folga. Ex.: o cálculo "
        "pede 5,2 m; com folga 1 m, o bulbo fica 6,5 m (passo de 0,5 m). Margem contra um q_s real menor que o estimado.",
        "**Cordoalhas extras:** cordoalhas somadas às necessárias, n = ⌈T / T_adm⌉ + extras (na barra, bitolas acima "
        "da necessária). Ex.: T = 250 kN e T_adm = 86,8 kN pedem 3 cordoalhas; com 1 extra, 4. Margem no aço e mais "
        "rigidez EA no trecho livre.",
        "**Fator de protensão:** protensão (incorporação) / carga de projeto T. Ex.: T = 150 kN e fator 0,8 dão 120 kN. "
        "Não muda o dimensionamento (aço, bulbo e comprimentos são para T); só entra no PLAXIS, como Prestress force na "
        "fase de instalação. Fator menor deixa a cortina deslocar mais e aliviar o empuxo; maior segura mais o "
        "deslocamento e carrega mais o tirante.",
        "**Rodadas:** na rodada 1 vai para o programa a seleção da triagem (pontos de Pareto, extremos e casos "
        "comparados). Na rodada 2 cada reprovada volta corrigida conforme o motivo, com acréscimos calculados. "
        "FS, deslocamento ou recalque → r = FS_mín / FS (ou δ / δ_máx, recalque / máximo) e uma versão para cada: "
        "ficha × r, trecho livre × r, bulbo × r, fator de carga × r (arredondados para cima) e uma linha a mais, com "
        "os vãos redistribuídos igualmente até o fundo. Ex.: FS = 1,16 e FS_mín = 1,50 dão r = 1,293; ficha de 3,0 m "
        "passa a 3,0 · 1,293 = 3,9 → 4,0 m. Aço ou bulbo → cada linha redimensionada com a sua força no PLAXIS. "
        "Bulbo cortado pela superfície no Slide → trecho livre até o ponto de corte mais máx(1,5 m; 0,2·H) (FHWA "
        "GEC-4). Momento ou deslocamento → mais uma linha. "
        "Geometria igual a uma já calculada é pulada; as vagas que sobram vão para as próximas da triagem."])
    if programa == "slide":     # a protensão não entra no Slide
        termos = [t for t in termos if not t.startswith("**Fator de protensão")]
    doc.lista([E.so_programa(t, programa) for t in termos])
    if st["descartes"]:
        doc.h(2, "5.3 Combinações descartadas, por motivo")
        doc.tab(["Motivo", "Combinações"], [[m, n] for m, n in sorted(st["descartes"].items(), key=lambda x: -x[1])]
                + [["Total descartado", sum(st["descartes"].values())]])
    doc.h(2, "5.4 Fronteira de Pareto")


def secao_tensoes(doc, perfil, p):
    doc.h(1, "4. Tensões e empuxos atrás da cortina")
    tr = perfil.terreno
    if not perfil.horizontal:
        cu = perfil.culmann_res
        doc.p(f"**Terreno atrás da cortina:** {tr['descricao']}.")
        if tr["rankine_invalido"]:
            doc.p(f"ω equivalente na cunha ativa = {br(max(tr['omega_bruto'], 0), 1)}° não é menor que o menor φ' "
                  f"({br(tr['phi_min'], 1)}°): o Coulomb com talude não existe para esse terreno. O diagrama "
                  "usa Ka do terreno horizontal e o empuxo vem da cunha de tentativa abaixo.")
        elif tr["omega"] > 0:
            doc.p(f"ω equivalente = inclinação média do terreno entre o topo da cortina e a largura da cunha ativa de "
                  f"Rankine b = H · tan(45° − φ'm/2) = {br(tr['b'])} m: ω = atan({br(tr['y_b'])} / {br(tr['b'])}) = "
                  f"**{br(tr['omega'], 1)}°**. Ka de Coulomb com talude, parede vertical lisa (δ = 0, como no GEO5): "
                  "Ka = cos²φ / [1 + √(sen φ · sen(φ − ω) / cos ω)]², empuxo horizontal, na tabela abaixo.")
        else:
            doc.p("Terreno descendo atrás da cortina: ω = 0 no diagrama (a favor da segurança).")
        for t_ in tr.get("ingremes") or []:
            doc.p(f"**Aviso:** {t_['texto']}. Sem coesão esse talude não para em pé sozinho; o cálculo manual não "
                  "verifica essa ruptura local (acima dos tirantes): ela aparece na estabilidade global do programa.")
        doc.p("**Conferência pela cunha de tentativa (Coulomb/Culmann) com o terreno real.** Para cada ângulo θ do "
              "plano de ruptura saindo do pé da escavação, P(θ) = (W' + q·b)·tan(θ − φ'm) − c'm·L'·cos φ'm / "
              f"cos(θ − φ'm), com φ'm = {br(cu['phi_m'], 1)}° e c'm = {br(cu['c_m'], 1)} kPa (médias de 0 a H) e L' o "
              f"trecho do plano abaixo da trinca de tração z_c = 2c'm / (γ1·√Ka) = {br(cu['z_trinca'])} m (a coesão "
              "não age na trinca, como o diagrama, que corta a tração). "
              f"Máximo em θ = {br(cu['theta'], 1)}°: cunha com b = {br(cu['b'])} m na superfície, L = {br(cu['L'])} m, "
              f"W' = {br(cu['W'], 1)} kN/m, **P'a,C = {br(cu['P'], 1)} kN/m**, contra P'a = {br(cu['Pa_rankine'], 1)} "
              f"kN/m pelo diagrama com o ω equivalente. Fator no diagrama de σ'a: f = máx(1; P'a,C / P'a) = "
              f"**{br(cu['f'], 3)}**" + (" (o terreno real empurra mais; todos os σ'a abaixo já estão multiplicados)."
                                         if cu["f"] > 1 else " (o diagrama já cobre a cunha)."))
    zs = sorted({0.0, p["H"]} | {c["z_base"] for c in perfil.camadas[:-1] if c["z_base"] < p["H"] + p["ficha_max"]}
                | ({p["zw"]} if p["zw"] < p["H"] + p["ficha_max"] else set()))
    linhas = []
    for z in zs:
        for lado, zz in (("topo", z + 1e-6), ("base", z - 1e-6)):
            if zz < 0:
                continue
            m = perfil.mat(zz)
            ka = perfil.ka_atras(m["phi"])
            sv = perfil.sv(z)
            sa = perfil.ativo(ka, sv, m["c"])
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
    doc.p("Empuxo ativo efetivo de Rankine em cada profundidade, com coesão:")
    doc.eq(r"\sigma'_a = K_a\,(q + \sigma'_v) - 2\,c'\sqrt{K_a} \geq 0, \qquad K_a = \tan^2\!\left(45^\circ - \frac{\varphi'}{2}\right)")
    if perfil.k_min > 0:
        doc.p(f"Empuxo mínimo: onde a coesão zera ou reduz muito o empuxo (perto do topo), σ'a ≥ σ'a,min = "
              f"{br(perfil.k_min, 2)} · (q + σ'v), como o Minimum dimensioning pressure do GEO5 (0,20 na configuração "
              "Brasil). A tabela e P'a acima já usam esse mínimo.")
    doc.p(f"Diagrama aparente: p_a = ({br(p['fator_aparente'])} · {br(Pa, 1)} + {br(Pw, 1)}) / {br(p['H'])} = **{br(pap, 2)} kPa**.")
    doc.eq(r"p_a = \frac{f \cdot P'_a + P_w}{H} = \frac{" + f"{L(p['fator_aparente'])} \\cdot {L(Pa, 1)} + {L(Pw, 1)}}}{{{L(p['H'])}}}"
           + f" = {L(pap, 2)}\\ \\text{{kPa}}")


def tabela_analisadas(doc, analisadas, por_id, p, motor, figs=None):
    doc.h(1, f"6. Alternativas calculadas no {motor.rotulo if motor else 'programa'}: fator de segurança e deslocamento")
    if not analisadas:
        doc.p("Nenhuma alternativa foi levada ao programa (só triagem). O deslocamento abaixo é a estimativa do método da viga sobre "
              f"apoio elástico; o fator de segurança global sai do {motor.rotulo if motor else 'programa'}.")
        return
    rec = f"recalque ≤ {br(p['recalque_max_mm'], 0)} mm; " if p.get("recalque_max_mm") and motor and motor.nome == "plaxis" else ""
    doc.p(f"Critérios: FS ≥ {br(p['FS_min'])}; δ/H ≤ {br(p['delta_H_max_pct'])} %; {rec}momento ≤ M_Rd = {br(p['M_Rd'], 0)} kN·m por estaca; força nos tirantes ≤ T_adm do aço e do bulbo.")
    rows = []
    for h in analisadas:
        v = h["v"]
        rows.append([h["id"], h.get("variante") or "", br(h["custo"], 0), br(v["FS"], 3),
                     br(v["u_max_mm"], 1), br(v["delta_H_pct"], 3), (motor.rotulo if motor else "programa") if v["delta_fonte"] == "programa" else "método da viga sobre apoio elástico",
                     br(v["M_max"], 0), "aprovada" if v["aprovado"] else "reprovada: " + ", ".join(v["motivos"])])
    doc.tab(["Caso", "Variante", "Custo (R$/m)", "FS", "δ máx (mm)", "δ/H (%)", "δ por", "M (kN·m/estaca)", "Situação"], rows)
    for arq, leg, fonte in (figs or {}).get("|fs_param") or []:
        doc.img(arq, leg, fonte)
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
    # tabelas do próprio Slide (Info Viewer): Material Properties e Support Properties
    legs = {"Material Properties": "Tabela de propriedades dos materiais do Slide (Material Properties, Info Viewer)",
            "Support Properties": "Tabela de propriedades dos suportes do Slide (Support Properties, Info Viewer): "
                                  "tirantes (Tensile Capacity = T_adm aço) e estaca"}
    slim = d / "modelo_circular.slim"
    alvos = {k: d / "figuras" / f"{v}.png" for k, v in FP.SECOES_INFO.items()}
    if slim.exists() and any(str(a) not in feitos for a in alvos.values()):
        log(f"  tabelas do Slide: {d.name}")
        for nome, png in FP.tabelas_slide(slim, d / "figuras", exe, log=log).items():
            if str(png) not in feitos:
                prints.append({"arquivo": str(png), "legenda": legs[nome]})
    res["prints"] = prints
    arq_res.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def passo_a_passo(doc, num, titulo, item, p, par, perfil, res_prog, figs, pasta=None, programa="", log=print, graf=None):
    alt, r = item["alt"], item["manual"]
    w = item.get("viga") or {}
    doc.h(1, f"{num}. {titulo}: {alt['id']}")
    doc.p(item["descricao"])
    H = r["H"]
    doc.h(2, f"{num}.1 Geometria")
    doc.tab(["Tirante", "z (m)", "α (°)", "s (m)", "Aço", "L livre (m)", "L bulbo (m)", "L total (m)", "Protensão (kN)"],
            [[li["nome"], br(li["z"]), br(alt["alfa"], 0), br(alt["s"]), li.get("aco") or li["n_cord"], br(li["L_livre"], 1),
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
            doc.p("Viga de coroamento como **apoio fixo no topo**: o topo não se desloca na horizontal (método da viga sobre apoio elástico com "
                  "mola de 10⁹ kN/m/m" + ("; no PLAXIS, âncora de ponta fixa muito rígida)." if programa == "plaxis" else ").") +
                  (f" No cálculo manual, o topo recebe a carga de 0 a z1/2: R = p_a · z1 / 2 = **{br(r['R_viga_topo'], 1)} kN/m**, "
                   "e o trecho acima da 1.ª linha passa a ser vão (p·z1²/8) em vez de balanço." if r.get("topo_fixo") else
                   " Com a 1.ª linha na própria viga de coroamento, o cálculo manual deixa toda a carga nos tirantes (a favor da segurança)."))
        elif modo == "mola" and kv > 0:
            doc.p(f"Viga de coroamento como **mola horizontal no topo**, k = {br(kv, 0)} kN/m por metro de cortina "
                  "(conta na seção de valores adotados). Entra no método da viga sobre apoio "
                  "elástico" + (" e no PLAXIS" if programa == "plaxis" else "") + "; o cálculo manual ignora a mola (a favor da segurança).")
        else:
            doc.p("A viga de coroamento **não** foi considerada como apoio no topo (opção do usuário): o cálculo é por metro de cortina e "
                  "a viga de coroamento só entra no custo.")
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
    l0 = r["linhas"][0]
    doc.p(f"Força no eixo do tirante (exemplo da linha {l0['nome']}):")
    doc.eq(r"T = \frac{T_h \cdot s}{\cos\alpha} = \frac{" + f"{L(l0['Th_kN_m'], 1)} \\cdot {L(alt['s'])}}}"
           + f"{{\\cos {L(alt['alfa'], 0)}^\\circ}} = {L(l0['T'], 1)}\\ \\text{{kN}}")
    doc.tab(["Linha", "Influência (m)", "Altura (m)", "T_h (kN/m)", "T = T_h · s / cos α (kN)"], rows,
            "Fator de carga " + br(alt.get("fator_carga", 1.0))
            + (" (fator inicial da triagem ou corrigido pelo resultado do programa)" if alt.get("fator_carga", 1.0) != 1.0 else "")
            + ("; fator por linha, corrigido com a força de cada linha no programa: "
               + ", ".join(f"{li['nome']} × {br(f, 2)}" for li, f in zip(r["linhas"], alt["fator_linhas"]))
               if alt.get("fator_linhas") else ""))
    doc.h(2, f"{num}.3 Aço")
    rot_cap = "T_adm aço (kN) (tensile capacity no Slide)" if programa == "slide" else "T_adm aço (kN)"
    if alt.get("aco") == "barra":
        doc.p(f"Tirante {par.get('tirante_uso', 'permanente')}, uma barra por tirante. Para cada linha o programa "
              "escolheu, no catálogo Solotrat, a barra de MENOR carga de trabalho que atende T (a mais próxima da "
              "necessária); no empate, a mais leve. A carga de trabalho do catálogo já é 0,9 · f_yk · A / FS "
              f"(FS = {br(par.get('FS_aco', 1.75), 2)}).")
        doc.eq(r"T_{adm} = \frac{0{,}9\, f_{yk}\, A}{FS} \geq T \qquad (\text{carga de trabalho do catálogo})")
        doc.tab(["Linha", "T (kN)", "Barra adotada", "Escoamento (kN)", "Ruptura (kN)", rot_cap, "T_adm / T"],
                [[li["nome"], br(li["T"], 1), li.get("aco", ""), br(li.get("T_esc") or 0, 0), br(li.get("T_rup") or 0, 0),
                  br(li["T_adm_aco"], 1), br(li["T_adm_aco"] / li["T"], 2)] for li in r["linhas"]],
                f"{alt['cord_extra']} bitola(s) acima da necessária.")
    else:
        cd = E.cordoalha_catalogo(par.get("tirante_uso", "permanente"))
        doc.p(f"Cordoalha do catálogo Solotrat: CP-190 RB {cd['bitola']}, uma linha por cordoalha (os feixes de 6 a "
              f"12 cordoalhas do catálogo divididos pelo número de cordoalhas): A = {br(cd['secao_mm2'], 1)} mm², "
              f"escoamento {br(cd['escoamento_carga_kN'], 1)} kN, ruptura {br(cd['rutura_carga_kN'], 1)} kN.")
        doc.eq(r"T_{adm} = \frac{0{,}9 \cdot F_{esc}}{FS} = \frac{0{,}9 \cdot " + f"{L(cd['escoamento_carga_kN'], 1)}}}"
               + f"{{{L(par.get('FS_aco', 1.75))}}} = {L(par['T_adm_cordoalha'], 1)}\\ \\text{{kN}}")
        doc.eq(r"n = \max\left(\left\lceil \frac{T}{T_{adm}} \right\rceil;\ n_{min}\right) + n_{extra}")
        doc.tab(["Linha", "T (kN)", "n mínimo = T / T_adm", "Cordoalhas adotadas", rot_cap, "T_adm / T"],
                [[li["nome"], br(li["T"], 1), br(li["T"] / par["T_adm_cordoalha"], 2), li["n_cord"], br(li["T_adm_aco"], 1),
                  br(li["T_adm_aco"] / li["T"], 2)] for li in r["linhas"]],
                f"Tirante {par.get('tirante_uso', 'permanente')}: T_adm por cordoalha = 0,9 · f_yk · A / FS = "
                f"{br(par['T_adm_cordoalha'], 1)} kN (f_yk = 0,9 · f_ptk; FS = {br(par.get('FS_aco', 1.75), 2)}); "
                f"mínimo {p['cord_min']} cordoalhas; {alt['cord_extra']} cordoalha(s) extra.")
    doc.h(2, f"{num}.4 Trecho livre")
    doc.p(f"φ' médio de 0 a H = {br(r['phi_medio'], 1)}°; a cunha ativa parte do pé da escavação com θ = 45° + φ'/2 = "
          f"{br(r['theta'], 1)}°. Distância da cabeça até a cunha, ao longo do tirante: "
          f"L_c = (H − z) / (cos α · tan θ + sen α).")
    doc.eq(r"\theta = 45^\circ + \frac{\bar{\varphi}'}{2} = " + f"{L(r['theta'], 1)}^\\circ, \\qquad "
           r"L_c = \frac{H - z}{\cos\alpha \tan\theta + \sin\alpha}")
    doc.eq(r"L_{livre} \geq \max(L_c + \text{folga};\ L_{livre,min})")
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
    doc.eq(r"q_{s,Ortig\tilde{a}o} = 50 + 7{,}5\,N, \qquad q_{s,Falconi} = 10\,N, \qquad "
           r"q_{s,Costa\ Nunes} = c' + \sigma'_r \tan\varphi'")
    Lb0 = l0["T"] * p["FS_bulbo"] / (math.pi * p["D_bulbo"] * l0["qs"])
    doc.eq(r"L_b = \frac{T \cdot FS_b}{\pi\, D\, q_s} = \frac{" + f"{L(l0['T'], 1)} \\cdot {L(p['FS_bulbo'])}}}"
           + f"{{\\pi \\cdot {L(p['D_bulbo'])} \\cdot {L(l0['qs'], 1)}}} = {L(Lb0, 2)}\\ \\text{{m}}"
           + f"\\ ({l0['nome']}), \\qquad T_{{adm,b}} = \\frac{{\\pi\\, D\\, L_b\\, q_s}}{{FS_b}}")
    doc.tab(["Linha", "z médio (m)", "Solo", "N_SPT", "σ'v (kPa)", "σ'r (kPa)", "Ortigão / Falconi / Costa Nunes (kPa)",
             "q_s adotado (kPa)", "L_b necessário (m)", "L_b adotado (m)", "T_adm bulbo (kN)"], rows,
            f"L_b = T · FS_b / (π · D · q_s), FS_b = {br(p['FS_bulbo'])}, D = {br(p['D_bulbo'])} m, mínimo {br(p['bulbo_min'])} m; "
            f"T_adm bulbo = π · D · L_b · q_s / FS_b.")
    doc.h(2, f"{num}.6 Ficha")
    doc.p(f"Apoio livre em torno da última linha (z_n = {br(r['linhas'][-1]['z'])} m): a ficha mínima é a menor D em que o "
          f"momento do passivo / {br(p['FS_passivo'])} iguala o do ativo + água. Com D_min = **{br(r['Dmin'])} m**: "
          f"M_ativo = {br(r['Ma_ficha'], 1)} e M_passivo/FS = {br(r['Mp_ficha'], 1)} kN·m/m.")
    doc.eq(r"\sum M_{ativo + \acute{a}gua} = \frac{\sum M_{passivo}}{FS_p} \;\Rightarrow\; D_{min} = "
           + f"{L(r['Dmin'])}\\ \\text{{m}}")
    doc.eq(f"D = \\max(D_{{min}};\\ {L(p['ficha_min'])}) + "
           + f"{L(alt['folga_ficha'], 1)} = {L(r['D'])}\\ \\text{{m}}")
    doc.p(f"Ficha adotada = arredondar(max(D_min; {br(p['ficha_min'])}) + folga {br(alt['folga_ficha'], 1)}) = **{br(r['D'])} m**.")
    doc.h(2, f"{num}.7 Momento, deslocamento e forças pelo método da viga sobre apoio elástico")
    doc.p(f"Estimativa manual do momento (comparação): balanço acima da 1.ª linha {br(r['M_bal'], 1)}, vão p·L²/10 "
          f"{br(r['M_vao'], 1)}, trecho abaixo da última linha {br(r['M_inf'], 1)} kN·m/m → {br(r['M_est'], 1)} kN·m/m = "
          f"**{br(r['M_estaca'], 1)} kN·m por estaca**.")
    if w:
        cams = (par.get("derivados") or {}).get("camadas") or []
        doc.p("**Modelo (método do coeficiente de reação, método da viga sobre apoio elástico-plástico), passo a passo:**")
        doc.lista([
            f"Estaca = viga de Euler-Bernoulli do topo até a ponta (H + ficha = {br(r['H'] + r['D'], 2)} m), com "
            f"EI = {br(par['EI_parede'], 0)} kN·m²/m (rigidez por metro de cortina, conta na seção 3), dividida em "
            "elementos de 0,10 m.",
            "Solo = molas horizontais por camada, com o coeficiente de reação de Schmitt (1995): "
            "k_h = 2,1 · Eoed^(4/3) / EI^(1/3), com Eoed = E·(1−ν)/((1+ν)(1−2ν)) e E informado ou de Teixeira e "
            "Godoy (1996), E = α·K·N_SPT (valores e contas na seção 3). Cada nó recebe k_h × comprimento de influência.",
            "Molas atrás da cortina em toda a altura (topo até a ponta); na frente, só abaixo do fundo da escavação "
            "(ficha).",
            "Pressão inicial = repouso, σ_h0 = K0 · σ'_v, com K0 = 1 − sen φ' (Jáky, 1944). Atrás: p = σ_h0 − k_h·u; "
            "na frente: p = σ_h0 + k_h·u.",
            "Limites de Rankine com c': σ_a = Ka·σ'_v − 2c'√Ka ≤ p ≤ σ_p = Kp·σ'_v + 2c'√Kp. O nó que passa do "
            "limite perde a mola e fica com a pressão limite; o cálculo é refeito até nenhum nó mudar de estado "
            f"(aqui: {w['iteracoes']} iteração(ões)).",
            "Água: a diferença entre a pressão atrás e a da frente entra como carga.",
            "Tirantes = molas k = EA · cos²α / (L_livre · s), só com o trecho livre (o bulbo é o ponto fixo), e a "
            "protensão entra como força P0 = F_protensão · cos α / s (tabela abaixo).",
            "Situação final, em uma etapa: não reproduz a sequência construtiva. Serve para comparar alternativas e dar "
            "a ordem de grandeza; o deslocamento de projeto é o do programa (PLAXIS)."])
        if cams:
            doc.tab(["Camada", "E (MPa)", "Eoed (MPa)", "K0", "k_h (kN/m³)"],
                    [[c["nome"], br(c["E"] / 1000, 1), br(c["Eoed"] / 1000, 1), br(c["K0"], 3), br(c["kh"], 0)]
                     for c in cams], "Molas do solo (Schmitt, 1995).")
        a_ = math.radians(alt["alfa"])
        rows_k = []
        for li in r["linhas"]:
            EA = li.get("EA") or li["n_cord"] * par["EA_cordoalha"]
            k_ = EA * math.cos(a_) ** 2 / (li["L_livre"] * alt["s"])
            rows_k.append([li["nome"], br(EA, 0), br(li["L_livre"], 1), br(alt["s"], 1), br(alt["alfa"], 0),
                           f"{br(EA, 0)} · cos²{br(alt['alfa'], 0)}° / ({br(li['L_livre'], 1)} · {br(alt['s'], 1)}) = "
                           f"{br(k_, 0)}", br(li["protensao"] * math.cos(a_) / alt["s"], 1)])
        doc.tab(["Tirante", "EA (kN)", "L_livre (m)", "s (m)", "α (°)", "k = EA·cos²α/(L_livre·s) (kN/m/m)",
                 "P0 (kN/m)"], rows_k, "Molas dos tirantes.")
        doc.p(f"Método da método da viga sobre apoio elástico: deslocamento máximo **{br(w['u_max_mm'], 1)} mm** a {br(w['z_u_max'])} m "
              f"(δ/H = {br(w['delta_H_pct'], 3)} %), no topo {br(w['u_topo_mm'], 1)} mm; momento máximo "
              f"{br(w['M_max_m'], 1)} kN·m/m = **{br(w['M_max_estaca'], 1)} kN·m por estaca**. "
              + ("Convergiu" if w["convergiu"] else "NÃO convergiu") + f" em {w['iteracoes']} iterações."
              + (f" Reação da viga de coroamento no topo: **{br(w['reacao_viga_kN_m'], 1)} kN/m** (k = {br(w['k_viga'], 0)} kN/m/m)."
                 if w.get("k_viga") else ""))
        doc.tab(["Tirante", "Protensão (kN)", "Força final pelo método da viga sobre apoio elástico (kN)", "T_adm (kN)"],
                [[li["nome"], br(li["protensao"], 0), br(w["forcas_tirantes"].get(li["nome"]), 1),
                  br(min(li["T_adm_aco"], li["T_adm_bulbo"]), 1)] for li in r["linhas"]])
    al = MAN.alertas(r, w)
    if al:
        doc.p("Alertas do cálculo manual (não reprovam a alternativa; confira antes de adotar):")
        doc.lista([a + "." for a in al])
    doc.h(2, f"{num}.8 Resultado do programa e verificações")
    if not res_prog:
        doc.p("Esta alternativa não foi calculada no programa (só triagem).")
    for h in res_prog:
        v, res = h["v"], h["res"]
        doc.p(f"**{h['id']}** ({h.get('variante') or 'principal'}):")
        tabela_verificacoes(doc, h, p)
        fp = figuras_caso(pasta, programa, h, p, log)
        if fp:
            doc.p(f"Modelo, fases e resultados do caso {h['id']} no {({'plaxis': 'PLAXIS 2D', 'slide': 'Slide', 'geo5': 'GEO5 2024'}).get(programa, programa)}:")
            for arq, leg, fonte in fp:
                doc.img(arq, leg, fonte)
    doc.h(2, f"{num}.9 Custo por metro de cortina")
    _custo(doc, r, alt, par)
    doc.h(2, f"{num}.10 Gráficos de esforços, empuxos, forças nos tirantes e deslocamentos")
    if graf:
        for arq, leg, fonte in graf:
            doc.img(arq, leg, fonte)
    else:
        doc.p("Gráficos não gerados (veja o registro da execução).")
    doc.h(2, f"{num}.11 Croquis")
    for arq, leg in figs or []:
        doc.img(arq, leg, "elaborada pelo programa (croqui em escala)")


def _custo(doc, r, alt, par):
    comp = MAN.composicao(r, alt["s"], par)
    doc.tab(["Item", "Quantidade", "Unidade", "Preço (R$)", "Subtotal (R$/m)"],
            [[c[0], br(c[1], 2), c[2], br(c[3], 2), br(c[4], 2)] for c in comp] +
            [["**Total**", "", "", "", f"**{br(sum(c[4] for c in comp), 2)}**"]])


def tabela_geometria(doc, item, p):
    alt, r = item["alt"], item["manual"]
    doc.tab(["Tirante", "z (m)", "α (°)", "s (m)", "Aço", "L livre (m)", "L bulbo (m)", "L total (m)", "Protensão (kN)"],
            [[li["nome"], br(li["z"]), br(alt["alfa"], 0), br(alt["s"]), li.get("aco") or li["n_cord"], br(li["L_livre"], 1),
              br(li["L_bulbo"], 1), br(li["L_livre"] + li["L_bulbo"], 1), br(li["protensao"], 0)] for li in r["linhas"]])


def tabela_verificacoes(doc, h, p):
    v, res = h["v"], h["res"]
    linhas = [["Fator de segurança global", br(v["FS"], 3), f"≥ {br(p['FS_min'])}",
               "ok" if v["FS"] and v["FS"] >= p["FS_min"] else "NÃO"],
              ["Deslocamento horizontal máximo", f"{br(v['u_max_mm'], 1)} mm ({br(v['delta_H_pct'], 3)} % de H; {v['delta_fonte']})",
               f"≤ {br(p['delta_H_max_pct'])} %", "ok" if "deslocamento" not in v["motivos"] else "NÃO"],
              ["Momento na estaca", f"{br(v['M_max'], 0)} kN·m ({v['M_fonte']})",
               f"≤ {br(p['M_Rd'], 0)}" if p["M_Rd"] else "não verificado", "ok" if "momento" not in v["motivos"] else "NÃO"]]
    if v.get("recalque_mm") is not None:
        linhas.append(["Recalque atrás da cortina (u_y para baixo no PLAXIS)", f"{br(v['recalque_mm'], 1)} mm",
                       f"≤ {br(p['recalque_max_mm'], 0)} mm", "ok" if "recalque" not in v["motivos"] else "NÃO"])
    if v.get("levantamento_mm"):
        linhas.append(["Levantamento atrás da cortina (u_y para cima no PLAXIS)", f"{br(v['levantamento_mm'], 1)} mm",
                       "informativo", "—"])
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


def quadro_decisao(doc, num, esc, extras, familias, linhas_rank, por_id, analisadas, rot):
    """Quadro para decidir: as três escolhas, mais 3 de cada tipo e a melhor de cada família comparada."""
    lin = {l["id_alt"]: l for l in linhas_rank or []}

    def fs(i):
        v = [h["v"]["FS"] for h in analisadas if h["id_alt"] == i and h["v"].get("FS")]
        return br(min(v), 3) if v else "—"

    def delta(i):
        v = [h["v"]["delta_H_pct"] for h in analisadas if h["id_alt"] == i and h["v"].get("delta_H_pct") is not None]
        if v:
            return br(max(v), 3)
        return br(((por_id.get(i) or {}).get("viga") or {}).get("delta_H_pct"), 3)

    def linha(papel, i, sec=""):
        x, l = por_id.get(i) or {}, lin.get(i) or {}
        return [papel, i, br(l.get("custo") or (x.get("manual") or {}).get("custo", {}).get("total"), 0),
                br(l.get("margem_min"), 2), fs(i), delta(i), sec, x.get("descricao", "")]
    cab = ["Papel", "Alternativa", "Custo (R$/m)", "Margem mínima", f"FS ({rot})", "δ/H (%)", "Seção", "Descrição"]
    doc.h(1, f"{num}. Quadro de decisão")
    doc.p("Margem mínima = menor folga entre os critérios (FS, deslocamento, momento e força nos tirantes): 1,00 é "
          "o limite; 1,20 = 20 % de folga no critério mais apertado. As três escolhas são sempre alternativas "
          "diferentes. Duas alternativas com a mesma geometria contam uma vez só.")
    rows = []
    for k in ("mais_economica", "equilibrada", "mais_conservadora"):
        if k in esc:
            rows.append(linha(f"**{NOMES_ESC[k]}**", esc[k], "passo a passo"))
    faltam = [NOMES_ESC[k].lower() for k in ("mais_economica", "equilibrada", "mais_conservadora") if k not in esc]
    if rows:
        doc.tab(cab, rows, "As três escolhas (passo a passo completo nas seções seguintes).")
    if faltam and rows:
        doc.p("Não há alternativas aprovadas distintas suficientes para: " + ", ".join(faltam) + ".")
    for k in ("mais_economica", "equilibrada", "mais_conservadora"):
        ids = (extras or {}).get(k) or []
        if ids:
            doc.tab(cab, [linha(f"{NOMES_ESC[k]}: {j}.ª seguinte", i) for j, i in enumerate(ids, 2)],
                    f"Mais {len(ids)} opção(ões) do tipo '{NOMES_ESC[k].lower()}', sem repetir as já listadas.")
    if familias:
        doc.p("Melhor solução de cada caso comparado (viga de coroamento e aço do tirante). Quando a família não tem "
              "aprovada, aparece a reprovada de maior margem.")
        doc.tab(cab, [linha(f.replace("viga de coroamento: ", "Viga de coroamento: ").replace("aço: ", "Aço: ")
                            + ("" if v["aprovada"] else " (NÃO aprovada)"), v["id"]) for f, v in familias.items()])


def gerar(p, adot, der, par, perfil, itens, total, analisadas, esc, por_id, figs, motor, pasta, so_triagem, log=print,
          extras=None, linhas_rank=None, familias=None, nome_memoria="memoria"):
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
    propria = "solucao" in esc
    doc.h(1, "1. Objetivo e método")
    if propria:
        doc.p(f"Calcular e verificar no {rot} a cortina de estacas atirantada montada pelo usuário para escavação de "
              f"H = {br(p['H'])} m (modo solução própria, sem otimizador). A geometria (profundidades, trechos livres, "
              "bulbos e ficha) é a do usuário; o programa calcula as cargas, dimensiona o aço, estima deslocamento e "
              "momento pelo método da viga sobre apoio elástico, roda o modelo e verifica os critérios. Quando a geometria fica "
              "abaixo de um mínimo calculado, a memória avisa.")
    else:
        doc.p(f"Estudar alternativas de cortina de estacas atirantada para escavação de H = {br(p['H'])} m e escolher a mais "
              f"econômica, a equilibrada e a mais conservadora entre as aprovadas. Combinações estudadas: **{total}**; "
              f"fecham no cálculo manual: **{len(itens)}**; calculadas no {rot}: **{len({h['id_alt'] for h in analisadas})}**.")
        doc.lista([f"Triagem: cada combinação das listas de 'Alternativas a estudar' (seção 2.{secao_variar(p, programa)}) é dimensionada à mão (seção 3).",
                   "Deslocamento e momento estimados em toda alternativa pelo método da viga sobre apoio elástico.",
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
    if propria:
        x0 = por_id[esc["solucao"]]
        doc.h(1, "5. Solução própria")
        doc.p(x0["descricao"])
        av = x0["manual"].get("avisos_usuario") or []
        if av:
            doc.p("**Avisos** (geometria do usuário abaixo de um mínimo calculado ou fora de uma regra da seção 2):")
            doc.lista(av)
        else:
            doc.p("A geometria atende todos os mínimos calculados e as regras de geometria.")
    else:
        doc.h(1, "5. Triagem")
        from .alternativas import pareto
        secao_triagem_passos(doc, p, par, programa)
        front = pareto([x for x in itens if x["manual"]["ok"]])
        doc.p(f"{len(itens)} alternativas fecham. Fronteira de Pareto custo × robustez com {len(front)} alternativas "
              "(robustez = menor margem entre tirantes com o q_s pessimista, ficha e momento, mais um bônus pelas folgas):")
        doc.tab(["Alternativa", "Custo (R$/m)", "Robustez", "δ pelo método da viga sobre apoio elástico (mm)", "δ/H (%)", "Descrição"],
                [[x["alt"]["id"], br(x["manual"]["custo"]["total"], 0), br(x["manual"]["robustez"], 2),
                  br((x.get("viga") or {}).get("u_max_mm"), 1), br((x.get("viga") or {}).get("delta_H_pct"), 3),
                  x["descricao"]] for x in front[:25]])
        for arq, leg, fonte in (figs or {}).get("|triagem_param") or []:
            doc.img(arq, leg, fonte)
        def familia(x):
            if not x["alt"].get("viga_topo"):
                return "sem viga de coroamento"
            return ("com viga de coroamento, 1.ª linha na viga de coroamento" if x["manual"].get("linha_na_viga")
                    else "com viga de coroamento, 1.ª linha abaixo dela (longarina)")
        fams = sorted({familia(x) for x in itens})
        if len(fams) > 1:
            doc.h(2, "Viga de coroamento e posição da 1.ª linha")
            doc.p("Menor custo de cada família, por número de linhas. 'Com viga de coroamento, 1.ª linha na viga de "
                  "coroamento': a viga de coroamento faz o papel da longarina da 1.ª linha. 'Com viga de coroamento, "
                  "1.ª linha abaixo dela': a viga de coroamento existe e a 1.ª linha tem longarina própria abaixo dela. "
                  "'Sem viga de coroamento': não paga a viga de coroamento. A viga de coroamento só trava o topo no "
                  "cálculo se for escolhida como mola ou apoio fixo.")
            rows = []
            for f in fams:
                for n in sorted({x["alt"]["n_linhas"] for x in itens}):
                    xs = [x for x in itens if familia(x) == f and x["alt"]["n_linhas"] == n]
                    if xs:
                        b = min(xs, key=lambda x: x["manual"]["custo"]["total"])
                        rows.append([f, n, len(xs), br(b["manual"]["custo"]["total"], 0),
                                     br((b.get("viga") or {}).get("u_max_mm"), 1), b["alt"]["id"]])
            doc.tab(["Topo", "Linhas", "Alternativas", "Menor custo (R$/m)", "δ pelo método da viga sobre apoio elástico (mm)", "Mais barata"], rows)
    tabela_analisadas(doc, analisadas, por_id, p, motor, figs)
    num = 7
    principais = {k: v for k, v in esc.items() if not k.startswith("familia:")}
    if principais and "melhor_reprovada" not in principais and not propria:
        quadro_decisao(doc, num, principais, extras, familias, linhas_rank, por_id, analisadas, rot)
        num += 1
    if not principais or "melhor_reprovada" in principais:
        doc.h(1, f"{num}. Nenhuma alternativa aprovada")
        doc.p("Nenhuma alternativa passou em todos os critérios. Veja os motivos na seção 6 e amplie as listas "
              "(mais linhas, espaçamento menor, ficha maior) ou revise os critérios."
              + (" A seção seguinte mostra, para referência, o passo a passo da reprovada com maior margem."
                 if esc else ""))
        num += 1
    mostradas = {}
    ordem = ["solucao", "mais_economica", "equilibrada", "mais_conservadora", "melhor_reprovada"] + \
        [k for k in esc if k.startswith("familia:")]
    pedidas = [k for k in esc if k.startswith("escolhida:")]
    if pedidas:      # memória de alternativas escolhidas pelo usuário: só o passo a passo delas
        ordem = pedidas
        doc.p("Esta memória traz o passo a passo das alternativas pedidas pelo usuário: "
              + ", ".join(esc[k] for k in pedidas) + ". Os resultados do programa são os já calculados antes (as que ainda não tinham sido calculadas rodaram agora).")
        for k in pedidas:
            papel = [NOMES_ESC[c] for c in ("mais_economica", "equilibrada", "mais_conservadora") if esc.get(c) == esc[k]]
            NOMES_ESC[k] = "Alternativa pedida" + (f" ({papel[0].lower()})" if papel else "")
    for chave in ordem:
        if chave not in esc or esc[chave] not in por_id:
            continue
        if chave.startswith("familia:"):
            f = chave[8:]
            NOMES_ESC[chave] = ("Melhor solução " + f.replace("viga de coroamento: ", "").replace("aço: ", "com ")
                                + ("" if (familias or {}).get(f, {}).get("aprovada", True) else " (NÃO aprovada)"))
        if esc[chave] in mostradas:
            if chave.startswith("familia:"):
                doc.p(f"{NOMES_ESC[chave]}: é a alternativa {esc[chave]} da seção {mostradas[esc[chave]]}.")
                continue
            doc.h(1, f"{num}. {NOMES_ESC[chave]}: {esc[chave]}")
            doc.p(f"É a mesma alternativa da seção {mostradas[esc[chave]]} ({esc[chave]}); o passo a passo está lá.")
            num += 1
            continue
        mostradas[esc[chave]] = num
        item = por_id[esc[chave]]
        res_prog = [h for h in analisadas if h["id_alt"] == esc[chave]]
        passo_a_passo(doc, num, NOMES_ESC[chave], item, p, par, perfil, res_prog, figs.get(chave), pasta, programa, log,
                      graf=figs.get(chave + "|graf"))
        num += 1
    doc.h(1, f"{num}. Limitações")
    doc.lista(["Os parâmetros do solo e os preços são do usuário; a memória mostra de onde saiu cada número adotado.",
               "O método da viga sobre apoio elástico analisa só a situação final; serve para comparar alternativas e para dar a "
               "ordem de grandeza do deslocamento" + (" (o Slide não calcula deslocamento)." if programa == "slide" else "."),
               "O cálculo manual supõe camadas e NA horizontais e fundo da escavação horizontal; o terreno atrás da cortina "
               "entra pelo ω equivalente (Coulomb com talude, δ = 0), conferido pela cunha de tentativa com o terreno real "
               "(comparado com o Sheeting Check do GEO5 em 22/12/2026: entre 0,97 e 1,03)."]
              + (["Itens do PLAXIS marcados [não testado] no código registram em modelo_info.json a grafia da API "
                  "usada: confira o modelo salvo (.p2dx) na primeira rodada."] if programa == "plaxis" else [])
              + (motor.limitacoes if motor else []))
    doc.referencias(sorted(REFERENCIAS + REF_PROGRAMA.get(programa, []), key=lambda r: re.sub(r"\d+", lambda m: m.group(0).zfill(6), r.replace("*", ""))))
    doc.p("Correlações citadas por outra fonte: Costa Nunes (1987), q_s = c' + σ'_r · tan φ', apud HACHICH et al. "
          "(1998); Falconi (2005), q_s = 10 · N_SPT, correlação da prática de projeto de tirantes no Brasil. As "
          "publicações originais não foram conferidas pelo programa.")
    arqs = {}
    if p.get("memoria_tipo", "completa") != "simplificada":
        arqs.update(exportar(doc, pasta / nome_memoria, log))
    if "simplificada" in p.get("memoria_tipo", "completa"):
        ds = gerar_simplificada(p, analisadas, esc, por_id, figs, motor, pasta, itens, total, extras, linhas_rank,
                                familias, log)
        arqs.update({k + "_simplificada": v for k, v in exportar(ds, pasta / (nome_memoria + "_simplificada"),
                                                                     log).items()})
    arqs["triagem"] = pasta / "triagem.csv"
    return arqs


def exportar(doc, pm, log=print):
    """HTML, PDF e Word da memória na pasta pm."""
    pm.mkdir(parents=True, exist_ok=True)
    html = DOC.para_html(doc, pm / "memoria_de_calculo.html")
    arqs = {"html": html}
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


def calculos_principais(doc, sec, item, p):
    """Resumo das contas da triagem de uma solução: empuxo, carga, aço, trecho livre, bulbo, ficha, momento e
    deslocamento pelo método da viga sobre apoio elástico, cada um com a fórmula e o resultado (o passo a passo está na memória completa)."""
    alt, r = item["alt"], item["manual"]
    w = item.get("viga") or {}
    doc.h(2, f"{sec} Cálculos principais")
    doc.p(f"Empuxo (diagrama aparente): p_a = (f · P'a + P_w) / H = ({br(p['fator_aparente'])} · {br(r['Pa'], 1)} + "
          f"{br(r['Pw'], 1)}) / {br(r['H'])} = **{br(r['p_aparente'], 2)} kPa**.")
    rows = []
    for li in r["linhas"]:
        rows.append([li["nome"], f"{br(li['Th_kN_m'], 1)} · {br(alt['s'])} / cos {br(alt['alfa'], 0)}° = **{br(li['T'], 1)}**",
                     f"{li['aco_curto'] if li.get('aco_curto') else li['aco']}: T_adm = {br(li['T_adm_aco'], 1)}",
                     f"{br(li['L_cunha'], 2)} + {br(li['folga_cunha'], 2)} → **{br(li['L_livre'], 1)}**",
                     f"{br(li['T'], 1)} · {br(p['FS_bulbo'])} / (π · {br(p['D_bulbo'], 2)} · {br(li['qs'], 1)}) → "
                     f"**{br(li['L_bulbo'], 1)}**", br(li["margem"], 2)])
    doc.tab(["Tirante", "Carga T = T_h · s / cos α (kN)", "Aço (kN)", "Trecho livre = cunha + folga (m)",
             "Bulbo = T · FS_b / (π · D · q_s) (m)", "Margem"], rows,
            "Margem = menor entre T_adm do aço e do bulbo, dividido por T.")
    doc.p(f"Ficha (apoio livre, passivo / FS_p = {br(p['FS_passivo'])}): mínima {br(r['Dmin'], 2)} m → adotada "
          f"**{br(r['D'], 2)} m**. Momento estimado: máx(balanço {br(r['M_bal'], 1)}; vão {br(r['M_vao'], 1)}; "
          f"abaixo da última linha {br(r['M_inf'], 1)}) = {br(r['M_est'], 1)} kN·m/m = **{br(r['M_estaca'], 1)} kN·m "
          "por estaca**."
          + (f" Método da método da viga sobre apoio elástico: deslocamento máximo **{br(w['u_max_mm'], 1)} mm** (δ/H = "
             f"{br(w['delta_H_pct'], 3)} %), momento máximo **{br(w['M_max_estaca'], 1)} kN·m por estaca**." if w else ""))


def gerar_simplificada(p, analisadas, esc, por_id, figs, motor, pasta, itens, total, extras, linhas_rank, familias,
                       log=print):
    """Memória simplificada: dados de entrada, resultado (quadro de decisão), e para cada escolhida a geometria, as
    verificações, os gráficos de esforços, os prints do programa e o corte. Sem o passo a passo das contas."""
    programa = motor.nome if motor else p.get("programa", "")
    rot = motor.rotulo if motor else "programa"
    t = time.localtime()
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
             "novembro", "dezembro"]
    doc = DOC.Documento(f"Memória de cálculo simplificada: {p['nome']}", f"Cortina atirantada, {rot}",
                        meta={"empresa": p.get("empresa") or "", "autor": p.get("responsavel") or "",
                              "obra": p.get("obra") or "", "local": p.get("cidade") or "",
                              "data": f"{meses[t.tm_mon - 1]} de {t.tm_year}",
                              "natureza": "Memória de cálculo simplificada de cortina de estacas atirantada: dados de "
                                          f"entrada, resultados do {rot}, gráficos e prints principais. As contas passo "
                                          "a passo estão na memória completa. Gerada em "
                                          f"{time.strftime('%d/%m/%Y %H:%M')}."})
    doc.h(1, "1. Objetivo")
    doc.p(f"Cortina de estacas atirantada para escavação de H = {br(p['H'])} m, verificada no {rot}. "
          + (f"Combinações estudadas: {total}; fecham no cálculo manual: {len(itens)}; calculadas no {rot}: "
             f"{len({h['id_alt'] for h in analisadas})}." if total > 1 else "Solução única montada pelo usuário.")
          + " Esta é a versão simplificada: o passo a passo das contas está na memória completa.")
    secao_entradas(doc, p, programa)
    num = 3
    principais = {k: v for k, v in esc.items() if not k.startswith("familia:")}
    if principais and "melhor_reprovada" not in principais and "solucao" not in principais:
        quadro_decisao(doc, num, principais, extras, familias, linhas_rank, por_id, analisadas, rot)
        num += 1
    for arq, leg, fonte in (figs or {}).get("|fs_param") or []:
        doc.h(1, f"{num}. FS × parâmetro variado")
        doc.img(arq, leg, fonte)
        num += 1
    ordem = [k for k in esc if k.startswith("escolhida:")] or \
        ["solucao", "mais_economica", "equilibrada", "mais_conservadora", "melhor_reprovada"]
    vistas = set()
    for chave in ordem:
        if chave not in esc or esc[chave] not in por_id or esc[chave] in vistas:
            continue
        vistas.add(esc[chave])
        item = por_id[esc[chave]]
        doc.h(1, f"{num}. {NOMES_ESC.get(chave, 'Solução')}: {esc[chave]}")
        doc.p(item["descricao"])
        doc.h(2, f"{num}.1 Geometria")
        tabela_geometria(doc, item, p)
        r = item["manual"]
        doc.p(f"Estaca: D = {br(p['D_estaca'])} m a cada {br(p['s_estaca'])} m, comprimento H + ficha = "
              f"{br(r['H'])} + {br(r['D'])} = **{br(r['H'] + r['D'])} m**. Custo: **R$ "
              f"{br(r['custo']['total'], 0)}/m**.")
        for arq, leg in figs.get(chave) or []:
            if "_corte" in Path(arq).name:
                doc.img(arq, leg, "elaborada pelo programa (croqui em escala)")
        calculos_principais(doc, f"{num}.2", item, p)
        doc.h(2, f"{num}.3 Verificações no {rot}")
        res_prog = [h for h in analisadas if h["id_alt"] == esc[chave]]
        if not res_prog:
            doc.p(f"Não calculada no {rot}.")
        for h in res_prog:
            doc.p(f"**{h['id']}** ({h.get('variante') or 'principal'}):")
            tabela_verificacoes(doc, h, p)
        doc.h(2, f"{num}.4 Gráficos de esforços, empuxos, forças nos tirantes e deslocamentos")
        for arq, leg, fonte in figs.get(chave + "|graf") or []:
            doc.img(arq, leg, fonte)
        prints = []
        for h in res_prog:
            prints += [f for f in figuras_caso(pasta, programa, h, p, log)
                       if programa == "slide" or any(k in Path(f[0]).name for k in
                                                     ("modelo", "curva_msf", "Utot", "utot", "mecanismo", "dUtot"))
                       or "Output" in f[2]]
        if prints:
            doc.h(2, f"{num}.5 Prints e modelo do {rot}")
            for arq, leg, fonte in prints:
                doc.img(arq, leg, fonte)
        num += 1
    return doc
