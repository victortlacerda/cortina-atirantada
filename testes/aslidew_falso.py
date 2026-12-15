"""aslidew.exe falso: lê o .sli de um .slim e grava um .s01 sintético dentro dele (testes sem o Slide).

Imita os blocos do .s01 real do Slide 6.0 que o pacote lê (ver cortina/resultados.py). Os números são
inventados e determinísticos: servem só para testar o fluxo, nunca para engenharia.
Uso: python aslidew_falso.py modelo.slim     (sai com código 2, como o aslidew.exe real)
"""
import math
import re
import sys
import zipfile
from pathlib import Path

from shapely.geometry import LineString

NOMES = [(1, "ordinary/fellenius"), (2, "bishop simplified"), (4, "janbu simplified"), (256, "janbu corrected"),
         (8, "spencer"), (16, "corp of eng#1"), (32, "corp of eng#2"), (64, "lowe-karafiath"),
         (128, "gle/morgenstern-price")]
SUP_NC = [(9.0, 0.0), (3.0, -9.8), (-0.4, -14.3), (-7.0, -8.5)]     # parecida com a do Slide original


def main(slim):
    slim = Path(slim)
    with zipfile.ZipFile(slim) as z:
        membros = {n: z.read(n) for n in z.namelist()}
    nome_sli = next(n for n in membros if n.lower().endswith(".sli"))
    sli = membros[nome_sli].decode("utf-8").replace("\r\n", "\n")
    mask = int(re.search(r"(?m)^\s*methods:\s*(\d+)", sli).group(1))
    modo = int(re.search(r"(?m)^\s*mode:\s*(\d+)", sli).group(1))
    metodos = [n for v, n in NOMES if mask & v]
    tipos = {int(m.group(1)): dict(re.findall(r"(\w+): (\S+)", m.group(2)))
             for m in re.finditer(r"(?m)^\s*anchor(\d+) = (.*)$", sli)}
    sups = [(float(a), float(b), float(c), float(d), int(e)) for a, b, c, d, e in
            re.findall(r"(?m)^\s*\d+ x1: (\S+) y1: (\S+) x2: (\S+) y2: (\S+)\s+material: anchor(\d+)", sli)]
    if modo == 0:
        xc, yc, r = 1.0, 8.0, 22.0
        xs = [-12 + 22 * k / 25 for k in range(26)]
        sup = [(x, yc - math.sqrt(max(r * r - (x - xc) ** 2, 0))) for x in xs]
        sup = [(x, max(min(y, 0.0 if x >= 0 else -8.5), -27)) for x, y in sup]
    else:
        linha = LineString(SUP_NC[::-1])
        sup = [tuple(linha.interpolate(k / 25, normalized=True).coords[0]) for k in range(26)]
    sem_suporte = 1.30 if modo == 0 else 1.25
    out = ["* Version 0 10116 0", "* #grids", "0", "* Number of analysis types", str(len(metodos)), "* Analysis names"]
    out += metodos
    out.append("* Global Minimum FS (xc,yc,r,x1,y1,x2,y2,fs,name)")
    fs = {}
    for k, m in enumerate(metodos):
        fs[m] = round(sem_suporte + 0.05 * len(sups) + 0.01 * k, 6)
        out.append(f"1 8 22 {sup[0][0]} {sup[0][1]} {sup[-1][0]} {sup[-1][1]} {fs[m]} {m}")
    out += ["* Global Minimum Text", "1", "Resisting Moment=1 kN-m"]
    for m in metodos:
        out.append(f"* minimum slice info(x,yt,yb loc.) method={m}")
        out += [f"{x} 0 {y} 0" for x, y in sup]
    out += ["* bolt data (#bolts,nummethods)", f"{len(sups)} {len(metodos)}"]
    ls = LineString(sup)
    for m in metodos:
        out += ["* method", m, "* minimum bolt data(x1,y1,x2,y2,exists,xi,yi,F,Fx,Fy,F1,F2,F3)"]
        for x1, y1, x2, y2, n in sups:
            g = ls.intersection(LineString([(x1, y1), (x2, y2)]))
            t = tipos.get(n, {})
            sp = float(t.get("sp", 1))
            cap = float(t.get("cap", t.get("mpss", 100))) / sp
            if g.is_empty or g.geom_type != "Point":
                out.append(f"{x1} {y1} {x2} {y2} 0 0 0 0 0 0 0 0 0 0")
            else:
                F = round(0.6 * cap, 4)
                out.append(f"{x1} {y1} {x2} {y2} 1 {g.x} {g.y} {F} {F} 0 {F} {cap} {cap} 0")
    out += ["* bolt force diagram data (#bolts)", "0", "* Factor of Safety Computation Counters",
            "* method name      valid#  invalid#"]
    out += [f"{m}   1000    10" for m in metodos]
    base = Path(nome_sli).stem
    membros[base + ".s01"] = ("\r\n".join(out) + "\r\n").encode("utf-8")
    with zipfile.ZipFile(slim, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in membros.items():
            z.writestr(n, d)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
