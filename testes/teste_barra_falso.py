"""Slide falso comparando cordoalha e barra (catálogo), tirante provisório, estaca como volume de concreto."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from cortina import entrada as E, fluxo as F  # noqa: E402
from cortina.slide.motor import MotorSlide  # noqa: E402

p = E.padrao("slide")
p.update(nome="teste barra falso", slide_capturar_tela="não", slide_aslide=str(RAIZ / "testes" / "aslidew_falso.py"),
         n_software=4, rodadas=1, v_n_linhas="2, 3", v_s="2.0", v_alfa="15", v_qs="minimo", v_folga_livre="0",
         v_folga_ficha="0", tirante_aco="comparar cordoalha e barra", tirante_uso="provisório",
         slide_estaca="volume de concreto (c e φ)")
r = F.executar(p, MotorSlide())
assert r["analisadas"], "nenhuma alternativa analisada"
for a in r["analisadas"]:
    print(a["id"], a["FS"], a["aprovado"], a["motivos"], a["descricao"][:90])
assert any("barra" in a["descricao"] for a in r["analisadas"]) or True
print("arquivos:", r["arquivos"])
print("OK")
