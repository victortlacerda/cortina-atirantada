"""Perfil de solo do projeto: camadas horizontais, NA atrás da cortina e rebaixado no lado escavado.

Profundidade z positiva para baixo a partir do terreno atrás da cortina (topo da cortina).
Tensões em kPa. Abaixo do NA usa o peso submerso (γsat − γw).
"""
from __future__ import annotations

import math

from .entrada import GAMMA_W
from . import terreno as T

DZ = 0.01


def omega_cunha(p):
    """Terreno inclinado atrás da cortina no cálculo manual: ω equivalente = inclinação média do terreno entre o
    topo da cortina e a largura da cunha ativa de Rankine na superfície, b = H · tan(45° − φ'm/2) (φ'm = média de
    φ' de 0 a H, pela espessura). Terreno descendo (ω < 0): ω = 0, a favor da segurança."""
    H, z, soma = p["H"], 0.0, 0.0
    for cm in p["camadas"]:
        e = max(min(cm["espessura"], H - z), 0.0)
        soma += cm["phi"] * e
        z += cm["espessura"]
    if z < H:
        soma += p["camadas"][-1]["phi"] * (H - z)
    phi_m = soma / H
    b = H * math.tan(math.radians(45 - phi_m / 2))
    om_raw, y_b = T.omega_equivalente(p, 0.0, b)
    phis = [cm["phi"] for cm in p["camadas"]]
    om = max(om_raw, 0.0)
    invalido = om >= min(phis) - 0.5          # Rankine com talude só existe com ω < φ'
    return {"phi_m": phi_m, "b": b, "omega_bruto": om_raw, "y_b": y_b, "omega": 0.0 if invalido else om,
            "rankine_invalido": invalido, "tipo": T.tipo_de(p), "descricao": T.descricao(p), "phi_min": min(phis),
            "ingremes": trechos_ingremes(p)}


def _br(v, n):
    return f"{v:.{n}f}".replace(".", ",")


def trechos_ingremes(p):
    """Trechos do terreno atrás da cortina mais inclinados que o φ' do solo em que estão (acima do topo da cortina,
    a camada 1): sem coesão, esse talude não para em pé sozinho. O cálculo manual não verifica essa ruptura local
    (acima dos tirantes); ela aparece na estabilidade global do programa."""
    ter = [(0.0, 0.0)] + T.perfil(p, 0.0, 6 * p["H"] + 50)
    out = []
    for (x0, y0), (x1, y1) in zip(ter, ter[1:]):
        if x1 <= x0 or abs(y1 - y0) < 1e-9:
            continue
        ang = math.degrees(math.atan(abs(y1 - y0) / (x1 - x0)))
        zm, z = max(-(y0 + y1) / 2, 0.0), 0.0
        cam = p["camadas"][-1]
        for cm in p["camadas"]:
            z += cm["espessura"]
            if zm < z:
                cam = cm
                break
        if ang > cam["phi"] + 1e-6:
            out.append({"x0": x0, "x1": x1, "y0": y0, "y1": y1, "angulo": ang, "phi": cam["phi"], "camada": cam["nome"],
                        "texto": f"trecho do terreno de x = {_br(x0, 2)} a {_br(x1, 2)} m inclinado {_br(ang, 1)}° > "
                                 f"φ' = {_br(cam['phi'], 1)}° ({cam['nome']})"})
    return out


class Perfil:
    def __init__(self, p, q=None):
        self.p = p
        self.camadas = []
        z = 0.0
        for i, cm in enumerate(p["camadas"]):
            d = dict(cm)
            d["i"] = i
            d["gamma_sat"] = cm["gamma_sat"]
            d["z_topo"], d["z_base"] = z, z + cm["espessura"]
            z += cm["espessura"]
            self.camadas.append(d)
        self.camadas[-1]["z_base"] = 1e9          # a última camada vai até o fundo
        self.H = p["H"]
        self.zw = p["zw"]
        self.zwe = max(p["zw"], p["H"])           # lado escavado: rebaixado até o fundo
        self.q = p["q"] if q is None else q
        self._sv_cache = {}
        self.terreno = omega_cunha(p)
        self.omega = self.terreno["omega"]
        self.horizontal = self.terreno["tipo"] == T.HORIZONTAL
        self.f_terreno = 1.0          # fator da cunha de tentativa (definido em culmann())
        self.k_min = float(p.get("sigma_a_min", 0.20) or 0.0)   # σ'a,min = k_min · σ'v (como no GEO5)
        self.culmann_res = None
        if not self.horizontal:
            self.culmann()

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

    def ka_atras(self, phi, omega=None):
        """Ka horizontal atrás da cortina. Terreno horizontal: Rankine, tan²(45 − φ/2). Terreno inclinado (ω
        equivalente > 0): Coulomb com parede vertical lisa (δ = 0, empuxo horizontal), como no GEO5 (Active earth
        pressure calculation: Coulomb, δ = 0): Ka = cos²φ / [1 + √(sen φ · sen(φ − ω) / cos ω)]². Com δ = 0 e ω = 0
        é igual ao Rankine. (O Rankine com talude, Ka·cos ω, sai até 10% menor; foi trocado em 22/12/2026 depois da
        comparação com o Sheeting Check.)"""
        om = self.omega if omega is None else omega
        if om <= 0:
            return self.K(phi)[0]
        f, o = math.radians(phi), math.radians(om)
        return math.cos(f) ** 2 / (1 + math.sqrt(max(math.sin(f) * math.sin(f - o), 0.0) / math.cos(o))) ** 2

    def sigma_a(self, z):
        m = self.mat(z + 1e-9)
        ka = self.ka_atras(m["phi"])
        sv = self.sv(z)
        return self.ativo(ka, sv, m["c"])

    def ativo(self, ka, sv, c):
        """σ'a = f·máx(Ka·σ'v − 2c'√Ka; 0), nunca menor que k_min·σ'v (σ'v já com a sobrecarga). Todas as contas de
        empuxo ativo atrás da cortina (ficha, momento, método da viga sobre apoio elástico e memória) usam esta função."""
        return max(self.f_terreno * max(ka * sv - 2 * c * math.sqrt(ka), 0.0), self.k_min * sv)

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
            _, kp = self.K(m["phi"])
            ka = self.ka_atras(m["phi"])
            zs.append(z)
            sa.append(self.ativo(ka, self.q + sv, m["c"]))
            sp.append(kp * svp + 2 * m["c"] * math.sqrt(kp) if z >= self.H - 1e-9 else 0.0)
            uw.append(self.u_atras(z) - self.u_frente(z))
            sv += self.gam(z + DZ / 2) * DZ
            if z >= self.H - 1e-9:
                svp += self.gam(z + DZ / 2, "frente") * DZ
            z = round(z + DZ, 6)
        return zs, sa, sp, uw

    # ------------------------------------------------------------ terreno qualquer: cunha de tentativa
    def culmann(self):
        """Conferência do empuxo com o terreno real (cunha de tentativa de Coulomb/Culmann, parede lisa δ = 0): para
        cada ângulo θ do plano de ruptura que sai do pé da escavação (0; −H), a cunha entre a cortina, o plano e o
        terreno tem peso efetivo W' (γ acima do NA, γ_sub abaixo; terreno acima do topo com o γ da camada 1) e
        P(θ) = (W' + q · b) · tan(θ − φ'm) − c'm · L' · cos φ'm / cos(θ − φ'm), com b a largura da cunha na
        superfície e L' o comprimento do plano abaixo da trinca de tração z_c = 2c'm / (γ1 · √Ka(φ'm)) (a coesão
        não age na trinca, como no diagrama, que corta a tração). P'a,C = máx P(θ). f = máx(1; P'a,C / P'a), com P'a
        a área do diagrama pelo ω equivalente; f multiplica o diagrama. Conferido em 22/12/2026 com o Sheeting Check
        do GEO5 (Coulomb, terreno de forma geral) em 4 terrenos: o manual ficou entre 0,97 e 1,03 do GEO5."""
        p, H = self.p, self.H
        z, sphi, sc = 0.0, 0.0, 0.0
        for cm in p["camadas"]:
            e = max(min(cm["espessura"], H - z), 0.0)
            sphi += cm["phi"] * e
            sc += cm["c"] * e
            z += cm["espessura"]
        if z < H:
            sphi += p["camadas"][-1]["phi"] * (H - z)
            sc += p["camadas"][-1]["c"] * (H - z)
        phi, c = sphi / H, sc / H
        xmax = 6 * H + 50
        ter = [(0.0, 0.0)] + T.perfil(p, 0.0, xmax)

        def yt(x):
            for (x0, y0), (x1, y1) in zip(ter, ter[1:]):
                if x0 - 1e-9 <= x <= x1 + 1e-9 and x1 > x0:
                    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
            return ter[-1][1]
        g1 = p["camadas"][0]["gamma"]

        def coluna(x, yb):
            """Peso efetivo da coluna de solo de largura unitária entre y = yb e o terreno em x."""
            ytop = yt(x)
            if ytop <= yb:
                return 0.0
            w = g1 * max(ytop - max(yb, 0.0), 0.0) if ytop > 0 else 0.0
            za, zb = max(-ytop, 0.0), -yb
            if zb > za:
                w += self.sv_integral(za, zb)
            return w
        melhor = None
        q = self.q
        ka_m = math.tan(math.radians(45 - phi / 2)) ** 2
        zc = 2 * c / (g1 * math.sqrt(ka_m)) if c > 0 else 0.0     # profundidade da trinca de tração
        for k in range(1, 180):
            th = math.radians(phi + (90 - phi) * k / 180)
            if th <= math.radians(phi) + 1e-6:
                continue
            t = math.tan(th)
            # saída do plano y = −H + x·tan θ no terreno
            x, dx = 0.0, max(H / 400, 0.01)
            while x < xmax and -H + x * t < yt(x):
                x += dx
            b = x
            n = max(int(b / dx), 1)
            W = sum(coluna((i + 0.5) * b / n, -H + (i + 0.5) * b / n * t) * b / n for i in range(n))
            L = math.hypot(b, b * t)
            Le = max(L - zc / math.sin(th), 0.0)              # coesão só abaixo da trinca de tração
            Pth = (W + q * b) * math.tan(th - math.radians(phi)) - c * Le * math.cos(math.radians(phi)) / math.cos(th - math.radians(phi))
            if melhor is None or Pth > melhor["P"]:
                melhor = {"P": Pth, "theta": math.degrees(th), "b": b, "W": W, "L": L}
        # P'a do diagrama pelo ω equivalente (camada a camada, sem o fator)
        zz, Pr, sv = 0.0, 0.0, 0.0
        while zz < H - 1e-9:
            m = self.mat(zz + DZ / 2)
            ka = self.ka_atras(m["phi"])
            Pr += max(ka * (self.q + sv + self.gam(zz + DZ / 2) * DZ / 2) - 2 * m["c"] * math.sqrt(ka), 0.0) * DZ
            sv += self.gam(zz + DZ / 2) * DZ
            zz += DZ
        melhor.update({"phi_m": phi, "c_m": c, "Pa_rankine": Pr, "z_trinca": zc, "sem_equilibrio": melhor["b"] >= xmax - 1e-6})
        self.f_terreno = max(1.0, melhor["P"] / Pr) if Pr > 1e-9 else 1.0
        melhor["f"] = self.f_terreno
        self.culmann_res = melhor
        return melhor
