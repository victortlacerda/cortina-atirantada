"""Motor PLAXIS 2D: monta, calcula, extrai e normaliza o resultado de uma alternativa (usado por fluxo.py)."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from .. import entrada as E
from .. import terreno as T
from . import modelo as MOD

br = E.br
RAIZ = Path(__file__).resolve().parents[2]


def ler_senha(p):
    if p.get("plaxis_senha"):
        return p["plaxis_senha"]
    if os.environ.get("PLAXIS_PASSWORD"):
        return os.environ["PLAXIS_PASSWORD"]
    arq = RAIZ / "windows" / "senha_plaxis.txt"
    if arq.exists():
        return arq.read_text(encoding="utf-8").strip()
    raise RuntimeError("Falta a senha do servidor de scripts do PLAXIS: digite na tela ou crie windows\\senha_plaxis.txt")


class MotorPlaxis:
    nome = "plaxis"
    rotulo = "PLAXIS 2D"
    descricao_metodo = ("elementos finitos em deformação plana, construção em etapas (escavação, instalação e "
                        "protensão de cada linha), placa elástica para as estacas, âncora nó a nó no trecho livre e "
                        "embedded beam (grout body) no bulbo; FS pela redução de c-φ (ΣMsf) após a última escavação.")
    limitacoes = ["PLAXIS: drenado, poropressão freática (sem fluxo); NA rebaixado no lado escavado desde o início.",
                  "PLAXIS: a força na âncora do Output é por tirante (Lspacing), conferir na primeira rodada."]

    def __init__(self):
        self.con = None
        self.progresso = lambda txt: None

    def abrir(self, p, log):
        pasta = p.get("plaxis_python")
        # o Python do PLAXIS traz outro matplotlib (3.8): o mpl_toolkits.mplot3d de lá quebra a vista 3D do nosso
        # matplotlib; carrega o nosso antes de pôr a pasta do PLAXIS no caminho
        import mpl_toolkits.mplot3d  # noqa: F401
        if pasta and Path(pasta).exists() and pasta not in sys.path:
            sys.path.append(pasta)
        from .api import conectar
        self.senha = ler_senha(p)
        self.porta = int(p["plaxis_porta"])
        log(f"Conectando no PLAXIS Input (porta {self.porta})...")
        s_i, g_i = conectar(self.porta, self.senha)
        self.con = (s_i, g_i)

    def fechar(self):
        self.con = None

    @staticmethod
    def assinatura(x):
        a, r = x["alt"], x["manual"]
        return (a["s"], a["alfa"], r["D"], tuple((li["z"], li.get("aco", li["n_cord"]), li["L_livre"], li["L_bulbo"], li["qs"],
                                                  li["protensao"]) for li in r["linhas"]))

    def premissas(self, p, der):
        return [
            ["Programa", "PLAXIS 2D (2024.2), deformação plana, elementos de 15 nós", "padrão dos pacotes anteriores"],
            ["Contorno (Model contour)", (f"múltiplos de H: frente a {br(p['contorno_lateral_H'])}·H, atrás a "
                                          f"{br(p['contorno_lateral_H'])}·H além do tirante mais longo, fundo a "
                                          f"{br(p['contorno_fundo_H'])}·H abaixo da ponta da estaca")
             if p["contorno_modo"] == "múltiplos de H" else
             f"regra do app, k = {br(p['plaxis_contorno_H'])}: x de −max(k·H; 15) a max(L_h + H; k·H; 30) m; "
             "fundo a max(k·H; H + ficha + max(H; 6)) m",
             "afasta as bordas da cunha e dos bulbos"],
            ["Malha", p['malha'], "entrada"],
            ["Modelos de solo", ", ".join(E.MODELOS_SOLO[p["modelos_solo"]]), "entrada"],
            ["Hardening Soil", f"E50,ref = E; Eoed = {br(p['hs_fator_Eoed'])}·E50; Eur = {br(p['hs_fator_Eur'])}·E50; "
             f"m = {br(p['hs_m'])}; p_ref = {br(p['hs_pref'], 0)} kPa; ν_ur = {br(p['hs_nu_ur'])}; Rf = 0,9", "entrada / padrão"],
            ["Estacas", f"placa elástica EA = {br(der['EA_parede'], 0)} kN/m, EI = {br(der['EI_parede'], 0)} kN·m²/m, "
             f"w = {br(der['w_parede'], 3)} kN/m/m, ν = 0,2, com interfaces dos dois lados", "seção 3"],
            ["Interfaces", "R_inter de cada camada (tabela de solos)", "entrada"],
            ["Dilatância (Dilatancy angle ψ)", "ψ = máx(φ' − 30°; 0) em cada camada (valores na seção 3)", "Bolton (1986)"],
            ["Trecho livre", "âncora nó a nó elástica, EA = n · EA da cordoalha, Lspacing = s", "seção 3"],
            ["Bulbo", f"embedded beam (grout body), D = {br(p['D_bulbo'])} m, E = {br(p['E_bulbo'], 0)} GPa, "
             "T_skin = π · D · q_s (constante), sem ponta", "entrada / q_s da alternativa"],
            ["Protensão", "na fase de instalação de cada linha (Adjust prestress) = f_protensão · T", "alternativa"],
            ["Etapas", f"F01 estaca e sobrecarga; escavação até {br(p['escavar_abaixo'])} m abaixo de cada linha, "
             "instala e protende; última escavação; Safety", "entrada"],
            (["Fase inicial", "K0 procedure (terreno horizontal)", "padrão"] if T.tipo_de(p) == T.HORIZONTAL else
             ["Fase inicial", "Gravity loading: o K0 procedure só vale com terreno horizontal; com o terreno atrás da "
              f"cortina ({T.descricao(p)}) as tensões iniciais saem do peso próprio", "manual do PLAXIS"]),
            ["Terreno atrás da cortina", T.descricao(p) + "; a sobrecarga acompanha o terreno", "entrada"],
            ["Água", "NA atrás da cortina; no lado escavado no fundo (se acima), com transição vertical na face", "seção 3"],
            ["FS", "redução de c-φ (Safety) com deslocamentos zerados", "padrão"],
        ]

    def rodar(self, item, p, der, pasta, log):
        from .extrair import extrair_caso
        s_i, g_i = self.con
        saida = []
        for ms in E.MODELOS_SOLO[p["modelos_solo"]]:
            ident = f"{item['alt']['id']}_{ms}"
            caso = MOD.montar_caso(p, item, der, ms, ident)
            dest = pasta / ident
            res = _ler(dest / "resultados.json")
            if res is None:
                info = _ler(dest / "modelo_info.json")
                if not (info and info.get("ok")):
                    t0 = time.time()
                    self.progresso(f"{ident}: montando o modelo e calculando as fases no PLAXIS ({ms})")
                    info = MOD.rodar_caso(s_i, g_i, caso, str(pasta), malha=E.MALHAS[p["malha"]])
                    log(f"    {ident}: cálculo {'OK' if info['ok'] else 'FALHOU'} em {time.time() - t0:.0f} s | FS = {info.get('FS')}")
                    if not info["ok"]:
                        log(f"    {info.get('erro', '')[:300]}")
                        saida.append(None)
                        continue
                try:
                    self.progresso(f"{ident}: lendo resultados e exportando imagens no Output")
                    res = extrair_caso(s_i, g_i, self.senha, str(dest))
                except Exception as e:  # noqa: BLE001
                    log(f"    extração falhou: {type(e).__name__}: {str(e)[:300]}")
                    saida.append(None)
                    continue
            else:
                log(f"    {ident}: já calculado")
            n = normalizar(res, p)
            n.update({"id": ident, "variante": ms, "principal": ms == E.MODELOS_SOLO[p["modelos_solo"]][0]})
            saida.append(n)
        return saida


def _ler(arq):
    try:
        return json.loads(Path(arq).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def normalizar(res, p):
    """resultados.json do PLAXIS → FS, deslocamentos, momento, recalque, tirantes e a curva da fase final."""
    caso = res["caso"]
    H = caso["H"]
    fases = [f for f in res.get("fases", []) if "safety" not in f["nome"].lower()]
    ux = [abs(u) for f in fases if f.get("parede") for u in f["parede"].get("ux", [])]
    ms = [abs(m) for f in fases if f.get("parede") for m in f["parede"].get("M", [])]
    out = {"FS": res.get("FS"), "u_max_mm": max(ux) * 1000 if ux else None}
    out["delta_H_pct"] = out["u_max_mm"] / 10 / H if ux else None
    out["M_max"] = max(ms) * p["s_estaca"] if ms else None
    fin = fases[-1] if fases else {}
    # recalque = maior deslocamento para BAIXO (u_y < 0); levantamento = maior para CIMA (u_y > 0), informado à parte
    uy = fin["superficie"]["uy"] if fin.get("superficie") else []
    out["recalque_mm"] = max([-u for u in uy] + [0.0]) * 1000 if uy else None
    out["levantamento_mm"] = max([u for u in uy] + [0.0]) * 1000 if uy else None
    out["curva_msf"] = res.get("curva_msf")
    out["tirantes"] = []
    for t in caso["tirantes"]:
        fs_ = [abs(f["tirantes"][t["nome"]]) for f in fases if t["nome"] in f.get("tirantes", {})]
        out["tirantes"].append({"nome": t["nome"], "T_max": max(fs_) if fs_ else None, "T_manual": t["T_manual"],
                                "T_adm_aco": t["T_adm_aco"], "T_adm_bulbo": t["T_adm_bulbo"]})
    if fin.get("parede"):
        pw = fin["parede"]
        out["curva"] = {"z": [-y for y in pw["y"]], "u_mm": [-u * 1000 for u in pw["ux"]], "M": pw.get("M")}
    out["faltou"] = res.get("faltou", [])
    out["avisos"] = []
    if out["faltou"]:
        out["avisos"].append(f"{len(out['faltou'])} resultado(s) não lido(s) do Output (ver resultados.json)")
    cm = out["curva_msf"]
    if cm and len(cm["msf"]) >= 4:
        fim = cm["msf"][-3:]
        if (max(fim) - min(fim)) / max(fim) > 0.01:
            out["avisos"].append("curva ΣMsf × deslocamento sem patamar claro no fim da fase Safety: aumente os "
                                 "passos (Max steps) e confira o FS")
    elif out["FS"]:
        out["avisos"].append("curva ΣMsf × deslocamento não lida: o patamar do FS não foi conferido")
    return out
