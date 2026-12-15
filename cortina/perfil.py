"""Perfil de solo do projeto: camadas horizontais, NA atrás da cortina e rebaixado no lado escavado.

Profundidade z positiva para baixo a partir do terreno atrás da cortina (topo da cortina).
Tensões em kPa. Abaixo do NA usa o peso submerso (γsat − γw).
"""
from __future__ import annotations

import math

from .entrada import GAMMA_W

DZ = 0.01


class Perfil:
    def __init__(self, p, q=None):
        self.p = p
        self.camadas = []
        z = 0.0
        for i, cm in enumerate(p["camadas"]):
            d = dict(cm)
            d["i"] = i
            d["gamma_sat"] = cm.get("gamma_sat") or cm["gamma"]
            d["z_topo"], d["z_base"] = z, z + cm["espessura"]
            z += cm["espessura"]
            self.camadas.append(d)
        self.camadas[-1]["z_base"] = 1e9          # a última camada vai até o fundo
        self.H = p["H"]
        self.zw = p["zw"]
        self.zwe = max(p["zw"], p["H"])           # lado escavado: rebaixado até o fundo
        self.q = p["q"] if q is None else q
        self._sv_cache = {}

    # ------------------------------------------------------------ camadas
    def mat(self, z):
        for c in self.camadas:
            if z < c["z_base"] - 1e-9:
                return c
        return self.camadas[-1]

    def chave(self, z):
        return self.mat(z)["i"]

    def gam(self, z, lado="atras"):
        m = self.mat(z)
        zw = self.zw if lado == "atras" else self.zwe
        return m["gamma_sat"] - GAMMA_W if z > zw else m["gamma"]

    def sv(self, z):
        """σ'_v atrás da cortina na profundidade z, com a sobrecarga."""
        k = round(z, 2)
        if k not in self._sv_cache:
            self._sv_cache[k] = self.q + self.sv_integral(0.0, k)
        return self._sv_cache[k]

    def sv_integral(self, z0, z, lado="atras"):
        cortes = sorted({z0, z} | {c["z_base"] for c in self.camadas if z0 < c["z_base"] < z}
                        | ({self.zw} if z0 < self.zw < z and lado == "atras" else set())
                        | ({self.zwe} if z0 < self.zwe < z and lado != "atras" else set()))
        return sum(self.gam((a + b) / 2, lado) * (b - a) for a, b in zip(cortes[:-1], cortes[1:]))

    def u_atras(self, z):
        return GAMMA_W * max(z - self.zw, 0.0)

    def u_frente(self, z):
        return GAMMA_W * max(z - self.zwe, 0.0) if z >= self.H else 0.0

    @staticmethod
    def K(phi):
        ka = math.tan(math.radians(45 - phi / 2)) ** 2
        return ka, 1 / ka

    def sigma_a(self, z):
        m = self.mat(z + 1e-9)
        ka, _ = self.K(m["phi"])
        return max(ka * self.sv(z) - 2 * m["c"] * math.sqrt(ka), 0.0)

    def sigma_p(self, z):
        """Passivo bruto (sem FS) na frente da cortina, abaixo do fundo."""
        if z < self.H - 1e-9:
            return 0.0
        m = self.mat(z + 1e-9)
        _, kp = self.K(m["phi"])
        return kp * self.sv_integral(self.H, z, "frente") + 2 * m["c"] * math.sqrt(kp)

    def tabela(self, zmax):
        """Listas z, σ'a (atrás), σ'p bruto (frente, abaixo de H) e empuxo d'água líquido (atrás − frente)."""
        zs, sa, sp, uw = [], [], [], []
        sv, svp, z = 0.0, 0.0, 0.0
        while z <= zmax + 1e-9:
            m = self.mat(z + 1e-9)
            ka, kp = self.K(m["phi"])
            zs.append(z)
            sa.append(max(ka * (self.q + sv) - 2 * m["c"] * math.sqrt(ka), 0.0))
            sp.append(kp * svp + 2 * m["c"] * math.sqrt(kp) if z >= self.H - 1e-9 else 0.0)
            uw.append(self.u_atras(z) - self.u_frente(z))
            sv += self.gam(z + DZ / 2) * DZ
            if z >= self.H - 1e-9:
                svp += self.gam(z + DZ / 2, "frente") * DZ
            z = round(z + DZ, 6)
        return zs, sa, sp, uw
