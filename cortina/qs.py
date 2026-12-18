"""Atrito lateral do bulbo (q_s): correlações de pré-dimensionamento.

    Ortigão (1997)       q_s = 50 + 7,5·N_SPT
    Falconi (2005)       q_s = 10·N_SPT
    Costa Nunes (1987)   q_s = c' + σ'_r·tan φ'      σ'_r = max(σ'_v; f_r · p_inj)
    minimo               o menor dos três (conservador)
    número               q_s adotado pelo usuário (kPa), ex.: valor do ensaio de qualificação

N_SPT: perfil da sondagem (interpolado; abaixo do último ensaio vale o último N) ou, sem perfil, o N médio
da camada. Limitado a N_max. Todos os q_s são limitados a qs_max. Unidades kPa.
"""
from __future__ import annotations

import math

OPCOES = {
    "ortigao": {"rotulo": "Ortigão (1997)", "texto": "q_s = 50 + 7,5·N_SPT",
                "obs": "Correlação linear da prática brasileira para tirantes injetados."},
    "falconi": {"rotulo": "Falconi (2005)", "texto": "q_s = 10·N_SPT",
                "obs": "Correlação linear simplificada para solos brasileiros."},
    "costa_nunes": {"rotulo": "Costa Nunes (1987)", "texto": "q_s = c' + σ'_r·tan φ'",
                    "obs": "Método indireto (Mohr-Coulomb) com a pressão residual efetiva da injeção σ'_r."},
}


def qs_ortigao(N):
    return 50.0 + 7.5 * N


def qs_falconi(N):
    return 10.0 * N


def qs_costa_nunes(c, phi, sigma_r):
    return c + sigma_r * math.tan(math.radians(phi))


def rotulo(metodo):
    if isinstance(metodo, (int, float)):
        return f"{metodo:.0f} kPa (adotado)"
    if metodo == "minimo":
        return "menor entre Ortigão, Falconi e Costa Nunes"
    return OPCOES[metodo]["rotulo"]


def n_spt(z, camada, atr):
    """N_SPT na profundidade z: interpolado no perfil da sondagem ou o N médio da camada."""
    perfil = atr.get("NSPT_perfil")
    nmax = atr.get("N_max", 50)
    if not perfil:
        if not camada.get("NSPT"):
            raise ValueError(f"camada {camada.get('nome')}: sem N_SPT e sem sondagem para o q_s pelo N")
        return min(camada["NSPT"], nmax)
    pts = sorted(perfil)
    if z <= pts[0][0]:
        return min(pts[0][1], nmax)
    for (z1, n1), (z2, n2) in zip(pts[:-1], pts[1:]):
        if z1 <= z <= z2:
            return min(n1 + (n2 - n1) * (z - z1) / (z2 - z1), nmax)
    return nmax if atr.get("abaixo_impenetravel") else min(pts[-1][1], nmax)


def sigma_r(sv, atr):
    return max(sv, atr["sigma_r"])


def qs_ponto(metodo, camada, sv, atr, z):
    if isinstance(metodo, (int, float)):
        return float(metodo)
    if metodo == "ortigao":
        q = qs_ortigao(n_spt(z, camada, atr))
    elif metodo == "falconi":
        q = qs_falconi(n_spt(z, camada, atr))
    elif metodo == "costa_nunes":
        q = qs_costa_nunes(camada["c"], camada["phi"], sigma_r(sv, atr))
    elif metodo == "minimo":
        q = min(qs_ponto(k, camada, sv, atr, z) for k in OPCOES)
    else:
        raise ValueError(f"método de q_s desconhecido: {metodo!r} (use ortigao, falconi, costa_nunes, minimo ou um número)")
    return min(q, atr.get("qs_max", 1e9))


def qs_bulbo(metodo, perfil, z_cabeca, alfa, L_livre, L_bulbo, atr, n=10):
    """Média de q_s ao longo do bulbo (n pontos) e o detalhe no ponto médio."""
    a = math.radians(alfa)
    vals = []
    for k in range(n):
        z = z_cabeca + (L_livre + (k + 0.5) * L_bulbo / n) * math.sin(a)
        vals.append(qs_ponto(metodo, perfil.mat(z), perfil.sv(z), atr, z))
    zm = z_cabeca + (L_livre + L_bulbo / 2) * math.sin(a)
    m, sv = perfil.mat(zm), perfil.sv(zm)
    det = {"z_medio": round(zm, 2), "solo": m["nome"], "N": round(n_spt(zm, m, atr), 1), "sv": round(sv, 1),
           "sr": round(sigma_r(sv, atr), 1), "c": m["c"], "phi": m["phi"],
           "q_ortigao": round(min(qs_ortigao(n_spt(zm, m, atr)), atr.get("qs_max", 1e9)), 1),
           "q_falconi": round(min(qs_falconi(n_spt(zm, m, atr)), atr.get("qs_max", 1e9)), 1),
           "q_costa": round(min(qs_costa_nunes(m["c"], m["phi"], sigma_r(sv, atr)), atr.get("qs_max", 1e9)), 1)}
    return sum(vals) / len(vals), det


def qs_por_camada(metodo, perfil, z_cabeca, alfa, L_livre, L_bulbo, atr, n=40):
    """q_s médio do trecho do bulbo dentro de cada camada: {índice da camada: (q_s médio, comprimento do trecho)}.
    Usado na aderência 'Material Dependent' do Slide (um valor por solo)."""
    a = math.radians(alfa)
    acc = {}
    for k in range(n):
        z = z_cabeca + (L_livre + (k + 0.5) * L_bulbo / n) * math.sin(a)
        m = perfil.mat(z)
        acc.setdefault(m["i"], []).append(qs_ponto(metodo, m, perfil.sv(z), atr, z))
    return {i: (sum(v) / len(v), L_bulbo * len(v) / n) for i, v in acc.items()}
