"""Fluxo completo do programa PLAXIS com um plxscripting falso (sem o PLAXIS). Números inventados: só testa o fluxo."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "testes" / "fakes"))
sys.path.insert(0, str(RAIZ))

from cortina import entrada as E, fluxo as F  # noqa: E402
from cortina.plaxis.motor import MotorPlaxis  # noqa: E402

p = E.padrao("plaxis")
p.update(nome="teste PLAXIS falso", plaxis_python="", plaxis_senha="teste", n_software=4, rodadas=2,
         v_n_linhas="2, 3", v_s="2.0", v_alfa="15", v_qs="minimo", v_folga_livre="0", v_folga_ficha="0",
         viga_topo="com viga", viga_apoio="mola (vão entre pontos travados)", L_viga_vao=10.0)
r = F.executar(p, MotorPlaxis())
assert r["analisadas"], "nenhuma alternativa analisada"
for a in r["analisadas"]:
    print(a["id"], a["FS"], a["delta_H_pct"], a["aprovado"], a["motivos"])
print("arquivos:", r["arquivos"])
print("OK")
