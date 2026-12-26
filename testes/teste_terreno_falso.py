"""Terreno atrás da cortina (inclinado e horizontal) com os programas falsos: o empuxo, a memória, o corte, a vista 3D
e os modelos do Slide e do PLAXIS levam o terreno. Números inventados: só testa o fluxo."""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "testes" / "fakes"))
sys.path.insert(0, str(RAIZ))

from cortina import entrada as E, fluxo as F  # noqa: E402
from cortina.perfil import Perfil  # noqa: E402

# empuxo: o terreno subindo empurra mais que o horizontal; descendo não alivia (ω = 0)
p = E.padrao("slide")
b0, _ = E.normalizar(dict(p))
p.update(terreno_tipo="inclinado e horizontal", omega=25, h_omega=2)
b1, e = E.normalizar(dict(p))
assert not e, e
assert Perfil(b1).sigma_a(5.0) > Perfil(b0).sigma_a(5.0)
p2 = dict(p, terreno_tipo="descendo e horizontal")
b2, e = E.normalizar(p2)
assert not e and abs(Perfil(b2).sigma_a(5.0) - Perfil(b0).sigma_a(5.0)) < 1e-6
# degrau mais alto que o talude aguenta: Rankine não existe, mas a cunha de tentativa sim
p3 = dict(E.padrao("slide"), terreno_tipo="poligonal (pontos)", terreno_pts="0.01 3; 20 3")
b3, e = E.normalizar(p3)
assert not e, e
pf3 = Perfil(b3)
assert pf3.f_terreno > 1.5 and pf3.sigma_a(5.0) > Perfil(b0).sigma_a(5.0)
# talude infinito mais íngreme que φ': erro
_, e = E.normalizar(dict(E.padrao("slide"), terreno_tipo="inclinado sem fim", omega=35))
assert any("cunha de tentativa não fecha" in x for x in e), e

from cortina.slide.motor import MotorSlide  # noqa: E402
p.update(nome="teste terreno", programa="slide", modo="solução própria", slide_capturar_tela="não",
         slide_aslide=str(RAIZ / "testes" / "aslidew_falso.py"), viga_topo="sem viga", tirante_aco="barra",
         p_zs="2.0, 5.0", p_L_livre="5.0, 6.0", p_L_bulbo="6.0, 7.0", p_ficha=3.0, p_s=2.0, p_alfa=15, p_qs="100",
         memoria_tipo="completa")
r = F.executar(p, MotorSlide())
html = Path(RAIZ / r["arquivos"]["html"]).read_text(encoding="utf-8")
assert "cunha de tentativa" in html and "ω equivalente" in html, "memória sem o terreno"
pasta = Path(RAIZ / r["arquivos"]["html"]).parents[1]
assert list(pasta.rglob("*_3d.png")), "sem vista 3D"
casos = [json.loads(a.read_text(encoding="utf-8")) for a in pasta.rglob("resultados.json")]
assert casos and any(max(y for _, y in c["caso"]["terreno"]) > 1.9 for c in casos if c.get("caso")), "Slide sem terreno"
assert all(c.get("status") == "OK" for c in casos), [(c.get("status"), c.get("erros")) for c in casos]
sli = (pasta / "casos").rglob("modelo_info.json")

from cortina.plaxis.motor import MotorPlaxis  # noqa: E402
q = E.padrao("plaxis")
q.update(nome="teste terreno", programa="plaxis", modo="solução própria", plaxis_python="", plaxis_senha="teste",
         terreno_tipo="inclinado e horizontal", omega=25, h_omega=2, viga_topo="sem viga", tirante_aco="cordoalha",
         p_zs="2.0, 5.0", p_L_livre="7.0, 6.0", p_L_bulbo="8.0, 9.0", p_ficha=4.0, p_s=2.0, p_alfa=20, p_qs="minimo",
         p_f_protensao=0.8, memoria_tipo="completa")
r = F.executar(q, MotorPlaxis())
pasta = Path(RAIZ / r["arquivos"]["html"]).parents[1]
infos = [json.loads(a.read_text(encoding="utf-8")) for a in pasta.rglob("modelo_info.json")]
assert infos, "PLAXIS sem modelo"
c = infos[0]["caso"]
assert c["terreno_horizontal"] is False and c["contorno"][3] > 1.9, c["contorno"]
assert infos[0]["nomes"].get("fase_inicial") == "Gravity loading", infos[0]["nomes"]
html = Path(RAIZ / r["arquivos"]["html"]).read_text(encoding="utf-8")
assert "Gravity loading" in html
print("OK")
