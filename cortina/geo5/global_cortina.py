"""Estabilidade global da cortina atirantada no GEO5 Slope Stability (última etapa: escavação até H com todos os
tirantes). Monta o `modelo` de talude.py a partir do caso do Sheeting Check (sheeting.caso_geo5).

* contorno: a mesma regra do app (frente a max(k·H; 15 m), atrás a max(L_h + H; k·H; 30 m), fundo a
  max(k·H; H + D + max(H; 6 m)), k da entrada "contorno do modelo");
* cortina: "antislide pile" com a resistência ao cisalhamento V da estaca do app, espaçamento e diâmetro do app;
* tirantes: força = capacidade admissível (menor entre aço e bulbo), como o Slide no modo ativo do app;
* água: NA atrás no zw, rebaixado até o fundo na frente (igual ao PLAXIS e ao Slide do app);
* busca: Spencer, superfície circular e poligonal, com a otimização do GEO5. A superfície inicial (círculo pelo
  fundo da escavação e pelo terreno atrás dos bulbos) é só o ponto de partida da otimização.
"""
from __future__ import annotations

import math


def _contorno(p, H, D, Lh):
    if p.get("contorno_modo") == "múltiplos de H":
        kl, kf = p["contorno_lateral_H"], p["contorno_fundo_H"]
        return -kl * H, -(H + D + kf * H), Lh + kl * H
    k = p.get("plaxis_contorno_H")
    if k is None:                                  # campo do PLAXIS: no GEO5 vale o mesmo padrão do app
        from ..entrada import POR_CHAVE
        k = POR_CHAVE["plaxis_contorno_H"]["padrao"]
    return -max(k * H, 15.0), -max(k * H, H + D + max(H, 6.0)), max(Lh + H, k * H, 30.0)


def modelo_global(p, caso, der):
    H, L, D = caso["H"], caso["L"], caso["D"]
    Lh = max((t["L_livre"] + t["L_bulbo"]) * math.cos(math.radians(t["alfa"])) for t in caso["tirantes"]) \
        if caso["tirantes"] else 0.0
    xmin, ymin, xmax = _contorno(p, H, D, Lh)
    X0, Zt = -xmin, -ymin                        # parede em x = X0, topo em z = Zt (fundo do modelo em z = 0)
    xr = xmax + X0
    from .. import terreno as TER                # terreno atrás da cortina, como na entrada (seção 2)
    terreno = [(0.0, Zt - H), (X0, Zt - H), (X0, Zt)] + [(round(X0 + x, 3), round(Zt + y, 3))
                                                         for x, y in TER.perfil(p, 0.0, xmax)]
    interfaces, atrib = [terreno], []
    zc = 0.0
    for k, c in enumerate(caso["camadas"]):
        zb = c["z"] + c["esp"]
        zmeio_d = (max(c["z"], 0.0) + min(zb, L + 5)) / 2
        if k < len(caso["camadas"]) - 1 and zb < Zt - 0.01:
            if zb < H - 1e-6:
                interfaces.append([(X0, Zt - zb), (xr, Zt - zb)])
            else:
                interfaces.append([(0.0, Zt - zb), (xr, Zt - zb)])
        atrib.append((X0 + 0.5 * (xr - X0), Zt - min((c["z"] + min(zb, Zt)) / 2, Zt - 0.1), k))
        zc = zb
    if caso["zw"] < Zt:
        zw = caso["zw"]
        agua = [(0.0, Zt - max(zw, H)), (X0, Zt - max(zw, H)), (X0, Zt - zw), (xr, Zt - zw)] if zw < H else \
            [(0.0, Zt - zw), (xr, Zt - zw)]
    else:
        agua = None
    sob = []
    if caso["q"] > 0 and caso["q_x1"] < xmax:
        x1, x2 = max(caso["q_x1"], 0.0), min(caso["q_x2"], xmax)
        sob.append({"x0": X0 + x1, "comprimento": x2 - x1, "q": caso["q"]})
    tir = [{"x": X0, "z": Zt - t["z"], "L_livre": t["L_livre"], "L_bulbo": t["L_bulbo"], "alfa": t["alfa"], "s": t["s"],
            "F": min(t["T_adm_aco"], t["T_adm_bulbo"])} for t in caso["tirantes"]]
    e = caso["estaca"]
    est = [{"x": X0, "z_topo": Zt, "L": L, "s": e["s"], "D": e["D"], "Vu": e["V"]}]
    # superfície inicial (só o ponto de partida da otimização do GEO5). Exigências do GEO5: centro acima do terreno e
    # das duas pontas e o arco inteiro dentro do solo. 1ª tentativa: círculo que entra no fundo da escavação a H/2 da
    # face e sai no terreno atrás dos bulbos (H/2 além da ponta), com o centro a H/2 acima do terreno. Se o arco sair
    # do solo (tirantes curtos ou cortina em balanço), 2ª: centro sobre a face, a H/2 acima do terreno, passando pelo
    # mesmo ponto do fundo.
    A = (X0 - 0.5 * H, Zt - H)

    def zter(x):                                  # cota do terreno (lado escavado: fundo; atrás: o terreno)
        if x < X0:
            return Zt - H
        pts = terreno[2:]
        for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
            if x0 - 1e-9 <= x <= x1 + 1e-9 and x1 > x0:
                return z0 + (z1 - z0) * (x - x0) / (x1 - x0)
        return pts[-1][1]
    ztop = max(z for _, z in terreno)

    def dentro(xc, zc, r, a0, a1):
        for i in range(1, 40):
            a = a0 + (a1 - a0) * i / 40
            x, z = xc + r * math.cos(a), zc + r * math.sin(a)
            if z > zter(x) + 1e-6:
                return False
        return True

    def arcos(xc, zc, r, C):
        a0, a1 = math.atan2(A[1] - zc, A[0] - xc), math.atan2(C[1] - zc, C[0] - xc)
        if a0 > a1:
            a0 -= 2 * math.pi
        return a0, a1

    xC = min(X0 + Lh + 0.5 * H, xr - 0.5)
    C = (xC, zter(xC))
    mx, mz = (A[0] + C[0]) / 2, (A[1] + C[1]) / 2
    dx, dz = C[0] - A[0], C[1] - A[1]
    n = math.hypot(dx, dz)
    ux, uz = -dz / n, dx / n                      # perpendicular, para cima
    t = (zter(mx) + 0.5 * H - mz) / uz
    xc, zcc = mx + ux * t, mz + uz * t
    r = math.hypot(A[0] - xc, A[1] - zcc)
    a0, a1 = arcos(xc, zcc, r, C)
    if not dentro(xc, zcc, r, a0, a1):
        xc, zcc = X0, ztop + 0.5 * H
        r = math.hypot(A[0] - xc, A[1] - zcc)
        x = X0                                    # saída: primeiro x atrás da cortina em que o arco chega ao terreno
        while x < min(xc + r, xr) - 0.05 and zcc - math.sqrt(max(r * r - (x - xc) ** 2, 0.0)) < zter(x):
            x += 0.05
        C = (x, zter(x))
        a0, a1 = arcos(xc, zcc, r, C)
    pol = [(xc + r * math.cos(a), zcc + r * math.sin(a))
           for a in [a0 + (a1 - a0) * i / 8 for i in range(9)]]
    pol = [(round(x, 2), round(z, 2)) for x, z in pol]
    pol[0], pol[-1] = (round(A[0], 2), round(A[1], 2)), (round(C[0], 2), round(C[1], 2))   # sobre o terreno
    analises = [{"superficie": "circular", "metodo": "Spencer", "circulo": (xc, zcc, r)},
                {"superficie": "poligonal", "metodo": "Spencer", "pontos": pol}]
    solos = [{"nome": c["nome"], "gamma": c["gamma"], "gamma_sat": c["gamma_sat"], "c": c["c"], "phi": c["phi"]}
             for c in caso["camadas"]]
    return {"solos": solos, "interfaces": interfaces, "atribuicoes": atrib, "agua": agua, "sobrecargas": sob,
            "tirantes": tir, "estacas": est, "analises": analises, "X0": X0, "Zt": Zt, "z_fundo": 0.0}
