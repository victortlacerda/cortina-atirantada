"""Entrada pelo terminal (alternativa à interface HTML): pergunta campo por campo, com a explicação e o padrão.
Enter mantém o valor mostrado entre colchetes. No fim mostra os valores calculados e roda."""
from __future__ import annotations

import textwrap

from . import entrada as E
from . import fluxo as F


def _pergunta(rot, un, ajuda, atual):
    if ajuda:
        print(textwrap.fill(ajuda, 100, initial_indent="   ", subsequent_indent="   "))
    v = input(f" > {rot}{' (' + un + ')' if un else ''} [{atual}]: ").strip()
    return atual if v == "" else v


def perguntar(programa, base=None):
    p = base or E.padrao(programa)
    print("=" * 100)
    print(f"Cortina atirantada · {programa.upper()} · entrada pelo terminal (Enter mantém o valor entre colchetes)")
    for gid, titulo, texto in E.GRUPOS:
        if gid in ("plaxis", "slide") and gid != programa:
            continue
        print("\n" + "-" * 100 + f"\n{titulo}\n" + textwrap.fill(texto, 100))
        if gid == "solo":
            n = int(_pergunta("Número de camadas", "", "", len(p["camadas"])))
            cams = []
            for i in range(n):
                cm = dict(p["camadas"][i] if i < len(p["camadas"]) else p["camadas"][-1])
                print(f"\n  Camada {i + 1}")
                for k, rot, un, tipo in E.CAMADA_COLUNAS:
                    aj = ("Tipos: " + ", ".join(E.TIPOS_SOLO)) if k == "tipo" else ""
                    cm[k] = _pergunta(rot, un, aj, "" if cm.get(k) is None else cm.get(k))
                cams.append(cm)
            p["camadas"] = cams
            continue
        if gid == "sondagem":
            v = _pergunta("Perfil N_SPT como 'prof:N; prof:N' (vazio = N das camadas)", "", "", "")
            if v:
                p["sondagem"] = [{"prof": a.split(":")[0], "N": a.split(":")[1]} for a in v.split(";") if ":" in a]
            continue
        for c in E.CAMPOS:
            if c["g"] == gid and c["prog"] in ("ambos", programa):
                atual = p.get(c["k"], c["padrao"])
                if c["opcoes"]:
                    c = dict(c, ajuda=(c["ajuda"] + " Opções: " + " | ".join(o + (f" = {c['rotulos'][o]}" if (c.get("rotulos") or {}).get(o) else "")
                                                         for o in c["opcoes"])).strip())
                p[c["k"]] = _pergunta(c["rot"], c["un"], c["ajuda"], atual)
    return p


def main(programa):
    p = perguntar(programa)
    if programa == "plaxis":
        import getpass
        p["plaxis_senha"] = getpass.getpass("Senha do servidor de scripts do PLAXIS (Enter = windows\\senha_plaxis.txt): ") or None
    q, erros = E.normalizar(p)
    while erros:
        print("\nCorrija:\n- " + "\n- ".join(erros))
        p = perguntar(programa, p)
        q, erros = E.normalizar(p)
    print("\nValores calculados pelo programa:")
    for a in E.derivados(q)[0]:
        print(f" - {a['rot']}: {E.br(a['valor'], 3)} {a['un']}\n     {a['conta']}")
    E.gravar(p, F.RAIZ / "projetos" / "ultimo_terminal.json")
    print("\nProjeto salvo em projetos\\ultimo_terminal.json")
    op = input("\n1 = só triagem (sem o programa)   2 = rodar no programa   [2]: ").strip() or "2"
    motor = None
    if op != "1":
        if programa == "plaxis":
            from .plaxis.motor import MotorPlaxis
            motor = MotorPlaxis()
        else:
            from .slide.motor import MotorSlide
            motor = MotorSlide()
    r = F.executar(p, motor, so_triagem=op == "1")
    print("\nMemória:", r["arquivos"].get("html"))
