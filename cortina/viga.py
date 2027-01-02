"""Deslocamento e momento da cortina por método da viga sobre apoio elástico-plástico (método do coeficiente de reação).

Estimativa rápida, feita para TODA alternativa (inclusive no Slide, que não calcula deslocamento):
- estaca = viga de Euler-Bernoulli com EI por metro de cortina, do topo até a ponta (H + ficha);
- solo dos dois lados = molas horizontais com k_h (Schmitt, 1995: k_h = 2,1 · Eoed^(4/3) / EI^(1/3)),
  partindo do estado em repouso (K0 = 1 − sen φ) e limitadas pelos empuxos ativo e passivo de Rankine:
      atrás:  p = σ0 − k_h·u, com σa ≤ p ≤ σp      na frente (abaixo do fundo): p = σ0 + k_h·u, com σa ≤ p ≤ σp
- empuxo d'água líquido (atrás − frente) como carga;
- tirantes = molas com k = n · EA_cordoalha · cos²α / (L_livre · s) e a protensão P0 = F_prot · cos α / s;
- viga de coroamento (quando há viga e o vão entre pontos travados foi informado) = mola horizontal no topo.
Análise da situação final (uma etapa só): não reproduz a sequência construtiva. Serve para comparar
alternativas e dar a ordem de grandeza do deslocamento; o valor de projeto é o do PLAXIS.
u > 0 = deslocamento para o lado escavado. Unidades kN, m, kPa.
"""
from __future__ import annotations

import math

import numpy as np


def calcular(perfil, r, alt, par, kh_camadas, dz=0.1, detalhe=False):
    """kh_camadas: lista de k_h (kN/m³) por camada (entrada.derivados()['camadas'][i]['kh']).
    detalhe=True devolve também as pressões em cada nó (para os gráficos de empuxo)."""
    H, D = r["H"], r["D"]
    L = H + D
    n_el = max(int(round(L / dz)), 10)
    dz = L / n_el
    zs = np.linspace(0.0, L, n_el + 1)
    nn = len(zs)
    EI = par["EI_parede"]
    trib = np.full(nn, dz)
    trib[0] = trib[-1] = dz / 2

    # estados iniciais e limites
    s0r, sar, spr, s0e, sae, spe, kk, agua = (np.zeros(nn) for _ in range(8))
    for i, z in enumerate(zs):
        m = perfil.mat(min(z + 1e-6, L))
        ka, kp = perfil.K(m["phi"])
        kat = perfil.ka_atras(m["phi"])           # atrás: com o ω equivalente do terreno
        k0 = 1 - math.sin(math.radians(m["phi"]))
        c = m["c"]
        sv = perfil.sv(z)
        sar[i] = perfil.ativo(kat, sv, c)         # com o empuxo mínimo, igual ao da triagem
        s0r[i] = max(max(k0, kat) * sv, sar[i])
        spr[i] = kp * sv + 2 * c * math.sqrt(kp)
        if z >= H - 1e-9:
            sve = perfil.sv_integral(H, z, "frente")
            s0e[i] = k0 * sve
            sae[i] = max(ka * sve - 2 * c * math.sqrt(ka), 0.0)
            spe[i] = kp * sve + 2 * c * math.sqrt(kp)
        kk[i] = kh_camadas[m["i"]]
        agua[i] = perfil.u_atras(z) - perfil.u_frente(z)
    frente = zs >= H - 1e-9

    # rigidez da viga
    ndof = 2 * nn
    Kb = np.zeros((ndof, ndof))
    l = dz
    ke = EI / l ** 3 * np.array([[12, 6 * l, -12, 6 * l], [6 * l, 4 * l * l, -6 * l, 2 * l * l],
                                 [-12, -6 * l, 12, -6 * l], [6 * l, 2 * l * l, -6 * l, 4 * l * l]])
    for e in range(n_el):
        idx = [2 * e, 2 * e + 1, 2 * e + 2, 2 * e + 3]
        Kb[np.ix_(idx, idx)] += ke

    # tirantes
    a = math.radians(alt["alfa"])
    anc = []
    for li in r["linhas"]:
        i = int(round(li["z"] / dz))
        ka_ = li.get("EA", li["n_cord"] * par["EA_cordoalha"]) * math.cos(a) ** 2 / (li["L_livre"] * alt["s"])
        P0 = li["protensao"] * math.cos(a) / alt["s"]
        anc.append((li["nome"], i, ka_, P0))

    # viga de coroamento como mola horizontal no topo (só com viga e vão informado)
    k_topo = float(par.get("k_viga") or 0.0) if alt.get("viga_topo") else 0.0

    est_r = np.zeros(nn, dtype=int)      # 0 elástico, -1 ativo, +1 passivo
    est_e = np.zeros(nn, dtype=int)
    u = np.zeros(nn)
    for it in range(200):
        K = Kb.copy()
        F = np.zeros(ndof)
        for i in range(nn):
            t = trib[i]
            if est_r[i] == 0:
                K[2 * i, 2 * i] += kk[i] * t
                F[2 * i] += s0r[i] * t
            else:
                F[2 * i] += (sar[i] if est_r[i] < 0 else spr[i]) * t
            F[2 * i] += agua[i] * t
            if frente[i]:
                if est_e[i] == 0:
                    K[2 * i, 2 * i] += kk[i] * t
                    F[2 * i] -= s0e[i] * t
                else:
                    F[2 * i] -= (sae[i] if est_e[i] < 0 else spe[i]) * t
        for _, i, ka_, P0 in anc:
            K[2 * i, 2 * i] += ka_
            F[2 * i] -= P0
        K[0, 0] += k_topo
        try:
            d = np.linalg.solve(K, F)
        except np.linalg.LinAlgError:
            return None
        u = d[0::2]
        pr = s0r - kk * u
        pe = s0e + kk * u
        nr = np.where(pr < sar, -1, np.where(pr > spr, 1, 0))
        ne = np.where(pe < sae, -1, np.where(pe > spe, 1, 0))
        ne[~frente] = 0
        if np.array_equal(nr, est_r) and np.array_equal(ne, est_e):
            break
        est_r, est_e = nr, ne
    convergiu = it < 199
    # momentos nos nós (média das extremidades dos elementos)
    M = np.zeros(nn)
    V = np.zeros(nn)
    cont = np.zeros(nn)
    for e in range(n_el):
        idx = [2 * e, 2 * e + 1, 2 * e + 2, 2 * e + 3]
        f = ke @ d[idx]
        M[e] += -f[1]
        M[e + 1] += f[3]
        V[e] += f[0]
        V[e + 1] += -f[2]
        cont[e] += 1
        cont[e + 1] += 1
    M /= cont
    V /= cont
    forcas = {}
    for nome, i, ka_, P0 in anc:
        Fh = P0 + ka_ * u[i]
        forcas[nome] = round(float(Fh) * alt["s"] / math.cos(a), 1)
    i_max = int(np.argmax(np.abs(u)))
    sob_passivo = [round(float(z), 2) for z, e in zip(zs, est_e) if e > 0]
    return {"z": [round(float(z), 3) for z in zs], "u_mm": [round(float(x) * 1000, 2) for x in u],
            "M": [round(float(x), 2) for x in M], "V": [round(float(x), 2) for x in V],
            "u_max_mm": round(float(abs(u[i_max])) * 1000, 2), "z_u_max": round(float(zs[i_max]), 2),
            "u_topo_mm": round(float(u[0]) * 1000, 2),
            "delta_H_pct": round(float(abs(u[i_max])) / H * 100, 3),
            "M_max_m": round(float(np.max(np.abs(M))), 1),
            "M_max_estaca": round(float(np.max(np.abs(M))) * par["s_estaca"], 1),
            "forcas_tirantes": forcas, "convergiu": convergiu,
            "k_viga": round(k_topo, 1), "reacao_viga_kN_m": round(k_topo * float(u[0]), 2), "iteracoes": it + 1,
            "passivo_esgotado_ate": max(sob_passivo) if sob_passivo else None,
            **({"pressoes": _pressoes(zs, frente, est_r, est_e, pr, pe, s0r, sar, spr, s0e, sae, spe, agua)}
               if detalhe else {})}


def _pressoes(zs, frente, est_r, est_e, pr, pe, s0r, sar, spr, s0e, sae, spe, agua):
    """Pressões horizontais efetivas (kPa) em cada nó na situação final: mobilizada atrás e na frente (com o estado
    de cada mola), repouso, ativo e passivo de Rankine dos dois lados, e água líquida (atrás − frente)."""
    atras = np.where(est_r == 0, pr, np.where(est_r < 0, sar, spr))
    fr = np.where(est_e == 0, pe, np.where(est_e < 0, sae, spe))
    fr = np.where(frente, fr, np.nan)

    def L(x):
        return [None if not np.isfinite(v) else round(float(v), 2) for v in x]
    return {"z": L(zs), "atras": L(atras), "frente": L(fr), "repouso_atras": L(s0r), "ativo_atras": L(sar),
            "passivo_atras": L(spr), "repouso_frente": L(np.where(frente, s0e, np.nan)),
            "passivo_frente": L(np.where(frente, spe, np.nan)), "ativo_frente": L(np.where(frente, sae, np.nan)),
            "agua": L(agua), "estado_atras": [int(x) for x in est_r], "estado_frente": [int(x) for x in est_e]}
