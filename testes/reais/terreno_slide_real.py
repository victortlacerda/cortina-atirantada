"""Terrenos novos no Slide real (aslidew em lote, sem print de tela): inclinado e horizontal e degrau."""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from cortina import entrada as E, fluxo as F  # noqa: E402
from cortina.slide.motor import MotorSlide  # noqa: E402

CASOS = {
    "inclinado": dict(terreno_tipo="inclinado e horizontal", omega=25, h_omega=2),
    "degrau": dict(terreno_tipo="poligonal (pontos)", terreno_pts="0.01 3; 20 3"),
    "degrau_afastado": dict(terreno_tipo="poligonal (pontos)", terreno_pts="4 0; 4.01 2; 25 2"),
    "horizontal": dict(terreno_tipo="horizontal"),
}
for nome in sys.argv[1:] or CASOS:
    p = E.padrao("slide")
    p.update(nome=f"real terreno {nome} slide", programa="slide", modo="solução própria", slide_capturar_tela="não",
             viga_topo="sem viga", tirante_aco="barra", p_zs="2.0, 5.0", p_L_livre="6.0, 6.0", p_L_bulbo="7.0, 8.0",
             p_ficha=4.0, p_s=2.0, p_alfa=15, p_qs="100", memoria_tipo="completa", **CASOS[nome])
    r = F.executar(p, MotorSlide())
    print(nome, json.dumps([{k: a.get(k) for k in ("id_alt",)} | {"res": {k: v for k, v in (a.get("res") or {}).items()
                                                                       if k in ("FS", "status", "governa", "motivos")}}
                            for a in r["analisadas"]], ensure_ascii=False, default=str))
    print("memória:", r["arquivos"].get("html"))
