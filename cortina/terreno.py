"""Configurações do terreno atrás da cortina (como o quadro Terrain do GEO5), num módulo que não depende do resto do
app. Mesmo módulo do solo grampeado: lá a crista é a borda da face; aqui é o topo da cortina, em (0; 0).

O terreno começa na crista (x_c, 0) e vai para a direita (para trás da contenção). Cada tipo é uma sequência de
pontos relativos à crista (dx, dy) e uma inclinação final (dy/dx) que vale depois do último ponto até o contorno.
Ângulos em graus, positivos subindo para trás; o tipo "descendo e horizontal" desce.

Uso:
    from cortina import terreno as T
    pts = T.perfil(p, xc, xmax)        # [(x, y), ...] depois da crista, terminando em x = xmax
    T.descricao(p)                     # texto para a memória
    T.erros(p)                         # conferência dos dados

Campos usados de p: terreno_tipo, omega, h_omega, terreno_a, berma_b, omega2, h_omega2, terreno_pts.
A interface tem o par em interface/terrenos.js (figuras para escolher o tipo e o mesmo perfil para o croqui).
"""
from __future__ import annotations

import math

HORIZONTAL = "horizontal"
INCLINADO = "inclinado sem fim"
INCL_HORIZ = "inclinado e horizontal"
HORIZ_INCL = "horizontal, inclinado e horizontal"
BERMA = "dois taludes com berma"
DESCENDO = "descendo e horizontal"
POLIGONAL = "poligonal (pontos)"

TIPOS = {   # tipo: (campos que ele usa, explicação curta)
    HORIZONTAL: ((), "terreno horizontal na cota da crista"),
    INCLINADO: (("omega",), "talude com inclinação ω subindo a partir da crista até o contorno do modelo"),
    INCL_HORIZ: (("omega", "h_omega"), "talude com inclinação ω até a altura h, depois horizontal"),
    HORIZ_INCL: (("terreno_a", "omega", "h_omega"),
                 "horizontal por a, talude com inclinação ω até a altura h, depois horizontal"),
    BERMA: (("omega", "h_omega", "berma_b", "omega2", "h_omega2"),
            "talude ω até h, berma de largura b, segundo talude ω2 até mais h2, depois horizontal"),
    DESCENDO: (("omega", "h_omega"), "terreno descendo com inclinação ω por uma altura h, depois horizontal"),
    POLIGONAL: (("terreno_pts",), "pontos (distância da crista; cota) informados, horizontal depois do último"),
}
CAMPOS = sorted({c for cs, _ in TIPOS.values() for c in cs})


def usa(campo):
    """Tipos que usam um campo (para o 'se' do formulário)."""
    return [t for t, (cs, _) in TIPOS.items() if campo in cs]


def tipo_de(p):
    """Tipo do terreno; projetos antigos só com ω > 0 viram 'inclinado e horizontal'."""
    t = p.get("terreno_tipo")
    if t in TIPOS:
        return t
    return INCL_HORIZ if (p.get("omega") or 0) > 0 else HORIZONTAL


def pontos_texto(txt):
    """'2 0; 6 2; 12 2' → [(2, 0), (6, 2), (12, 2)] (vírgula decimal aceita)."""
    out = []
    for par in str(txt or "").split(";"):
        v = par.replace(",", ".").split()
        if not v:
            continue
        if len(v) != 2:
            raise ValueError(f"ponto {par.strip()!r}: escreva a distância e a cota separadas por espaço")
        out.append((float(v[0]), float(v[1])))
    return out


def relativos(p):
    """Pontos relativos à crista (sem a própria crista) e inclinação final dy/dx."""
    t = tipo_de(p)
    tg = lambda a: math.tan(math.radians(a))
    om, h = p.get("omega") or 0.0, p.get("h_omega") or 0.0
    if t == HORIZONTAL or (t != POLIGONAL and om <= 0):
        return [], 0.0
    if t == INCLINADO:
        return [], tg(om)
    if t == INCL_HORIZ:
        return [(h / tg(om), h)], 0.0
    if t == HORIZ_INCL:
        a = p.get("terreno_a") or 0.0
        return [(a, 0.0), (a + h / tg(om), h)], 0.0
    if t == BERMA:
        x1 = h / tg(om)
        b, om2, h2 = p.get("berma_b") or 0.0, p.get("omega2") or 0.0, p.get("h_omega2") or 0.0
        pts = [(x1, h), (x1 + b, h)]
        if om2 > 0 and h2 > 0:
            pts.append((x1 + b + h2 / tg(om2), h + h2))
        return pts, 0.0
    if t == DESCENDO:
        return [(h / tg(om), -h)], 0.0
    return [q for q in pontos_texto(p.get("terreno_pts")) if q[0] > 0], 0.0


def perfil(p, xc, xmax):
    """Pontos absolutos depois da crista (x_c, 0), cortados no contorno x = xmax (o último fica em xmax)."""
    rel, m = relativos(p)
    out, xa, ya = [], xc, 0.0
    for dx, dy in rel:
        x, y = xc + dx, dy
        if x >= xmax - 1e-6:
            y = ya + (y - ya) * (xmax - xa) / (x - xa) if x > xa else y
            out.append((round(xmax, 6), round(y, 6)))
            return out
        if x > xa + 1e-9 or abs(y - ya) > 1e-9:
            out.append((round(x, 6), round(y, 6)))
        xa, ya = x, y
    out.append((round(xmax, 6), round(ya + m * (xmax - xa), 6)))
    return out


def cota_max(p, xc, xmax):
    return max([0.0] + [y for _, y in perfil(p, xc, xmax)])


def omega_equivalente(p, xc, x, pts=None):
    """Inclinação média (graus) do terreno entre a crista e a abscissa x, e a cota nesse ponto (para empuxos)."""
    pts = [(xc, 0.0)] + (pts or perfil(p, xc, max(x, xc + 1e-3) + 1.0))
    y = pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 - 1e-9 <= x <= x1 + 1e-9:
            y = y0 if x1 - x0 < 1e-12 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
            break
    return (math.degrees(math.atan2(y, x - xc)) if x > xc + 1e-9 else 0.0), y


def descricao(p):
    t = tipo_de(p)
    b = lambda v, n=2: f"{v:.{n}f}".replace(".", ",")
    if t == HORIZONTAL:
        return "terreno horizontal atrás da crista"
    om, h = p.get("omega") or 0.0, p.get("h_omega") or 0.0
    if t == INCLINADO:
        return f"terreno inclinado atrás da crista com ω = {b(om, 1)}° até o contorno do modelo"
    if t == INCL_HORIZ:
        return f"talude acima da crista com ω = {b(om, 1)}° até {b(h)} m, depois horizontal"
    if t == HORIZ_INCL:
        return (f"terreno horizontal por {b(p.get('terreno_a') or 0)} m a partir da crista, talude com ω = {b(om, 1)}° "
                f"até {b(h)} m, depois horizontal")
    if t == BERMA:
        return (f"talude com ω = {b(om, 1)}° até {b(h)} m, berma de {b(p.get('berma_b') or 0)} m, segundo talude com "
                f"ω2 = {b(p.get('omega2') or 0, 1)}° por mais {b(p.get('h_omega2') or 0)} m, depois horizontal")
    if t == DESCENDO:
        return f"terreno descendo atrás da crista com ω = {b(om, 1)}° por {b(h)} m, depois horizontal"
    pts = "; ".join(f"({b(x)}; {b(y)})" for x, y in relativos(p)[0])
    return f"terreno poligonal atrás da crista, pontos (distância da crista; cota) em m: {pts}; horizontal depois"


def erros(p):
    t = tipo_de(p)
    out = []
    if t == POLIGONAL:
        try:
            pts = pontos_texto(p.get("terreno_pts"))
        except ValueError as e:
            return [f"terreno poligonal: {e}"]
        if not pts:
            out.append("terreno poligonal: informe pelo menos um ponto (distância da crista e cota)")
        xs = [x for x, _ in pts]
        if any(x <= 0 for x in xs):
            out.append("terreno poligonal: as distâncias são medidas da crista para trás e devem ser maiores que 0")
        if any(b <= a for a, b in zip(xs, xs[1:])):
            out.append("terreno poligonal: as distâncias devem crescer de um ponto para o seguinte")
    elif t != HORIZONTAL:
        if (p.get("omega") or 0) <= 0:
            out.append("terreno: a inclinação ω deve ser maior que 0 (ou escolha terreno horizontal)")
        if t in (INCL_HORIZ, HORIZ_INCL, BERMA, DESCENDO) and (p.get("h_omega") or 0) <= 0:
            out.append("terreno: a altura h do talude deve ser maior que 0")
        if t == BERMA and ((p.get("omega2") or 0) <= 0 or (p.get("h_omega2") or 0) <= 0):
            out.append("terreno: o segundo talude precisa de ω2 > 0 e h2 > 0")
    return out
