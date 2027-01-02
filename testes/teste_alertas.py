"""Alertas que não reprovam (T final > T_adm e margem com o q_s pessimista), empuxo mínimo no método da viga sobre
apoio elástico e peso saturado no Slide. Rodar: python testes/teste_alertas.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cortina import manual as M                                    # noqa: E402
from cortina.perfil import Perfil                                  # noqa: E402
from cortina.slide import modelo as S                              # noqa: E402

li = {"nome": "T2", "T_adm_aco": 260.4, "T_adm_bulbo": 255.0, "margem_pess": 1.02, "qs_pess": 80.0}
r = {"linhas": [li]}
assert M.alertas(r, {"forcas_tirantes": {"T2": 250.0}}) == []
al = M.alertas(r, {"forcas_tirantes": {"T2": 265.4}})
assert len(al) == 1 and "bulbo" in al[0] and "265,4" in al[0], al
assert len(M.alertas({"linhas": [{**li, "margem_pess": 0.906}]}, None)) == 1

p = Perfil.__new__(Perfil)
p.f_terreno, p.k_min = 1.0, 0.20
assert abs(p.ativo(1 / 3, 30, 20) - 6.0) < 1e-9 and abs(p.ativo(1 / 3, 300, 0) - 100) < 1e-9
mats = {"C1": {"slot": 1, "gamma": 18, "gamma_sat": 20}, "CON": {"slot": 2, "gamma": 25}}
txt = S._sat("  soil1 = type: 0 uw: 18 c: 5\n  soil2 = type: 3 uw: 25 withru: 0\n", mats)
assert "uw: 18 uwbwt: 20" in txt and txt.count("uwbwt") == 1
print("OK")
