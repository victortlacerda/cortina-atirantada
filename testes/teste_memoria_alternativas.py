"""Memória de alternativas específicas (depois do teste_slide_falso): juntas, separadas e uma ainda não calculada."""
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
pn, _ = E.normalizar(p)
lst = F.alternativas_calculadas(pn, "slide")["alternativas"]
if not lst:
    F.executar(p, MotorSlide())
    lst = F.alternativas_calculadas(pn, "slide")["alternativas"]
print("calculadas:", [(a["id"], a["papel"], a["aprovada"]) for a in lst])
ids = [a["id"] for a in lst[:2]]
r = F.executar(p, MotorSlide(), alternativas=ids)
print("juntas:", r["arquivos"])
assert any("memoria_" in str(v) for v in r["arquivos"].values())
r = F.executar(p, MotorSlide(), alternativas=ids, separadas=True)
print("separadas:", r["arquivos"])
assert len({str(v).split("/memoria_")[1].split("/")[0] for v in r["arquivos"].values() if "memoria_" in str(v)}) == 2
# uma da triagem que ainda não foi calculada
import csv
tri = list(csv.DictReader(open(RAIZ / "resultados" / "teste_Slide_falso_slide" / "triagem.csv", encoding="utf-8-sig"), delimiter=";"))
chave = next(k for k in tri[0] if "id" in k.lower())
calc = {a["id"] for a in lst}
nova = next(t[chave] for t in tri if t[chave] not in calc)
r = F.executar(p, MotorSlide(), alternativas=[nova])
assert nova in {a["id"] for a in F.alternativas_calculadas(pn, "slide")["alternativas"]}, "não calculou a nova"
print("nova calculada:", nova, r["arquivos"])
print("OK")
