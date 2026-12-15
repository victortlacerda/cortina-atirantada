"""Fluxo completo do programa Slide com um aslidew falso (sem o Slide). Números inventados: só testa o fluxo."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from cortina import entrada as E, fluxo as F  # noqa: E402
from cortina.slide.motor import MotorSlide  # noqa: E402

p = E.padrao("slide")
p.update(nome="teste Slide falso", slide_capturar_tela="não", slide_aslide=str(RAIZ / "testes" / "aslidew_falso.py"), n_software=3, rodadas=1,
         v_n_linhas="2, 3", v_s="2.0", v_alfa="15", v_qs="minimo, 100", v_folga_livre="0", v_folga_ficha="0",
         viga_topo="comparar com e sem")
r = F.executar(p, MotorSlide())
assert r["analisadas"], "nenhuma alternativa analisada"
for a in r["analisadas"]:
    print(a["id"], a["variante"], a["FS"], a["delta_H_pct"], a["delta_fonte"], a["aprovado"], a["motivos"])
print("arquivos:", r["arquivos"])
print("OK")
