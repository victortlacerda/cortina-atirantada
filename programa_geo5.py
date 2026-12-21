"""Programa da cortina atirantada no GEO5 2024 (Sheeting Check + Slope Stability).

    python programa_geo5.py                      interface HTML no navegador (recomendado)
    python programa_geo5.py --terminal           entrada pelo terminal
    python programa_geo5.py --projeto x.json     roda um projeto salvo, sem perguntar (--so-triagem: sem o programa)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
PROGRAMA = "geo5"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--terminal", action="store_true")
    ap.add_argument("--projeto")
    ap.add_argument("--so-triagem", action="store_true")
    ap.add_argument("--porta", type=int, default=8767)
    ap.add_argument("--geo5", help="pasta do GEO5 2024 (padrão: Desktop\\GEO5 2024 EN)")
    ap.add_argument("--sem-navegador", action="store_true")
    a = ap.parse_args()
    if a.geo5:
        import os
        os.environ["GEO5_PASTA"] = a.geo5
    if a.terminal:
        from cortina.terminal import main as m
        return m(PROGRAMA)
    if a.projeto:
        from cortina import entrada as E, fluxo as F
        p = E.ler(a.projeto)
        p["programa"] = PROGRAMA
        motor = None
        if not a.so_triagem:
            from cortina.geo5.motor import MotorGeo5 as Motor
            motor = Motor()
        r = F.executar(p, motor, so_triagem=a.so_triagem)
        print("Memória:", r["arquivos"].get("html"))
        return 0
    from cortina.servidor import servir
    servir(PROGRAMA, a.porta, abrir=not a.sem_navegador)


if __name__ == "__main__":
    sys.exit(main())
