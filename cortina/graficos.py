"""Gráficos de esforços, empuxos, forças nos tirantes, recalque/deslocamento e FS × parâmetro variado.

Fontes de cada curva (sempre escritas na legenda):
- triagem (cálculo manual): diagrama aparente p_a, força T de projeto de cada linha, protensão;
- método da viga sobre apoio elástico (viga.py): deslocamento, momento, cortante e pressões mobilizadas na situação final;
- PLAXIS 2D: deslocamento, momento, cortante e normal da placa, força nos tirantes por fase e recalque da superfície
  (lidos do Output, casos/<id>/resultados.json);
- Slide: só FS (equilíbrio limite não calcula esforços nem deslocamentos).
Esforços na estaca são dados POR ESTACA (valor por metro de cortina × espaçamento entre estacas).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from . import estilo_fig as EF
from . import viga as V


def br(x, n=1):
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _virgula(fig):
    """Vírgula decimal nos eixos numéricos (os eixos com rótulos de texto ficam como estão)."""
    from matplotlib.ticker import FuncFormatter, ScalarFormatter

    def f(x, _):
        t = f"{x:.6g}"
        return t.replace(".", ",").replace("-", "−")
    for ax in fig.axes:
        for eixo in (ax.xaxis, ax.yaxis):
            if isinstance(eixo.get_major_formatter(), ScalarFormatter):
                eixo.set_major_formatter(FuncFormatter(f))


def _salvar(fig, arq):
    _virgula(fig)
    arq = Path(arq)
    arq.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(arq, dpi=150, bbox_inches="tight")
    import matplotlib.pyplot as plt
    plt.close(fig)
    return str(arq)


def _ler(arq):
    try:
        return json.loads(Path(arq).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _fase_final_plaxis(pasta, h):
    """Última fase de construção (antes da Safety) com resultados da placa, e a lista de fases."""
    res = _ler(Path(pasta) / "casos" / h["id"] / "resultados.json") or {}
    fases = [f for f in res.get("fases") or [] if f.get("parede") and "safety" not in f["nome"].lower()]
    return (fases[-1] if fases else None), fases


def _linhas_tirantes(axs, r, H, D):
    for a in axs:
        a.axhline(H, color=EF.CINZA, ls="--", lw=0.8)
        for li in r["linhas"]:
            a.axhline(li["z"], color=EF.AZUL, ls=":", lw=0.8)
        a.axvline(0, color="k", lw=0.6)
        a.grid(True)
        a.set_ylim(H + D + 0.2, -0.2)
    axs[0].text(0.01, H, " fundo da escavação", va="bottom", fontsize=7.5, color=EF.CINZA,
                transform=axs[0].get_yaxis_transform())
    for li in r["linhas"]:
        axs[0].text(0.01, li["z"], f" {li['nome']}", va="bottom", fontsize=7.5, color=EF.AZUL,
                    transform=axs[0].get_yaxis_transform())


def viga_detalhe(item, perfil, par):
    kh = [c["kh"] for c in par["derivados"]["camadas"]]
    return V.calcular(perfil, item["manual"], item["alt"], par, kh, detalhe=True)


def normal_estaca(z, r, alt, forcas, p):
    """N (kN, compressão +) por estaca ao longo da profundidade pela estática da triagem e pelo método da viga sobre apoio elástico: peso próprio do
    concreto (γc · π·D²/4 · z) + componente vertical dos tirantes acima de z (T · sen α · s_estaca / s).
    Não conta o atrito lateral do solo na estaca (dá a compressão máxima na ponta)."""
    A = math.pi * p["D_estaca"] ** 2 / 4
    a = math.radians(alt["alfa"])
    fat = p["s_estaca"] / alt["s"]
    out = []
    for zz in z:
        n = p["gamma_concreto"] * A * zz
        for li in r["linhas"]:
            if li["z"] <= zz + 1e-9:
                n += (forcas.get(li["nome"]) or 0.0) * math.sin(a) * fat
        out.append(n)
    return out


def esforcos_alternativa(p, item, par, perfil, analisadas, pasta, pf, pref):
    """Gráficos de uma alternativa: (1) esforços na cortina por estaca, (2) empuxos, (3) forças nos tirantes,
    (4) deslocamento e recalque. Devolve [(arquivo, legenda, fonte)]."""
    plt = EF.plt()
    alt, r = item["alt"], item["manual"]
    H, D, se = r["H"], r["D"], p["s_estaca"]
    w = viga_detalhe(item, perfil, par)
    hs = [h for h in analisadas if h["id_alt"] == alt["id"]]
    h_plx = next((h for h in hs if (Path(pasta) / "casos" / h["id"] / "resultados.json").exists()
                  and p.get("programa") == "plaxis"), None)
    fin, fases = _fase_final_plaxis(pasta, h_plx) if h_plx else (None, [])
    figs = []
    a = math.radians(alt["alfa"])

    # 1. esforços na cortina (por estaca)
    fig, axs = plt.subplots(1, 4, figsize=(12, 6.2), sharey=True)
    if w:
        z = w["z"]
        axs[0].plot(w["u_mm"], z, color=EF.CORES[0], lw=1.6, label="método da viga sobre apoio elástico")
        axs[1].plot([m * se for m in w["M"]], z, color=EF.CORES[0], lw=1.6, label="método da viga sobre apoio elástico")
        axs[2].plot([v * se for v in w["V"]], z, color=EF.CORES[0], lw=1.6, label="método da viga sobre apoio elástico")
        axs[3].plot(normal_estaca(z, r, alt, w["forcas_tirantes"], p), z, color=EF.CORES[0], lw=1.6,
                    label="estática (peso + tirantes)")
    axs[1].axvline(r["M_estaca"], color=EF.CORES[3], lw=1, ls="--", label=f"triagem: M estimado {br(r['M_estaca'], 0)}")
    axs[1].axvline(-r["M_estaca"], color=EF.CORES[3], lw=1, ls="--")
    if par.get("M_Rd_estaca"):
        for s_ in (1, -1):
            axs[1].axvline(s_ * par["M_Rd_estaca"], color=EF.VERMELHO, lw=1, ls="-.",
                           label=f"M_Rd = {br(par['M_Rd_estaca'], 0)}" if s_ == 1 else None)
    if fin:
        pw = fin["parede"]
        zp = [-y for y in pw["y"]]
        axs[0].plot([-u * 1000 for u in pw["ux"]], zp, color=EF.CORES[1], lw=1.4, label=f"PLAXIS ({fin['nome']})")
        if pw.get("M"):
            axs[1].plot([m * se for m in pw["M"]], zp, color=EF.CORES[1], lw=1.4, label="PLAXIS")
        if pw.get("Q"):
            axs[2].plot([q * se for q in pw["Q"]], zp, color=EF.CORES[1], lw=1.4, label="PLAXIS")
        if pw.get("N"):
            axs[3].plot([-n * se for n in pw["N"]], zp, color=EF.CORES[1], lw=1.4, label="PLAXIS")
    axs[0].set_xlabel("deslocamento horizontal (mm)\n+ para a escavação")
    axs[1].set_xlabel("momento fletor (kN·m/estaca)")
    axs[2].set_xlabel("cortante = força horizontal\n(kN/estaca)")
    axs[3].set_xlabel("normal (kN/estaca)\n+ compressão, − tração")
    axs[0].set_ylabel("profundidade (m)")
    _linhas_tirantes(axs, r, H, D)
    if w:
        _marca_max(axs[0], w["u_mm"], z, EF.CORES[0], "mm")
        _marca_max(axs[1], [m * se for m in w["M"]], z, EF.CORES[0], "kN·m", 0)
        _marca_max(axs[2], [v * se for v in w["V"]], z, EF.CORES[0], "kN", 0)
        _marca_max(axs[3], normal_estaca(z, r, alt, w["forcas_tirantes"], p), z, EF.CORES[0], "kN", 0)
    if fin:
        _marca_max(axs[0], [-u * 1000 for u in pw["ux"]], zp, EF.CORES[1], "mm", dy=30)
        for ax_, k_, f_ in ((axs[1], "M", 1), (axs[2], "Q", 1), (axs[3], "N", -1)):
            if pw.get(k_):
                _marca_max(ax_, [f_ * v * se for v in pw[k_]], zp, EF.CORES[1], "kN·m" if k_ == "M" else "kN", 0, dy=30)
    for x in axs:
        _legenda_abaixo(x, dy=-0.2)
    fig.suptitle(f"Esforços na cortina por estaca (espaçamento entre estacas {br(se, 2)} m): {alt['id']}",
                 fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    txt = ""
    if w:
        Nz = normal_estaca([H + D], r, alt, w["forcas_tirantes"], p)[0]
        txt = (f" Na ponta (z = {br(H + D, 2)} m), pela estática: compressão {br(Nz, 0)} kN por estaca "
               f"(peso {br(p['gamma_concreto'] * math.pi * p['D_estaca'] ** 2 / 4 * (H + D), 0)} kN + componente "
               "vertical dos tirantes); sem tração, porque os tirantes inclinados para baixo comprimem a estaca. "
               f"Força horizontal máxima pelo método da viga sobre apoio elástico: {br(max(abs(v) for v in w['V']) * se, 0)} kN por estaca.")
    figs.append((_salvar(fig, pf / f"{pref}_esforcos_cortina.png"),
                 "Deslocamento horizontal, momento fletor, cortante (força horizontal) e normal ao longo da estaca. "
                 "Normal pela estática: N(z) = γc·A·z + Σ T·sen α·s_estaca/s dos tirantes acima de z, sem o atrito "
                 "lateral do solo." + txt,
                 "método da viga sobre apoio elástico e estática (programa)" + ("; PLAXIS 2D (Output)" if fin else "")))

    # 2. empuxos
    if w and w.get("pressoes"):
        pr = w["pressoes"]
        z = pr["z"]
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 6.2), sharey=True)
        a1.plot(pr["ativo_atras"], z, color=EF.VERMELHO, lw=1.2, ls="--", label="ativo de Rankine σ'a (com o mínimo)")
        a1.plot(pr["repouso_atras"], z, color=EF.CINZA, lw=1.0, ls=":", label="repouso K0·σ'v")
        a1.plot(pr["atras"], z, color=EF.CORES[0], lw=1.8, label="mobilizado (método da viga sobre apoio elástico)")
        a1.plot(pr["agua"], z, color=EF.AZUL, lw=1.0, ls="-.", label="água líquida (atrás − frente)")
        pap = r["p_aparente"]
        a1.plot([pap, pap, 0], [0, H, H], color=EF.CORES[3], lw=1.6,
                label=f"triagem: diagrama aparente p_a = {br(pap, 1)} kPa")
        a1.fill_betweenx([0, H], 0, pap, color=EF.CORES[3], alpha=0.12)
        a1.set_xlabel("pressão horizontal atrás da cortina (kPa)")
        zf = [zz for zz, v in zip(z, pr["frente"]) if v is not None]
        a2.plot([v for v in pr["passivo_frente"] if v is not None], zf, color=EF.VERDE, lw=1.2, ls="--",
                label="passivo de Rankine σ'p")
        a2.plot([v / p["FS_passivo"] for v in pr["passivo_frente"] if v is not None], zf, color=EF.VERDE, lw=1.0,
                ls=":", label=f"passivo / FS_passivo ({br(p['FS_passivo'])}), usado na ficha")
        a2.plot([v for v in pr["repouso_frente"] if v is not None], zf, color=EF.CINZA, lw=1.0, ls=":",
                label="repouso K0·σ'v")
        a2.plot([v for v in pr["frente"] if v is not None], zf, color=EF.CORES[0], lw=1.8,
                label="mobilizado (método da viga sobre apoio elástico)")
        a2.set_xlabel("pressão horizontal na frente, abaixo do fundo (kPa)")
        a1.set_ylabel("profundidade (m)")
        _linhas_tirantes([a1, a2], r, H, D)
        _marca_max(a1, pr["atras"], z, EF.CORES[0], "kPa")
        _marca_max(a2, [v for v in pr["frente"] if v is not None], zf, EF.CORES[0], "kPa")
        _legenda_abaixo(a1, dy=-0.12)
        _legenda_abaixo(a2, dy=-0.12)
        fig.suptitle(f"Empuxos na situação final: {alt['id']}", fontsize=10, x=0.01, ha="left")
        fig.tight_layout()
        pt = [zz for zz, e in zip(z, pr["estado_frente"]) if e > 0]
        figs.append((_salvar(fig, pf / f"{pref}_empuxos.png"),
                     "Empuxos efetivos por metro de cortina. Atrás: ativo de Rankine, repouso, diagrama aparente da "
                     "triagem (com a água) e a pressão mobilizada pelo método da viga sobre apoio elástico; na frente (ficha): "
                     "passivo, passivo reduzido e mobilizado."
                     + (f" O passivo foi atingido até {br(max(pt), 2)} m." if pt else " O passivo não foi atingido."),
                     "Rankine (triagem) e método da viga sobre apoio elástico (programa)"))

    # 3. força nos tirantes
    nomes = [li["nome"] for li in r["linhas"]]
    series = [("triagem: T de projeto", [li["T"] for li in r["linhas"]], EF.CORES[3]),
              ("protensão (F_prot · T)", [li["protensao"] for li in r["linhas"]], EF.CINZA)]
    if w:
        series.append(("método da viga sobre apoio elástico (final)", [w["forcas_tirantes"].get(n) or 0 for n in nomes], EF.CORES[0]))
    if fin:
        series.append((f"PLAXIS: máximo das fases", [max([abs(f["tirantes"].get(n) or 0) for f in fases] or [0])
                                                   for n in nomes], EF.CORES[1]))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.4), gridspec_kw={"width_ratios": [1.1, 1]})
    larg = 0.8 / len(series)
    for k, (rot, vals, cor) in enumerate(series):
        xs = [i + (k - (len(series) - 1) / 2) * larg for i in range(len(nomes))]
        b_ = a1.bar(xs, vals, width=larg, color=cor, label=rot)
        a1.bar_label(b_, labels=[br(v, 0) for v in vals], fontsize=6.5, padding=1)
    for i, li in enumerate(r["linhas"]):
        a1.plot([i - 0.45, i + 0.45], [li["T_adm_aco"]] * 2, color=EF.VERMELHO, lw=1.3)
        a1.plot([i - 0.45, i + 0.45], [li["T_adm_bulbo"]] * 2, color=EF.VERDE, lw=1.3, ls="--")
    a1.plot([], [], color=EF.VERMELHO, lw=1.3, label="T_adm do aço")
    a1.plot([], [], color=EF.VERDE, lw=1.3, ls="--", label="T_adm do bulbo")
    a1.set_xticks(range(len(nomes)))
    a1.set_xticklabels([f"{li['nome']}\nz = {br(li['z'], 1)} m" for li in r["linhas"]])
    a1.set_ylabel("força no tirante (kN)")
    a1.grid(True, axis="y")
    _legenda_abaixo(a1, ncol=2, dy=-0.2)
    a1.set_title("Força em cada tirante", fontsize=9)
    if fases:
        for k, n in enumerate(nomes):
            ys = [abs(f["tirantes"].get(n)) if f.get("tirantes", {}).get(n) is not None else None for f in fases]
            xs_ = [i for i, y in enumerate(ys) if y is not None]
            a2.plot(xs_, [y for y in ys if y is not None], color=EF.CORES[k % len(EF.CORES)],
                    marker=EF.MARCAS[k % 6], ms=4, lw=1.2, label=n)
        a2.set_xticks(range(len(fases)))
        a2.set_xticklabels([f["nome"] for f in fases], rotation=35, ha="right", fontsize=7)
        a2.set_ylabel("força (kN)")
        a2.set_title("PLAXIS: força nos tirantes por fase", fontsize=9)
        for k, n in enumerate(nomes):
            ys = [abs(f["tirantes"].get(n)) if f.get("tirantes", {}).get(n) is not None else None for f in fases]
            if any(y is not None for y in ys):
                i = max((i for i, y in enumerate(ys) if y is not None), key=lambda i: ys[i])
                a2.plot([i], [ys[i]], "o", color=EF.CORES[k % len(EF.CORES)], ms=6, zorder=6)
                a2.annotate(f"{n} máx {br(ys[i], 0)} kN", (i, ys[i]), xytext=(-6, 4 - 11 * k), textcoords="offset points",
                            ha="right", fontsize=6.5, color=EF.CORES[k % len(EF.CORES)])
        _legenda_abaixo(a2, ncol=3, dy=-0.35)
        a2.grid(True)
    else:
        comp = [(li["nome"], li["T"] * math.cos(a), li["T"] * math.sin(a)) for li in r["linhas"]]
        xs = range(len(comp))
        b1 = a2.bar([x - 0.2 for x in xs], [c[1] for c in comp], width=0.4, color=EF.CORES[0], label="horizontal T·cos α")
        b2 = a2.bar([x + 0.2 for x in xs], [c[2] for c in comp], width=0.4, color=EF.CORES[2], label="vertical T·sen α")
        a2.bar_label(b1, labels=[br(c[1], 0) for c in comp], fontsize=6.5, padding=1)
        a2.bar_label(b2, labels=[br(c[2], 0) for c in comp], fontsize=6.5, padding=1)
        a2.set_xticks(list(xs))
        a2.set_xticklabels([c[0] for c in comp])
        a2.set_ylabel("componente da força de projeto (kN)")
        a2.set_title(f"Componentes de T (α = {br(alt['alfa'], 0)}°)", fontsize=9)
        _legenda_abaixo(a2, ncol=2, dy=-0.2)
        a2.grid(True, axis="y")
    fig.tight_layout()
    figs.append((_salvar(fig, pf / f"{pref}_forcas_tirantes.png"),
                 "Força em cada tirante: de projeto (triagem), protensão, final pelo método da viga sobre apoio elástico"
                 + (" e máximo do PLAXIS entre as fases" if fin else "") + ", com as capacidades admissíveis do aço "
                 "e do bulbo." + (" À direita, a força por fase no PLAXIS." if fases else
                                  " À direita, as componentes horizontal e vertical da força de projeto."),
                 "triagem e método da viga sobre apoio elástico (programa)" + ("; PLAXIS 2D (Output)" if fin else "")))

    # 4. deslocamento e recalque
    if fin and fin.get("superficie"):
        s = fin["superficie"]
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2))
        a1.plot(s["x"], [u * 1000 for u in s["uy"]], color=EF.CORES[1], lw=1.5, label=f"PLAXIS ({fin['nome']})")
        a1.axhline(-p["recalque_max_mm"], color=EF.VERMELHO, ls="--", lw=1,
                   label=f"recalque máximo admitido ({br(p['recalque_max_mm'], 0)} mm)")
        a1.axhline(0, color="k", lw=0.5)
        a1.set_xlabel("distância da face (m)")
        a1.set_ylabel("u_y (mm): − recalque, + levantamento")
        a1.set_title("Recalque da superfície atrás da cortina", fontsize=9)
        _marca_max(a1, s["x"], [u * 1000 for u in s["uy"]], EF.CORES[1], "mm", coord="x", perfil=False)
        _legenda_abaixo(a1, dy=-0.18)
        a1.grid(True)
        for k, f in enumerate(fases):
            pw = f["parede"]
            a2.plot([-u * 1000 for u in pw["ux"]], [-y for y in pw["y"]], color=EF.CORES[k % len(EF.CORES)],
                    lw=1.2, ls=EF.LINHAS[k % len(EF.LINHAS)], label=f["nome"])
        a2.axvline(p["delta_H_max_pct"] / 100 * H * 1000, color=EF.VERMELHO, ls="--", lw=1,
                   label=f"δ máximo admitido (δ/H = {br(p['delta_H_max_pct'], 2)} %)")
        a2.invert_yaxis()
        a2.axhline(H, color=EF.CINZA, ls="--", lw=0.8)
        a2.set_xlabel("deslocamento horizontal da estaca (mm)")
        a2.set_ylabel("profundidade (m)")
        a2.set_title("Deslocamento da estaca por fase (PLAXIS)", fontsize=9)
        if fases:
            k = len(fases) - 1
            _marca_max(a2, [-u * 1000 for u in fases[-1]["parede"]["ux"]], [-y for y in fases[-1]["parede"]["y"]],
                       EF.CORES[k % len(EF.CORES)], "mm")
        _legenda_abaixo(a2, ncol=2, fs=6.5, dy=-0.18)
        a2.grid(True)
        fig.tight_layout()
        figs.append((_salvar(fig, pf / f"{pref}_recalque_deslocamento.png"),
                     "Recalque da superfície atrás da cortina na última fase de escavação e deslocamento horizontal "
                     "da estaca em cada fase, com os limites dos critérios de aceitação.", "PLAXIS 2D (Output)"))
    elif w:
        fig, ax = plt.subplots(figsize=(5.5, 5.5))
        ax.plot(w["u_mm"], w["z"], color=EF.CORES[0], lw=1.6, label="método da viga sobre apoio elástico")
        ax.axvline(p["delta_H_max_pct"] / 100 * H * 1000, color=EF.VERMELHO, ls="--", lw=1,
                   label=f"δ máximo admitido (δ/H = {br(p['delta_H_max_pct'], 2)} %)")
        ax.set_ylim(H + D + 0.2, -0.2)
        ax.axhline(H, color=EF.CINZA, ls="--", lw=0.8)
        ax.axvline(0, color="k", lw=0.6)
        ax.set_xlabel("deslocamento horizontal (mm)")
        ax.set_ylabel("profundidade (m)")
        ax.grid(True)
        _marca_max(ax, w["u_mm"], w["z"], EF.CORES[0], "mm")
        _legenda_abaixo(ax, dy=-0.12)
        fig.tight_layout()
        figs.append((_salvar(fig, pf / f"{pref}_deslocamento.png"),
                     "Deslocamento horizontal da estaca pelo método da viga sobre apoio elástico, com o limite do critério. "
                     "O recalque da superfície só é calculado no PLAXIS (o Slide e o método da viga sobre apoio elástico não "
                     "dão deslocamento vertical do terreno).", "método da viga sobre apoio elástico (programa)"))
    return figs


# ------------------------------------------------------------------ FS × parâmetro variado
PARAMS = [("n_linhas", "linhas de tirantes", lambda x: x["alt"]["n_linhas"]),
          ("s", "espaçamento horizontal s (m)", lambda x: x["alt"]["s"]),
          ("alfa", "inclinação α (°)", lambda x: x["alt"]["alfa"]),
          ("z1", "profundidade da 1.ª linha z1 (m)", lambda x: x["alt"]["z1"]),
          ("vao", "vão entre linhas (m)", lambda x: x["alt"]["vao"]),
          ("D", "ficha (m)", lambda x: x["manual"]["D"]),
          ("f_protensao", "fator de protensão", lambda x: x["alt"]["f_protensao"]),
          ("L_livre", "maior trecho livre (m)", lambda x: max(li["L_livre"] for li in x["manual"]["linhas"])),
          ("L_bulbo", "maior bulbo (m)", lambda x: max(li["L_bulbo"] for li in x["manual"]["linhas"])),
          ("custo", "custo (R$/m)", lambda x: x["manual"]["custo"]["total"])]


def _legenda_abaixo(ax, ncol=1, fs=7, dy=-0.16):
    """Legenda abaixo do gráfico, fora das curvas."""
    h, l = ax.get_legend_handles_labels()
    if h:
        ax.legend(h, l, fontsize=fs, loc="upper center", bbox_to_anchor=(0.5, dy), ncol=ncol, frameon=False)


def _marca_max(ax, xs, ys, cor, un, n=1, coord="z", nc=2, perfil=True, dy=0):
    """Ponto no máximo (em valor absoluto) da curva, com o valor e a posição (z, ou x da superfície).
    perfil=True: valor no eixo x e profundidade no eixo y; False: posição no eixo x e valor no eixo y."""
    y0, y1 = sorted(ax.get_ylim()) if perfil else (-math.inf, math.inf)
    pts = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None and (y0 <= y <= y1 if perfil else True)]
    if not pts:
        return
    if perfil:
        v, pos = max(((x, y) for x, y in pts), key=lambda t: abs(t[0]))
        xy = (v, pos)
        x0, x1 = ax.get_xlim()
        dir_ = -1 if v > (x0 + x1) / 2 else 1
    else:
        pos, v = max(((x, y) for x, y in pts), key=lambda t: abs(t[1]))
        xy = (pos, v)
        x0, x1 = ax.get_xlim()
        dir_ = -1 if pos > (x0 + x1) / 2 else 1
    ax.plot(*xy, "o", color=cor, ms=5, zorder=6)
    fy = ax.transAxes.inverted().transform(ax.transData.transform(xy))[1]   # 0 = base do gráfico, 1 = topo
    acima = fy < 0.35                       # perto da base: texto para cima; senão, para baixo
    oy = (8 + abs(dy)) if acima else -(8 + abs(dy))
    ax.annotate(f"máx {br(v, n)} {un}\n{coord} = {br(pos, nc)} m", xy, xytext=(7 * dir_, oy),
                textcoords="offset points", ha="left" if dir_ > 0 else "right", va="bottom" if acima else "top",
                fontsize=7, color=cor,
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=cor, lw=0.5, alpha=0.9), zorder=7)


def _grade(n):
    nc = min(n, 3)
    return math.ceil(n / nc), nc


def fs_parametro(analisadas, por_id, p, arquivo, rot_prog):
    """FS do programa × cada parâmetro que variou entre as alternativas calculadas."""
    pts = []
    for h in analisadas:
        it = por_id.get(h["id_alt"])
        if it and h["v"].get("FS") is not None:
            pts.append((it, h["v"]["FS"], h["v"]["aprovado"], h.get("variante") or ""))
    if len(pts) < 2:
        return None
    usados = [(k, rot, f) for k, rot, f in PARAMS if len({round(f(it), 3) for it, *_ in pts}) > 1]
    if not usados:
        return None
    plt = EF.plt()
    nl, nc = _grade(len(usados))
    fig, axs = plt.subplots(nl, nc, figsize=(3.8 * nc, 3.0 * nl), squeeze=False)
    for k, (chave, rot, f) in enumerate(usados):
        ax = axs[k // nc][k % nc]
        for apr, cor, mk, nome in ((True, EF.VERDE, "o", "aprovada"), (False, EF.VERMELHO, "x", "reprovada")):
            xs = [f(it) for it, fs, a, _ in pts if a == apr]
            ys = [fs for it, fs, a, _ in pts if a == apr]
            ax.scatter(xs, ys, color=cor, marker=mk, s=22, label=nome, zorder=3)
        ax.axhline(p["FS_min"], color=EF.VERMELHO, ls="--", lw=0.9, label=f"FS mínimo {br(p['FS_min'], 2)}")
        ax.set_xlabel(rot, fontsize=8.5)
        ax.set_ylabel(f"FS ({rot_prog})", fontsize=8.5)
        ax.grid(True)
    h_, l_ = axs[0][0].get_legend_handles_labels()
    fig.legend(h_, l_, fontsize=7.5, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.04))
    for k in range(len(usados), nl * nc):
        axs[k // nc][k % nc].axis("off")
    fig.suptitle(f"FS × parâmetro variado: {len(pts)} cálculo(s) no {rot_prog}", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    return _salvar(fig, arquivo)


def triagem_parametro(itens, p, arquivo):
    """Triagem: margem mínima (menor folga, 1 = limite) e δ/H da viga × cada parâmetro variado, todas as
    combinações que fecham."""
    ok = [x for x in itens if x.get("manual")]
    if len(ok) < 2:
        return None
    usados = [(k, rot, f) for k, rot, f in PARAMS if len({round(f(x), 3) for x in ok}) > 1]
    if not usados:
        return None
    plt = EF.plt()
    nl, nc = len(usados), 2
    fig, axs = plt.subplots(nl, nc, figsize=(9, 2.5 * nl), squeeze=False)
    for k, (chave, rot, f) in enumerate(usados):
        xs = [f(x) for x in ok]
        m = [min(x["manual"]["margens"].values()) for x in ok]
        dh = [(x.get("viga") or {}).get("delta_H_pct") for x in ok]
        a1, a2 = axs[k]
        a1.scatter(xs, m, s=6, color=EF.CORES[0], alpha=0.35)
        a1.axhline(1.0, color=EF.VERMELHO, ls="--", lw=0.9)
        a1.set_ylabel("margem mínima", fontsize=8.5)
        a1.set_xlabel(rot, fontsize=8.5)
        a1.grid(True)
        xd = [x for x, d in zip(xs, dh) if d is not None]
        a2.scatter(xd, [d for d in dh if d is not None], s=6, color=EF.CORES[1], alpha=0.35)
        a2.axhline(p["delta_H_max_pct"], color=EF.VERMELHO, ls="--", lw=0.9)
        a2.set_ylabel("δ/H (%) pelo método da viga\nsobre apoio elástico", fontsize=8.5)
        a2.set_xlabel(rot, fontsize=8.5)
        a2.grid(True)
    fig.suptitle(f"Triagem: margem mínima e δ/H × parâmetro variado ({len(ok)} combinações que fecham)",
                 fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    return _salvar(fig, arquivo)
