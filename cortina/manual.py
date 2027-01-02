"""Cálculo manual de pré-dimensionamento de uma alternativa de cortina atirantada.

Método (o mesmo do memorial dos pacotes anteriores, agora com N camadas e água):
1. empuxo ativo de Rankine com coesão: σ'a = Ka (q + σ'v) − 2c'√Ka ≥ σ'a,min = 0,20 (q + σ'v) (mínimo do GEO5; peso submerso abaixo do NA);
2. diagrama aparente retangular: p_a = (fator · P'a + P_w) / H, com P'a = ∫σ'a dz e P_w = ∫u dz de 0 a H;
3. carga de cada linha (kN/m) pela área de influência no diagrama aparente; com uma linha só, pelo
   equilíbrio horizontal do apoio livre;
4. ficha pelo apoio livre em torno da última linha: ∫(σ'a + u)(z − z_n) dz = ∫σ'p/FS (z − z_n) dz;
5. tirante: T = T_h · s / cos α; aço: n cordoalhas · T_adm; bulbo: π D L_b q_s / FS_b ≥ T;
   trecho livre além da cunha ativa (45 + φ/2) mais a folga;
6. momento na estaca: estimativa (balanço acima da 1.ª linha, p·L²/10 entre linhas, viga apoiada abaixo da
   última). O deslocamento e o momento "de projeto" vêm do método da viga sobre apoio elástico (viga.py) e do PLAXIS.
Unidades kN, m, kPa; z positivo para baixo a partir do topo.
"""
from __future__ import annotations

import math

from . import qs as QS
from . import terreno as TER
from .perfil import DZ


def _integra(zs, f, a, b):
    s = 0.0
    for i in range(len(zs) - 1):
        lo, hi = max(zs[i], a), min(zs[i + 1], b)
        if hi > lo:
            s += (f(i) + f(i + 1)) / 2 * (hi - lo)
    return s


def arred(x, passo):
    return math.ceil(x / passo - 1e-9) * passo


def phi_medio(perfil, H):
    """φ' médio ponderado pela espessura de 0 a H (para a inclinação da cunha ativa)."""
    n = 100
    return sum(perfil.mat((k + 0.5) * H / n)["phi"] for k in range(n)) / n


def ficha_apoio_livre(perfil, zn, fs_p, tab):
    """Menor D (passo 0,01 m) com momento resistente ≥ atuante em torno de z_n. Devolve (D, Ma, Mp) ou None."""
    zs, sa, sp, uw = tab
    H = perfil.H
    i_H = round(H / DZ)
    Ma = Mp = 0.0
    for i in range(round(zn / DZ), len(zs) - 1):
        zm = (zs[i] + zs[i + 1]) / 2
        Ma += (sa[i] + uw[i] + sa[i + 1] + uw[i + 1]) / 2 * DZ * (zm - zn)
        if i >= i_H:
            Mp += (sp[i] + sp[i + 1]) / 2 / fs_p * DZ * (zm - zn)
        if i >= i_H and Mp >= Ma:
            return round(zs[i + 1] - H, 2), Ma, Mp
    return None


def momento_trecho_inferior(tab, zn, zfim, fs_p, H):
    """Viga apoiada em z_n (tirante) e livre na ponta: momento máximo e reação no tirante."""
    zs, sa, sp, uw = tab
    i0, i1 = round(zn / DZ), round(zfim / DZ)
    net = [sa[i] + uw[i] - (sp[i] / fs_p if zs[i] >= H - 1e-9 else 0.0) for i in range(len(zs))]
    R = sum((net[i] + net[i + 1]) / 2 * DZ for i in range(i0, i1))
    V, M, Mmax = R, 0.0, 0.0
    for i in range(i0, i1):
        V -= (net[i] + net[i + 1]) / 2 * DZ
        M += V * DZ
        Mmax = max(Mmax, abs(M))
    return Mmax, R


DESCARTE = {"motivo": None}


def cobertura_tirante(perfil, z, alfa, L):
    """Menor distância vertical entre o tirante (da cabeça em (0; −z) até a ponta) e o terreno atrás da cortina,
    nos vértices do terreno e nas pontas do tirante."""
    a = math.radians(alfa)
    xf = L * math.cos(a)
    pts = [(0.0, 0.0)] + TER.perfil(perfil.p, 0.0, max(xf, 1e-3))
    xs = sorted({0.0, xf} | {x for x, _ in pts if 0 < x < xf})
    def yt(x):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 - 1e-9 <= x <= x1 + 1e-9:
                return y0 if x1 - x0 < 1e-12 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return pts[-1][1]
    return min(yt(x) - (-z - x * math.tan(a)) for x in xs)


def _v(x):
    """Número com vírgula decimal para os avisos."""
    return f"{x:.2f}".replace(".", ",")


def _descarte_(motivo):
    """Guarda por que a última alternativa não fechou (contagem da triagem) e devolve None."""
    DESCARTE["motivo"] = motivo
    return None


def avaliar(perfil, alt, par):
    """Dimensiona uma alternativa. alt: n_linhas, z1, vao, s, alfa, qs, folga_livre, folga_bulbo, cord_extra,
    f_protensao, folga_ficha (e fator_carga opcional). Devolve dict ou None se não fecha."""
    H, n = perfil.H, int(alt["n_linhas"])
    viga = int(alt.get("viga_topo", 0))
    forcar = bool(alt.get("forcar"))      # solução própria: regras viram avisos e a geometria do usuário vale
    avisos = []

    def _parar(motivo):
        """True = descarta a alternativa. Na solução própria vira aviso e o cálculo segue."""
        if forcar:
            avisos.append(motivo)
            return False
        _descarte_(motivo)
        return True
    if alt.get("zs"):
        zs_t = [round(float(z), 2) for z in alt["zs"]]
    elif viga == 2:                         # uma linha na própria viga de coroamento (z = h/2) e as demais a partir de z1
        zs_t = [round(par["h_viga"] / 2, 2)] + [round(alt["z1"] + k * alt["vao"], 2) for k in range(n - 1)]
    else:
        zs_t = [round(alt["z1"] + k * alt["vao"], 2) for k in range(n)]
    r = {"zs": zs_t, "ok": True, "motivos": [], "avisos_usuario": avisos}
    gaps = [b - a for a, b in zip(zs_t[(1 if viga == 2 else 0):], zs_t[(2 if viga == 2 else 1):])]
    if gaps and min(gaps) < par.get("vao_min", 0.0) - 1e-9:
        if _parar("vão entre linhas menor que o mínimo"):
            return None
    if not viga and zs_t[0] < par.get("z1_min_sem_viga", 0.0) - 1e-9:
        if _parar("sem viga de coroamento: 1.ª linha rasa demais"):
            return None                       # sem viga: 1.ª linha precisa de cobertura e longarina própria
    na_viga = viga == 2                   # 1.ª linha ancorada na própria viga de coroamento
    z_abaixo = zs_t[1] if (viga == 2 and n > 1) else zs_t[0]
    if viga and (n > 1 or viga == 1) and z_abaixo < par.get("h_viga", 0.0) + par.get("folga_viga_linha1", 0.0) - 1e-9:
        if _parar("1.ª linha sem espaço abaixo da viga de coroamento"):
            return None                       # abaixo da viga: espaço para a longarina e a cabeça do tirante
    if zs_t[-1] > H - par["vao_min_fundo"] + 1e-9:
        if _parar("última linha perto demais do fundo"):
            return None
    if n > 1 and H - zs_t[-1] > par["vao_max_fundo"] + 1e-9:
        if _parar("vão da última linha até o fundo maior que o máximo"):
            return None
    if n == 1 and H - zs_t[-1] > par["vao_max_fundo_1linha"] + 1e-9:
        if _parar("vão da última linha até o fundo maior que o máximo"):
            return None
    cache = perfil.__dict__.setdefault("_cache", {})
    if "tab" not in cache:
        cache["tab"] = perfil.tabela(H + par["ficha_max"] + 1.0)
        zs, sa, _, uw = cache["tab"]
        cache["Pa"] = _integra(zs, lambda i: sa[i], 0.0, H)
        cache["Pw"] = _integra(zs, lambda i: uw[i], 0.0, H)
        cache["phi_m"] = phi_medio(perfil, H)
    tab = cache["tab"]
    zs, sa, sp, uw = tab
    Pa, Pw = cache["Pa"], cache["Pw"]
    pap = (par["fator_aparente"] * Pa + Pw) / H
    zn = zs_t[-1]
    fs_p = par["FS_passivo"]
    if ("fe", zn) not in cache:
        res = ficha_apoio_livre(perfil, zn, fs_p, tab)
        if res is None:
            cache[("fe", zn)] = None
        else:
            Dm, Ma, Mp = res
            Mi, _ = momento_trecho_inferior(tab, zn, H + Dm, fs_p, H)
            T1 = (_integra(zs, lambda i: sa[i] + uw[i], 0.0, H + Dm) - _integra(zs, lambda i: sp[i] / fs_p, H, H + Dm))
            cache[("fe", zn)] = (Dm, Mi, T1, Ma, Mp)
    if cache[("fe", zn)] is None:
        avisos.append("ficha não fecha (apoio livre sem equilíbrio)")
        return _descarte_("ficha não fecha (apoio livre sem equilíbrio)")
    Dmin, Minf, T_1linha, Ma, Mp = cache[("fe", zn)]
    if ("bal", zs_t[0]) not in cache:
        cache[("bal", zs_t[0])] = _integra(zs, lambda i: (sa[i] + uw[i]) * (zs_t[0] - zs[i]), 0.0, zs_t[0])
    D = arred(max(Dmin, par["ficha_min"]) + alt["folga_ficha"], par["passo_ficha"])
    if alt.get("D_user") is not None:               # solução própria: ficha do usuário
        if alt["D_user"] < Dmin - 1e-9:
            avisos.append(f"ficha {_v(alt['D_user'])} m abaixo da mínima calculada {_v(Dmin)} m (apoio livre)")
        D = float(alt["D_user"])
    elif D > par["ficha_max"] + 1e-9:
        if _parar("ficha acima da máxima"):
            return None
    # viga de coroamento como apoio fixo no topo (1.ª linha abaixo da viga): o topo recebe a área de influência de 0 a z1/2
    topo_fixo = bool(viga) and not na_viga and par.get("viga_apoio") == "fixo"
    meio = [zs_t[0] / 2 if topo_fixo else 0.0] + [(zs_t[k] + zs_t[k + 1]) / 2 for k in range(n - 1)] + [(zs_t[-1] + H) / 2]
    R_topo = pap * zs_t[0] / 2 if topo_fixo else 0.0
    Th = [max(T_1linha - R_topo, 0.0)] if n == 1 else [pap * (meio[k + 1] - meio[k]) for k in range(n)]
    Th = [t * alt.get("fator_carga", 1.0) for t in Th]
    fl = alt.get("fator_linhas")
    if fl and len(fl) == len(Th):                 # correção da rodada seguinte: cada linha com a sua força do programa
        Th = [t * f for t, f in zip(Th, fl)]
    R_topo *= alt.get("fator_carga", 1.0)
    a = math.radians(alt["alfa"])
    M_bal = pap * zs_t[0] ** 2 / 8 if topo_fixo else cache[("bal", zs_t[0])]
    M_vao = pap * alt["vao"] ** 2 / 10 if n > 1 else 0.0
    M_est = max(M_bal, M_vao, Minf)
    phi_m = cache["phi_m"]
    theta = math.radians(45 + phi_m / 2)
    folga = max(par["folga_cunha_abs"], par["folga_cunha_H"] * H)
    pc = par["passo_comprimento"]
    linhas = []
    for k, z in enumerate(zs_t):
        T = Th[k] * alt["s"] / math.cos(a)
        aco = dimensionar_aco(T, alt, par)
        if aco is None:
            avisos.append(f"T{k + 1}: aço: tirante pede mais que o máximo de cordoalhas / catálogo")
            return _descarte_("aço: tirante pede mais que o máximo de cordoalhas / catálogo")
        ncord = aco["n_cord"]
        L_cunha = max((H - z) / (math.cos(a) * math.tan(theta) + math.sin(a)), 0.0)
        Ll_min = max(L_cunha + folga, par["livre_min"])
        Ll = arred(Ll_min + alt["folga_livre"], pc)
        Lb = par["bulbo_min"]
        user = bool(alt.get("Ll_user"))
        if user:                                     # solução própria: comprimentos do usuário
            Ll, Lb = float(alt["Ll_user"][k]), float(alt["Lb_user"][k])
            if Ll < Ll_min - 1e-9:
                avisos.append(f"T{k + 1}: trecho livre {_v(Ll)} m abaixo do mínimo calculado {_v(Ll_min)} m "
                              "(cunha ativa + folga)")
        for _ in range(0 if user else 6):
            qs, det = QS.qs_bulbo(alt["qs"], perfil, z, alt["alfa"], Ll, Lb, par["atrito"])
            Lb_novo = max(arred(T * par["FS_bulbo"] / (math.pi * par["D_bulbo"] * qs) + alt["folga_bulbo"], pc),
                          par["bulbo_min"])
            if Lb_novo == Lb:
                break
            Lb = Lb_novo
        qs, det = QS.qs_bulbo(alt["qs"], perfil, z, alt["alfa"], Ll, Lb, par["atrito"])
        if user:
            Lb_nec = T * par["FS_bulbo"] / (math.pi * par["D_bulbo"] * qs)
            if Lb < Lb_nec - 1e-6:
                avisos.append(f"T{k + 1}: bulbo {_v(Lb)} m abaixo do necessário T·FS_b/(π·D·q_s) = {_v(Lb_nec)} m")
        elif Lb > par["bulbo_max"] + 1e-9 or math.pi * par["D_bulbo"] * Lb * qs / par["FS_bulbo"] < T - 1e-6:
            if _parar("bulbo acima do máximo"):
                return None
        cob = cobertura_tirante(perfil, z, alt["alfa"], Ll + Lb)
        if cob <= 0:
            avisos.append(f"T{k + 1}: o tirante sai do terreno (terreno atrás da cortina mais inclinado que o tirante)")
            return _descarte_(f"T{k + 1}: tirante sai do terreno (cobertura {_v(cob)} m)")
        qs_pess = min(QS.qs_bulbo(m, perfil, z, alt["alfa"], Ll, Lb, par["atrito"])[0]
                      for m in par.get("qs_opcoes", [alt["qs"]]))
        T_aco = aco["T_adm"]
        T_bulbo = math.pi * par["D_bulbo"] * Lb * qs / par["FS_bulbo"]
        linhas.append({"nome": f"T{k + 1}", "z": z, "Th_kN_m": round(Th[k], 2), "T": round(T, 1),
                       "trecho": (round(meio[k], 2), round(meio[k + 1], 2)),
                       "n_cord": ncord, "aco_tipo": aco["tipo"], "aco": aco["nome"], "aco_curto": aco["curto"],
                       "EA": aco["EA"], "peso_kg_m": aco["peso_kg_m"], "T_esc": aco["T_esc"], "T_rup": aco["T_rup"],
                       "aco_det": aco["det"], "L_livre": Ll, "L_livre_min": round(Ll_min, 2), "L_bulbo": Lb,
                       "T_adm_aco": round(T_aco, 1), "T_adm_bulbo": round(T_bulbo, 1),
                       "protensao": round(alt["f_protensao"] * T, 0),
                       "margem": round(min(T_aco, T_bulbo) / T, 3),
                       "margem_pess": round(min(T_aco, T_bulbo * qs_pess / qs) / T, 3),
                       "qs": round(qs, 1), "qs_det": det, "qs_pess": round(qs_pess, 1),
                       "L_cunha": round(L_cunha, 2), "folga_cunha": round(folga, 2), "cobertura": round(cob, 2)})
    r.update({"H": H, "Pa": round(Pa, 2), "Pw": round(Pw, 2), "p_aparente": round(pap, 2), "Dmin": Dmin, "D": D,
              "Ma_ficha": round(Ma, 1), "Mp_ficha": round(Mp, 1), "T_1linha": round(T_1linha, 2),
              "M_bal": round(M_bal, 1), "M_vao": round(M_vao, 1), "M_inf": round(Minf, 1),
              "M_est": round(M_est, 1), "phi_medio": round(phi_m, 2), "theta": round(math.degrees(theta), 2),
              "linhas": linhas, "viga_topo": viga, "linha_na_viga": na_viga,
              "topo_fixo": topo_fixo, "R_viga_topo": round(R_topo, 2)})
    M_estaca = M_est * par["s_estaca"]
    r["M_estaca"] = round(M_estaca, 1)
    if par.get("M_Rd_estaca") and M_estaca > par["M_Rd_estaca"]:
        r["ok"] = False
        r["motivos"].append("momento estimado acima do M_Rd da estaca")
    m_tir = min(li["margem_pess"] for li in linhas)
    m_ficha = D / Dmin if Dmin > 0 else 2.0
    m_mom = par["M_Rd_estaca"] / M_estaca if par.get("M_Rd_estaca") and M_estaca > 0 else 2.0
    r["margens"] = {"tirantes": m_tir, "ficha": round(m_ficha, 3), "momento": round(m_mom, 3)}
    r["robustez"] = round(min(m_tir, m_ficha, m_mom, 2.0) + 0.1 * (alt["folga_livre"] + alt["folga_ficha"]), 3)
    r["custo"] = custo(r, alt, par)
    return r


def dimensionar_aco(T, alt, par):
    """Aço de um tirante para a carga de projeto T (kN). Cordoalha: n = máx(⌈T / T_adm⌉; mínimo) + extras.
    Barra: a de menor carga de trabalho do catálogo que atende T (empate: a mais leve), subindo 'cord_extra' bitolas."""
    extra = int(alt.get("cord_extra", 0))
    if alt.get("aco", "cordoalha") == "barra":
        ok = [b for b in par.get("barras", []) if b["carga_trabalho_kN"] >= T - 1e-6]
        if len(ok) <= extra:
            return None
        b = ok[extra]
        E = par.get("E_barra", 206.0)
        diam = b["bitola"].replace("1 ø", "ø").replace(" ", "")
        return {"tipo": "barra", "n_cord": 1, "nome": f"barra {b['fornecedor']} {diam}", "curto": f"barra {diam}",
                "T_adm": float(b["carga_trabalho_kN"]), "EA": E * 1e6 * b["secao_mm2"] * 1e-6,
                "peso_kg_m": b["peso_kg_m"], "T_esc": b["escoamento_carga_kN"], "T_rup": b["rutura_carga_kN"],
                "det": (f"catálogo Solotrat ({par.get('tirante_uso', 'permanente')}): {b['fornecedor']} {b['bitola']}, "
                        f"A = {b['secao_mm2']:.0f} mm², escoamento {b['escoamento_carga_kN']} kN, ruptura "
                        f"{b['rutura_carga_kN']} kN, carga de trabalho {b['carga_trabalho_kN']} kN ≥ T = {T:.1f} kN"
                        + (f" ({extra} bitola(s) acima da necessária)" if extra else ""))}
    Tc = par["T_adm_cordoalha"]
    n = max(math.ceil(T / Tc - 1e-9), par["cord_min"]) + extra
    if n > par["cord_max"]:
        return None
    Ap = par.get("A_cord", 98.7)
    return {"tipo": "cordoalha", "n_cord": n, "nome": f"{n} cordoalhas {par.get('cordoalha', '')}".strip(),
            "curto": f"{n}φ", "T_adm": n * Tc, "EA": n * par["EA_cordoalha"], "peso_kg_m": round(n * Ap * 7.85e-3, 3),
            "T_esc": round(n * 0.9 * 1.9 * Ap, 1), "T_rup": round(n * 1.9 * Ap, 1),
            "det": f"n = máx(⌈{T:.1f} / {Tc:.1f}⌉; {par['cord_min']}) + {extra} = {n} cordoalhas; T_adm = {n} · {Tc:.1f} = {n * Tc:.1f} kN"}


def composicao(r, s_horiz, par):
    """Custo por metro de cortina: [item, quantidade, unidade, preço unitário (R$), subtotal (R$/m)]."""
    P = par["precos"]
    n = len(r["linhas"])
    n_long = n - (1 if r.get("linha_na_viga") else 0)
    De, se = par["D_estaca"], par["s_estaca"]
    L_furo = sum(li["L_livre"] + li["L_bulbo"] for li in r["linhas"]) / s_horiz
    L_cord = sum(li["n_cord"] * (li["L_livre"] + li["L_bulbo"] + P["sobra_cordoalha"]) for li in r["linhas"]
                 if li.get("aco_tipo", "cordoalha") == "cordoalha") / s_horiz
    kg_barra = sum(li["peso_kg_m"] * (li["L_livre"] + li["L_bulbo"] + P["sobra_cordoalha"]) for li in r["linhas"]
                   if li.get("aco_tipo") == "barra") / s_horiz
    L_est = (r["H"] + r["D"]) / se
    M_ref = max(r.get("M_estaca", 0.0), r.get("M_viga", 0.0) or 0.0)
    M_extra = max(M_ref - P["M_coberto_armadura_min"], 0.0)
    As_extra = M_extra / (0.8 * 0.75 * De * 435e3) * 1e4          # cm² (z ≈ 0,8·d, d ≈ 0,75 D)
    kg_aco = As_extra * 0.785 * (r["H"] + r["D"]) / se              # 0,785 kg/m por cm²
    br = lambda x, k=1: f"{x:.{k}f}".replace(".", ",")  # noqa: E731
    itens = [
        ["Perfuração, bainha e injeção dos tirantes", L_furo, "m", P["perfuracao_injecao_m"]],
        ([f"Barras de tirante (catálogo; com sobra de {br(P['sobra_cordoalha'])} m por barra)", kg_barra, "kg",
          P.get("barra_kg", 15.0)] if kg_barra > 0 else
         [f"Cordoalhas (com sobra de {br(P['sobra_cordoalha'])} m por cordoalha)", L_cord, "m", P["cordoalha_m"]]),
        ["Cabeça, placa, cunhas e protensão", n / s_horiz, "un", P["cabeca_protensao_un"]],
        ["Ensaio de recebimento", n / s_horiz, "un", P["ensaio_un"]],
        [f"Longarina, {n_long} linha(s)" + (" (a 1.ª linha fica na viga de coroamento)" if n_long < n else ""),
         float(n_long), "m", P["longarina_m"]],
        [f"Estacão D = {br(De * 100, 0)} cm a cada {br(se)} m, L = {br(r['H'] + r['D'])} m", L_est, "m", P["estaca_m"]],
        [f"Armadura adicional da estaca (M = {br(M_ref, 0)} kN·m; a mínima cobre {br(P['M_coberto_armadura_min'], 0)})",
         kg_aco, "kg", P["aco_kg"]],
    ]
    if r.get("viga_topo"):
        itens.append([f"Viga de coroamento {br(par['b_viga'], 2)} × {br(par['h_viga'], 2)} m", par["b_viga"] * par["h_viga"],
                      "m³", P.get("viga_topo_m", 0.0)])
    return [it + [it[1] * it[3]] for it in itens]


def alertas(r, w=None):
    """Avisos do cálculo manual que não reprovam a alternativa: (1) margem com o menor q_s da lista abaixo de 1 e
    (2) força final do tirante pelo método da viga sobre apoio elástico acima de T_adm (menor entre aço e bulbo)."""
    saida = []
    for li in r["linhas"]:
        if li["margem_pess"] < 1:
            saida.append(f"{li['nome']}: com o menor q_s da lista ({_v(li['qs_pess'])} kPa) a capacidade admissível fica em "
                         f"{_v(li['margem_pess'])} da carga de projeto")
    for li in r["linhas"]:
        T = ((w or {}).get("forcas_tirantes") or {}).get(li["nome"])
        Ta = min(li["T_adm_aco"], li["T_adm_bulbo"])
        if T and T > Ta * 1.0001:
            saida.append(f"{li['nome']}: força final pelo método da viga sobre apoio elástico {_v(round(T, 1))} kN acima de "
                         f"T_adm = {_v(Ta)} kN ({_v(round((T / Ta - 1) * 100, 1))} % a mais; "
                         f"{'bulbo' if li['T_adm_bulbo'] < li['T_adm_aco'] else 'aço'})")
    return saida


def custo(r, alt, par):
    comp = composicao(r, alt["s"], par)
    sub = [c[4] for c in comp]
    return {"tirantes": round(sum(sub[:4])), "longarina": round(sub[4]), "estaca": round(sub[5]),
            "armadura_extra": round(sub[6]), "viga_topo": round(sum(sub[7:])), "total": round(sum(sub))}
