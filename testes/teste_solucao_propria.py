"""Modo solução própria (sem otimizador) com os programas falsos: uma cortina montada pelo usuário, nos dois
programas, com memória completa e simplificada. Números inventados: só testa o fluxo."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "testes" / "fakes"))
sys.path.insert(0, str(RAIZ))

from cortina import entrada as E, fluxo as F  # noqa: E402

# erros de coerência
p = E.padrao("slide")
p.update(programa="slide", modo="solução própria", p_zs="2, 5", p_L_livre="6", p_L_bulbo="6, 6", viga_topo="comparar com e sem")
_, erros = E.normalizar(p)
assert any("um valor de cada por linha" in e for e in erros), erros
assert any("comparar é só do otimizador" in e for e in erros), erros

# Slide falso
from cortina.slide.motor import MotorSlide  # noqa: E402
p = E.padrao("slide")
p.update(nome="teste solucao propria", programa="slide", modo="solução própria", slide_capturar_tela="não",
         slide_aslide=str(RAIZ / "testes" / "aslidew_falso.py"), viga_topo="sem viga", tirante_aco="barra",
         p_zs="2.0, 5.0", p_L_livre="3.0, 6.0", p_L_bulbo="6.0, 7.0", p_ficha=3.0, p_s=2.0, p_alfa=15, p_qs="100",
         memoria_tipo="completa e simplificada")
r = F.executar(p, MotorSlide())
assert len(r["analisadas"]) >= 1 and all(a["id_alt"].startswith("sol_") for a in r["analisadas"]), r["analisadas"]
html = Path(RAIZ / r["arquivos"]["html"]).read_text(encoding="utf-8")
assert "Solução própria" in html and "abaixo do mínimo calculado" in html
assert "html_simplificada" in r["arquivos"]
print("arquivos:", r["arquivos"])

# PLAXIS falso: com viga, 1.ª linha abaixo, em longarina
from cortina.plaxis.motor import MotorPlaxis  # noqa: E402
p = E.padrao("plaxis")
p.update(nome="teste solucao propria", programa="plaxis", modo="solução própria", plaxis_python="", plaxis_senha="teste",
         viga_topo="com viga", linha1_viga="abaixo da viga (longarina própria)", tirante_aco="cordoalha",
         p_zs="2.0, 5.0", p_L_livre="7.0, 6.0", p_L_bulbo="8.0, 9.0", p_ficha=4.0, p_s=2.0, p_alfa=20, p_qs="minimo",
         p_f_protensao=0.8, memoria_tipo="simplificada")
_, erros = E.normalizar(dict(p))
assert not erros, erros
r = F.executar(p, MotorPlaxis())
assert r["analisadas"] and all(a["id_alt"].startswith("sol_") for a in r["analisadas"]), r["analisadas"]
assert "html_simplificada" in r["arquivos"] and "html" not in r["arquivos"], r["arquivos"]
print("arquivos:", r["arquivos"])
print("OK")
