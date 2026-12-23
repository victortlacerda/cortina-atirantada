"""Terrenos novos no PLAXIS real: inclinado e horizontal e degrau (Gravity loading na fase inicial). Usa o PLAXIS
Input aberto na porta dada (1º argumento) com o servidor de scripts. Uso: python terreno_plaxis_real.py 10000 [casos]"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from cortina import entrada as E, fluxo as F  # noqa: E402
from cortina.plaxis.motor import MotorPlaxis  # noqa: E402

CASOS = {
    "inclinado": dict(terreno_tipo="inclinado e horizontal", omega=25, h_omega=2),
    "degrau": dict(terreno_tipo="poligonal (pontos)", terreno_pts="3 0; 3.01 2; 25 2"),
    "horizontal": dict(terreno_tipo="horizontal"),
}
porta = int(sys.argv[1])
for nome in sys.argv[2:] or ["inclinado", "degrau"]:
    p = E.padrao("plaxis")
    p.update(nome=f"real terreno {nome} plaxis", programa="plaxis", modo="solução própria", plaxis_porta=porta,
             viga_topo="sem viga", tirante_aco="barra", p_zs="2.0, 5.0", p_L_livre="6.0, 6.0", p_L_bulbo="7.0, 8.0",
             p_ficha=4.0, p_s=2.0, p_alfa=15, p_qs="100", modelos_solo="MC", memoria_tipo="completa", **CASOS[nome])
    r = F.executar(p, MotorPlaxis())
    pasta = Path(RAIZ / r["arquivos"]["html"]).parents[1]
    for a in pasta.rglob("casos/*/resultados.json"):
        res = json.loads(a.read_text(encoding="utf-8"))
        print(nome, a.parent.name, res.get("status"), "FS", (res.get("final") or {}).get("FS") or res.get("FS"),
              "fase inicial", (res.get("nomes") or {}).get("fase_inicial"), flush=True)
    print("memória:", r["arquivos"].get("html"), flush=True)
