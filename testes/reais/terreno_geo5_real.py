"""Terrenos novos no GEO5 real (Sheeting Check + Slope Stability), um caso por vez com a trava
C:\\Users\\User\\geo5_testes\\GEO5_EM_USO.lock e pausa de 75 s entre casos. Compara o empuxo ativo atrás da cortina
na última etapa (Ta,z do Sheeting Check) com o do cálculo manual. Sem água e sem sobrecarga, para isolar o terreno."""
import json
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from cortina import entrada as E, fluxo as F  # noqa: E402
from cortina.perfil import Perfil  # noqa: E402
from cortina.geo5.motor import MotorGeo5  # noqa: E402

TRAVA = Path(r"C:\Users\User\geo5_testes\GEO5_EM_USO.lock")
CASOS = {
    "horizontal": dict(terreno_tipo="horizontal"),
    "inclinado": dict(terreno_tipo="inclinado e horizontal", omega=25, h_omega=2),
    "sobe_desce": dict(terreno_tipo="poligonal (pontos)", terreno_pts="3 1.5; 6 1.5; 9 0"),
    "degrau": dict(terreno_tipo="poligonal (pontos)", terreno_pts="3 0; 3.01 2; 25 2"),
    "berma": dict(terreno_tipo="dois taludes com berma", omega=20, h_omega=1.5, berma_b=2, omega2=20, h_omega2=1.5),
}


def pegar_trava():
    while True:
        try:
            fd = os.open(TRAVA, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"cortina atirantada, terrenos, PID {os.getpid()}, {time.strftime('%H:%M:%S')}".encode())
            os.close(fd)
            return
        except FileExistsError:
            print("GEO5 em uso por outra sessão; esperando 60 s", flush=True)
            time.sleep(60)


def integrar(z, s, H):
    pts = [(a, b) for a, b in zip(z, s) if a <= H + 1e-9]
    return sum((z1 - z0) * (s0 + s1) / 2 for (z0, s0), (z1, s1) in zip(pts, pts[1:]))


saida = {}
nomes = sys.argv[1:] or list(CASOS)
for i, nome in enumerate(nomes):
    p = E.padrao("geo5")
    p.update(nome=f"real terreno {nome} geo5", programa="geo5", modo="solução própria", viga_topo="sem viga",
             tirante_aco="barra", zw=50.0, q=0.0, p_zs="2.0, 5.0", p_L_livre="6.0, 6.0", p_L_bulbo="7.0, 8.0",
             p_ficha=4.0, p_s=2.0, p_alfa=15, p_qs="100", memoria_tipo="simplificada", **CASOS[nome])
    b, e = E.normalizar(dict(p))
    assert not e, e
    pf = Perfil(b)
    H = b["H"]
    zs = [k * H / 400 for k in range(401)]
    Pa_manual = integrar(zs, [pf.sigma_a(z) for z in zs], H)
    pegar_trava()
    try:
        r = F.executar(p, MotorGeo5())
    finally:
        TRAVA.unlink(missing_ok=True)
    pasta = Path(RAIZ / r["arquivos"]["html_simplificada"]).parents[1]
    res = json.loads(next(pasta.rglob("casos/*/resultados.json")).read_text(encoding="utf-8"))
    et = res["sheeting"]["etapas"]
    fin = et[max(et, key=lambda k: int(k))]
    pr = fin.get("pressoes") or []
    Pa_geo5 = integrar([q[0] for q in pr], [q[4] for q in pr], H) if pr else None
    cu = pf.culmann_res or {}
    saida[nome] = {"Pa_manual": round(Pa_manual, 1), "f_cunha": round(pf.f_terreno, 3),
                   "omega_eq": round(pf.omega, 1), "Pa_GEO5_Ta": round(Pa_geo5, 1) if Pa_geo5 else None,
                   "razao_manual_GEO5": round(Pa_manual / Pa_geo5, 3) if Pa_geo5 else None,
                   "FS_GEO5": (res.get("normal") or {}).get("FS") or [a.get("FS") for a in res.get("global", [])],
                   "status": res.get("status"), "erros": res.get("erros")}
    print(nome, json.dumps(saida[nome], ensure_ascii=False), flush=True)
    (RAIZ / "resultados" / "terreno_geo5_comparacao.json").write_text(json.dumps(saida, ensure_ascii=False, indent=1),
                                                                     encoding="utf-8")
    if i < len(nomes) - 1:
        time.sleep(75)
