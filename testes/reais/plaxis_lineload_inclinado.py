"""Teste de reação do Line load inclinado no PLAXIS 2D real: o valor é por metro da linha ou por metro na horizontal?

Coluna de solo linear elástico sem peso (γ = 0, ν = 0), 4 m de largura, laterais com apoio só horizontal (padrão do
PLAXIS), topo inclinado de (0; 0) a (4; 3): comprimento 5 m, Δx = 4 m. Line load qy = −10 kN/m/m no topo. Sem peso e
com ν = 0, a tensão vertical no fundo é uniforme e vale a força total / 4:
  por metro da linha  → F = 10 · 5 = 50 kN/m → σ'yy = −12,5 kPa
  por metro horizontal → F = 10 · 4 = 40 kN/m → σ'yy = −10,0 kPa
Uso: python plaxis_lineload_inclinado.py 10020 10022   (portas do servidor de scripts do Input e do Output)"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from cortina import entrada as E  # noqa: E402

p = E.padrao("plaxis")
sys.path.append(p["plaxis_python"])
from cortina.plaxis.api import achar, ativar, conectar, definir, tentar, valor  # noqa: E402
from cortina.plaxis.motor import ler_senha  # noqa: E402

log = []
porta = int(sys.argv[1])
senha = ler_senha(p)
s_i, g = conectar(porta, senha)
s_i.new()
g.SoilContour.initializerectangular(-1, -10, 5, 4)
g.gotostructures()                      # o polígono de solo se cria no modo Structures
pol = achar(g.polygon((0, -10), (4, -10), (4, 3), (0, 0)), "Polygon")
solo = g.Soils[-1]
mat = g.soilmat()
definir(log, mat, "Identification", "Elastico")
tentar(log, "SoilModel LE", lambda: mat.setproperties("SoilModel", 1))
definir(log, mat, "DrainageType", "Drained")
definir(log, mat, "gammaUnsat", 0.0)
definir(log, mat, "gammaSat", 0.0)
definir(log, mat, "ERef", 10000.0, ("Eref",))
definir(log, mat, "nu", 0.0)
g.setmaterial(solo, mat)
ll = achar(g.lineload((0, 0), (4, 3)), "LineLoad")
definir(log, ll, "qy_start", -10.0, ("qy_start_ref", "qy"))
g.gotomesh()
g.mesh(0.06)
g.gotostages()
for so in g.Soils:                      # o polígono de solo começa inativo nas fases
    g.activate(so, g.InitialPhase)
f1 = g.phase(g.InitialPhase)
for so in g.Soils:
    g.activate(so, f1)
ativar(log, g, ll, f1, "Line load")
g.calculate()
print("fases:", [(valor(f.Identification), valor(f.CalculationResult), valor(f.LogInfo)) for f in g.Phases])
arq = RAIZ / "resultados" / "plaxis_lineload_inclinado" / "lineload.p2dx"
arq.parent.mkdir(parents=True, exist_ok=True)
g.save(str(arq))
# o Output pela porta do 2º argumento (aberto à parte com --AppServerPort), com o projeto já salvo
s_i.close()
s_o, g_o = conectar(int(sys.argv[2]), senha)
s_o.open(str(arq))
fo = [f for f in g_o.Phases][-1]
syy = g_o.ResultTypes.Soil.SigyyE
for x in (0.5, 2.0, 3.5):
    print(f"x = {x}: σ'yy em y = −9 = {float(g_o.getsingleresult(fo, syy, (x, -9.0))):.2f} kPa")
print("por metro da linha → −12,5 | por metro na horizontal → −10,0")
print("log:", log)
