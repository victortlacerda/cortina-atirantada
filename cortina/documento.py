"""Documento neutro (títulos, parágrafos, equações, tabelas, figuras, referências) e três renderizadores no padrão
técnico da ABNT (NBR 14724, NBR 6024, NBR 6027, NBR 6023 e as normas de apresentação tabular), texto em preto e branco:

- capa; sumário; lista de figuras e de tabelas;
- folha A4, margens superior e esquerda 3 cm, inferior e direita 2 cm; Times New Roman 12; espaço 1,5;
  recuo de 1,25 cm na primeira linha; texto justificado; número da página no canto superior direito;
- seções numeradas (1, 1.1, 1.1.1) por progressão, primárias em MAIÚSCULAS e negrito; numeração automática;
- tabelas e figuras com identificação ACIMA ("Tabela 3 – ...", "Figura 2 – ...") e fonte ABAIXO, em 10 pt;
  tabelas só com traços horizontais (topo, abaixo do cabeçalho, base);
- equações numeradas à direita;
- referências no fim (alinhadas à esquerda, espaço simples);
- texto, títulos e tabelas em preto e branco; figuras, croquis e prints coloridos.

HTML (impressão pelo navegador, que também gera o PDF quando não há LaTeX), LaTeX/PDF e Word .docx.
As equações usam o subconjunto de LaTeX que o mathtext do matplotlib entende, para sair igual nos três formatos.
"""
from __future__ import annotations

import base64
import html
import io
import os
import re
import shutil
import subprocess
from pathlib import Path

FONTE_PADRAO = "elaborada pelo programa"
PROGRAMA = ""      # o fluxo define; com "geo5", os textos saem com os nomes do GEO5 (geo5/nomes.py)


def _programa(doc):
    if PROGRAMA == "geo5":
        from .geo5.nomes import filtrar_documento
        return filtrar_documento(doc)
    return doc


class Documento:
    def __init__(self, titulo, subtitulo="", meta=None):
        """meta: autor, obra, local, data, programa, empresa, natureza (texto da folha de rosto)."""
        self.titulo, self.subtitulo, self.blocos = titulo, subtitulo, []
        self.meta = dict(meta or {})
        self.refs = []

    def h(self, nivel, texto):
        self.blocos.append(("h", nivel, _sem_numero(texto)))

    def p(self, texto):
        self.blocos.append(("p", texto))

    def eq(self, latex):
        self.blocos.append(("eq", latex))

    def lista(self, itens):
        self.blocos.append(("lista", list(itens)))

    def tab(self, cab, linhas, legenda=None, titulo=None, fonte=None):
        """legenda = nota abaixo da tabela; titulo = identificação acima (padrão: o título da seção)."""
        self.blocos.append(("tab", list(cab), [list(map(str, l)) for l in linhas], legenda, titulo, fonte))

    def img(self, caminho, legenda="", fonte=None):
        if caminho and Path(caminho).exists():
            self.blocos.append(("img", str(caminho), legenda, fonte))

    def referencias(self, itens):
        self.refs = list(itens)


def _sem_numero(t):
    """Os títulos são numerados automaticamente: tira a numeração manual ("7.2 Geometria" → "Geometria")."""
    return re.sub(r"^\s*\d+(\.\d+)*\.?\s+", "", t)


def _estrutura(doc):
    """Numera seções, tabelas, figuras e equações. Devolve lista de blocos enriquecidos e o sumário."""
    cont = [0, 0, 0]
    n_tab = n_fig = n_eq = 0
    ultimo = ""
    saida, sumario, figs, tabs = [], [], [], []
    for b in doc.blocos:
        if b[0] == "h":
            nv = min(b[1], 3)
            cont[nv - 1] += 1
            for k in range(nv, 3):
                cont[k] = 0
            num = ".".join(str(c) for c in cont[:nv])
            ultimo = b[2]
            sumario.append((nv, num, b[2]))
            saida.append(("h", nv, num, b[2]))
        elif b[0] == "tab":
            n_tab += 1
            tit = b[4] or ultimo
            tabs.append((n_tab, tit))
            saida.append(("tab", n_tab, tit, b[1], b[2], b[3], b[5] or FONTE_PADRAO))
        elif b[0] == "img":
            n_fig += 1
            figs.append((n_fig, b[2]))
            saida.append(("img", n_fig, b[1], b[2], b[3] or FONTE_PADRAO))
        elif b[0] == "eq":
            n_eq += 1
            saida.append(("eq", n_eq, b[1]))
        else:
            saida.append(b)
    return saida, sumario, figs, tabs


def _cinza_png(caminho):
    """PNG com fundo branco, em cores (bytes). Só o texto da memória é preto e branco."""
    try:
        from PIL import Image
        im = Image.open(caminho)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            fundo = Image.new("RGBA", im.size, (255, 255, 255, 255))
            fundo.alpha_composite(im)
            im = fundo
        buf = io.BytesIO()
        im.convert("RGB").save(buf, format="PNG")
        return buf.getvalue()
    except Exception:  # noqa: BLE001
        return Path(caminho).read_bytes()


def _maiusc(t):
    return t.upper()


# ------------------------------------------------------------------ HTML
CSS = """
@page { size: A4; margin: 3cm 2cm 2cm 3cm;
        @top-right { content: counter(page); font: 10pt 'Times New Roman', Times, serif; } }
@page capa { @top-right { content: none; } }
body { font-family: 'Times New Roman', Times, serif; font-size: 12pt; line-height: 1.5; color: #000;
       background: #fff; max-width: 16cm; margin: 1.5cm auto; text-align: justify; }
.capa { page: capa; height: 22cm; display: flex; flex-direction: column; justify-content: space-between;
        text-align: center; break-after: page; text-transform: uppercase; font-weight: bold; }
.capa .meio { font-size: 14pt; } .capa .sub { font-weight: normal; text-transform: none; font-size: 12pt; }
.capa .rodape { font-weight: normal; }
.prelim { break-after: page; }
.prelim h1 { text-align: center; }
h1, h2, h3 { font-size: 12pt; margin: 1.5em 0 0.75em; text-align: left; break-after: avoid; }
h1 { font-weight: bold; text-transform: uppercase; } h2 { font-weight: bold; } h3 { font-weight: normal; font-style: italic; }
h1.secao { break-before: page; }
p { margin: 0 0 0.5em; text-indent: 1.25cm; }
ul { margin: 0 0 0.5em 1.25cm; padding-left: 0.6cm; }
.sumario p, .lista p { text-indent: 0; margin: 0; text-align: left; } .sumario .n1 { font-weight: bold; text-transform: uppercase; }
.sumario .n2 { padding-left: 1cm; } .sumario .n3 { padding-left: 2cm; font-style: italic; }
.lista p { text-indent: 0; margin: 0; }
.ident { font-size: 10pt; text-align: center; text-indent: 0; margin: 1em 0 0.2em; line-height: 1.2; break-after: avoid; }
.fonte { font-size: 10pt; text-indent: 0; margin: 0.2em 0 1em; line-height: 1.2; text-align: left; }
table { border-collapse: collapse; margin: 0 auto; font-size: 10pt; line-height: 1.2; text-align: right;
        border-top: 1.2px solid #000; border-bottom: 1.2px solid #000; }
th { border-bottom: 0.8px solid #000; font-weight: bold; padding: 3px 6px; text-align: center; vertical-align: bottom; }
td { padding: 2px 6px; vertical-align: top; }
td:first-child, th:first-child { text-align: left; }
figure { margin: 0; text-align: center; break-inside: avoid; }
figure img { max-width: 100%; }
.eq { display: flex; align-items: center; margin: 0.5em 0; } .eq .c { flex: 1; text-align: center; }
.eq .n { width: 2cm; text-align: right; }
.refs p { text-indent: 0; text-align: left; line-height: 1.0; margin: 0 0 1em; }
@media print { body { margin: 0; max-width: none; } }
@media screen { body { padding: 0 1cm; } .capa { border-bottom: 1px solid #000; margin-bottom: 2cm; } }
"""


def para_html(doc: Documento, destino: Path):
    doc = _programa(doc)
    blocos, sumario, figs, tabs = _estrutura(doc)
    m = doc.meta
    e = html.escape
    out = ["<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>",
           f"<title>{e(doc.titulo)}</title><style>{CSS}</style>",
           "<script>window.MathJax={tex:{inlineMath:[['\\\\(','\\\\)']]},svg:{fontCache:'global'}};</script>",
           "<script async src='https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js'></script></head><body>"]
    # capa
    out.append("<div class=capa>"
               f"<div>{e(m.get('empresa') or '')}<br>{e(m.get('autor') or '')}</div>"
               f"<div class=meio>{e(doc.titulo)}<br><span class=sub>{e(m.get('natureza') or doc.subtitulo)}</span></div>"
               f"<div class=rodape>{e(m.get('obra') or '')}<br>{e(m.get('local') or '')}<br>{e(m.get('data') or '')}</div>"
               "</div>")
    # sumário e listas
    out.append("<div class='prelim sumario'><h1>Sumário</h1>" + "".join(
        f"<p class=n{nv}>{num} {e(_maiusc(t) if nv == 1 else t)}</p>" for nv, num, t in sumario)
        + ("<p class=n1>Referências</p>" if doc.refs else "") + "</div>")
    if figs:
        out.append("<div class='prelim lista'><h1>Lista de figuras</h1>" + "".join(
            f"<p>Figura {n} – {e(t)}</p>" for n, t in figs) + "</div>")
    if tabs:
        out.append("<div class='prelim lista'><h1>Lista de tabelas</h1>" + "".join(
            f"<p>Tabela {n} – {e(t)}</p>" for n, t in tabs) + "</div>")
    for b in blocos:
        if b[0] == "h":
            cls = " class=secao" if b[1] == 1 else ""
            out.append(f"<h{b[1]}{cls}>{b[2]} {e(b[3])}</h{b[1]}>")
        elif b[0] == "p":
            out.append(f"<p>{_neg_html(e(b[1]))}</p>")
        elif b[0] == "eq":
            out.append(f"<div class=eq><div class=c>\\[{e(b[2])}\\]</div><div class=n>({b[1]})</div></div>")
        elif b[0] == "lista":
            out.append("<ul>" + "".join(f"<li>{_neg_html(e(i))}</li>" for i in b[1]) + "</ul>")
        elif b[0] == "tab":
            _, n, tit, cab, linhas, nota, fonte = b
            t = f"<p class=ident>Tabela {n} – {e(tit)}</p><table><tr>" + "".join(f"<th>{e(c)}</th>" for c in cab) + "</tr>"
            for l in linhas:
                t += "<tr>" + "".join(f"<td>{_neg_html(e(c))}</td>" for c in l) + "</tr>"
            t += "</table>"
            t += f"<p class=fonte>Fonte: {e(fonte)}.</p>"
            if nota:
                t += f"<p class=fonte>Nota: {e(nota)}</p>"
            out.append(t)
        elif b[0] == "img":
            _, n, arq, leg, fonte = b
            dado = base64.b64encode(_cinza_png(arq)).decode()
            out.append(f"<figure><p class=ident>Figura {n} – {e(leg)}</p><img src='data:image/png;base64,{dado}'>"
                       f"<p class=fonte>Fonte: {e(fonte)}.</p></figure>")
    if doc.refs:
        out.append("<h1 class=secao>Referências</h1><div class=refs>" +
                   "".join(f"<p>{_neg_html(e(r))}</p>" for r in doc.refs) + "</div>")
    out.append("</body></html>")
    destino.write_text("\n".join(out), encoding="utf-8")
    return destino


def _neg_html(s):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)


# ------------------------------------------------------------------ LaTeX / PDF
_TROCA = {"φ": r"$\phi$", "γ": r"$\gamma$", "σ": r"$\sigma$", "δ": r"$\delta$", "α": r"$\alpha$",
          "Σ": r"$\Sigma$", "ν": r"$\nu$", "ψ": r"$\psi$", "≥": r"$\geq$", "≤": r"$\leq$", "−": "--",
          "·": r"$\cdot$", "′": "'", "’": "'", "°": r"$^\circ$", "³": r"$^3$", "²": r"$^2$", "₀": r"$_0$",
          "√": r"$\surd$", "×": r"$\times$", "≈": r"$\approx$", "→": r"$\rightarrow$", "~": r"$\sim$",
          "Δ": r"$\Delta$", "ₐ": r"$_a$", "–": "--", "—": "---", "μ": r"$\mu$", "θ": r"$\theta$",
          "⁴": r"$^4$", "⁹": r"$^9$", "¹": r"$^1$", "⁰": r"$^0$", "ε": r"$\varepsilon$", "π": r"$\pi$"}


def _tex_txt(s):
    s = re.sub(r"\*\*(.+?)\*\*", lambda m: "\x01" + m.group(1) + "\x02", s)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"),
                 ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("^", r"\^{}")):
        s = s.replace(a, b)
    s = "".join(_TROCA.get(ch, ch) for ch in s)
    return s.replace("\x01", r"\textbf{").replace("\x02", "}")


def para_latex(doc: Documento, pasta: Path, nome: str):
    doc = _programa(doc)
    pasta.mkdir(parents=True, exist_ok=True)
    blocos, _, _, _ = _estrutura(doc)
    m = doc.meta
    L = [r"\documentclass[12pt,a4paper]{article}", r"\usepackage[utf8]{inputenc}", r"\usepackage[T1]{fontenc}",
         r"\IfFileExists{brazil.ldf}{\usepackage[brazil]{babel}}{}", r"\usepackage{mathptmx}",
         r"\usepackage{amsmath,amssymb,graphicx,booktabs,setspace,indentfirst,fancyhdr,titlesec,tocloft}",
         r"\usepackage[top=3cm,left=3cm,bottom=2cm,right=2cm]{geometry}", r"\usepackage[hidelinks]{hyperref}",
         r"\onehalfspacing\setlength{\parindent}{1.25cm}",
         r"\pagestyle{fancy}\fancyhf{}\fancyhead[R]{\small\thepage}\renewcommand{\headrulewidth}{0pt}",
         r"\titleformat{\section}{\normalsize\bfseries\MakeUppercase}{\thesection}{0.5em}{}",
         r"\titleformat{\subsection}{\normalsize\bfseries}{\thesubsection}{0.5em}{}",
         r"\titleformat{\subsubsection}{\normalsize\itshape}{\thesubsubsection}{0.5em}{}",
         r"\renewcommand{\contentsname}{\centering SUMÁRIO}",
         r"\newcounter{tababnt}\newcounter{figabnt}", r"\begin{document}",
         r"\begin{titlepage}\centering\bfseries\MakeUppercase{" + _tex_txt(m.get("empresa") or "") + r"}\\"
         + _tex_txt(m.get("autor") or "") + r"\vfill{\large\MakeUppercase{" + _tex_txt(doc.titulo) + r"}}\\[6pt]"
         + r"{\normalfont " + _tex_txt(m.get("natureza") or doc.subtitulo) + r"}\vfill{\normalfont "
         + _tex_txt(m.get("obra") or "") + r"\\" + _tex_txt(m.get("local") or "") + r"\\" + _tex_txt(m.get("data") or "")
         + r"}\end{titlepage}", r"\tableofcontents\clearpage"]
    n_img = 0
    for b in blocos:
        if b[0] == "h":
            cmd = {1: r"\clearpage\section{", 2: r"\subsection{", 3: r"\subsubsection{"}[b[1]]
            L.append(cmd + _tex_txt(b[3]) + "}")
        elif b[0] == "p":
            L.append(_tex_txt(b[1]) + r"\par")
        elif b[0] == "eq":
            L.append(r"\begin{equation}" + b[2] + r"\end{equation}")
        elif b[0] == "lista":
            L.append(r"\begin{itemize}" + "".join(r"\item " + _tex_txt(i) for i in b[1]) + r"\end{itemize}")
        elif b[0] == "tab":
            _, n, tit, cab, linhas, nota, fonte = b
            ncol = len(cab)
            corpo = (r"\begin{tabular}{l" + "r" * (ncol - 1) + r"}\toprule " + " & ".join(r"\textbf{" + _tex_txt(c) + "}" for c in cab)
                     + r"\\\midrule " + " ".join(" & ".join(_tex_txt(c) for c in l) + r"\\" for l in linhas)
                     + r"\bottomrule\end{tabular}")
            if ncol >= 5:
                corpo = r"\resizebox{\linewidth}{!}{" + corpo + "}"
            L.append(r"\begin{center}\small\singlespacing " + f"Tabela {n} -- " + _tex_txt(tit) + r"\\[2pt]" + corpo
                     + r"\\[2pt]\begin{flushleft}\footnotesize Fonte: " + _tex_txt(fonte) + "."
                     + ((r"\\Nota: " + _tex_txt(nota)) if nota else "") + r"\end{flushleft}\end{center}")
        elif b[0] == "img":
            _, n, arq, leg, fonte = b
            n_img += 1
            alvo = pasta / f"fig{n_img:02d}.png"
            alvo.write_bytes(_cinza_png(arq))
            L.append(r"\begin{center}\small\singlespacing " + f"Figura {n} -- " + _tex_txt(leg) + r"\\[2pt]"
                     + r"\includegraphics[width=0.9\linewidth]{" + alvo.name + r"}\\[2pt]"
                     + r"\begin{flushleft}\footnotesize Fonte: " + _tex_txt(fonte) + r".\end{flushleft}\end{center}")
    if doc.refs:
        L.append(r"\clearpage\section*{REFERÊNCIAS}\addcontentsline{toc}{section}{REFERÊNCIAS}\singlespacing")
        L += [r"\noindent " + _tex_txt(r) + r"\par\medskip" for r in doc.refs]
    L.append(r"\end{document}")
    tex = pasta / f"{nome}.tex"
    tex.write_text("\n".join(L), encoding="utf-8")
    return tex


def _motores_latex():
    nomes = ["pdflatex", "xelatex", "lualatex", "tectonic"]
    extras = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/MiKTeX/miktex/bin/x64",
              Path("C:/Program Files/MiKTeX/miktex/bin/x64")]
    for n in nomes:
        achado = shutil.which(n)
        if achado:
            yield n, achado
        for e in extras:
            cand = e / (n + ".exe")
            if cand.exists():
                yield n, str(cand)


def _navegador():
    for c in (shutil.which("chrome"), shutil.which("google-chrome"), shutil.which("msedge"),
              "C:/Program Files/Google/Chrome/Application/chrome.exe",
              "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
              "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
              "C:/Program Files/Microsoft/Edge/Application/msedge.exe"):
        if c and Path(c).exists():
            return c
    return None


def para_pdf(tex: Path, html_arq: Path, log=print):
    """PDF pelo LaTeX; sem LaTeX instalado (ou se falhar), imprime o HTML pelo Chrome/Edge headless."""
    pdf = tex.with_suffix(".pdf")
    for nome, exe in _motores_latex():
        cmd = [exe, tex.name] if nome == "tectonic" else [exe, "-interaction=nonstopmode", "-halt-on-error", tex.name]
        try:
            for _ in range(1 if nome == "tectonic" else 2):
                r = subprocess.run(cmd, cwd=tex.parent, capture_output=True, text=True, timeout=300)
            if pdf.exists() and r.returncode == 0:
                log(f"  PDF gerado com {nome}")
                return pdf, nome
            log(f"  {nome} falhou (veja {tex.with_suffix('.log').name})")
        except Exception as e:  # noqa: BLE001
            log(f"  {nome} falhou: {e}")
    nav = _navegador()
    if nav:
        cmd = [nav, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=20000",
               f"--print-to-pdf={pdf}", html_arq.resolve().as_uri()]
        try:
            subprocess.run(cmd, capture_output=True, timeout=180)
            if pdf.exists():
                log("  PDF gerado pelo navegador a partir do HTML (sem LaTeX instalado)")
                return pdf, "navegador"
        except Exception as e:  # noqa: BLE001
            log(f"  navegador falhou: {e}")
    log("  PDF não gerado: instale o MiKTeX (miktex.org) ou use o .tex/.html")
    return None, None


# ------------------------------------------------------------------ Word
def _mathtext(latex):
    """O matplotlib (mathtext) não conhece alguns comandos do LaTeX: troca pelos equivalentes."""
    import re
    t = re.sub(r"\\text\{([^}]*)\}", lambda m: r"\mathrm{" + m.group(1).replace(" ", r"\ ") + "}", latex)
    t = t.replace(r"\left", "").replace(r"\right", "").replace(r"\!", "").replace(r"\;", r"\ ")
    t = t.replace(r"\geq", r"\geq").replace(r"\Rightarrow", r"\Rightarrow")
    return t


def _eq_png(latex, dpi=220):
    latex = _mathtext(latex)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["mathtext.fontset"] = "stix"
    fig = plt.figure(figsize=(0.01, 0.01))
    fig.text(0, 0, f"${latex}$", fontsize=12)
    buf = io.BytesIO()
    fig.savefig(buf, dpi=dpi, bbox_inches="tight", pad_inches=0.04, transparent=False)
    plt.close(fig)
    buf.seek(0)
    return buf


def para_docx(doc: Documento, destino: Path, log=print):
    doc = _programa(doc)
    try:
        from docx import Document as DocxDocument
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Pt, Cm, RGBColor
    except ImportError:
        log("  .docx não gerado: falta o pacote python-docx (pip install python-docx)")
        return None
    blocos, sumario, figs, tabs = _estrutura(doc)
    m = doc.meta
    d = DocxDocument()
    for sec in d.sections:
        sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
        sec.top_margin, sec.left_margin, sec.bottom_margin, sec.right_margin = Cm(3), Cm(3), Cm(2), Cm(2)
        sec.different_first_page_header_footer = True
    preto = RGBColor(0, 0, 0)

    def fonte_estilo(st, tam=12, negrito=None, italico=None):
        st.font.name, st.font.size, st.font.color.rgb = "Times New Roman", Pt(tam), preto
        rpr = st.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rpr.append(rf)
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rf.set(qn(a), "Times New Roman")
        if negrito is not None:
            st.font.bold = negrito
        if italico is not None:
            st.font.italic = italico

    st = d.styles["Normal"]
    fonte_estilo(st)
    pf = st.paragraph_format
    pf.line_spacing, pf.first_line_indent, pf.space_after = 1.5, Cm(1.25), Pt(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for nv in (1, 2, 3):
        hs = d.styles[f"Heading {nv}"]
        fonte_estilo(hs, 12, negrito=nv < 3, italico=nv == 3)
        hs.paragraph_format.space_before, hs.paragraph_format.space_after = Pt(18), Pt(12)
        hs.paragraph_format.first_line_indent = Cm(0)
        hs.paragraph_format.keep_with_next = True
    # número da página no canto superior direito (a capa não tem)
    hdr = d.sections[0].header.paragraphs[0]
    hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _campo(hdr, "PAGE", OxmlElement, qn, tam=Pt(10))

    def par(texto="", alinh=None, tam=None, recuo=True, negrito=False, esp=None):
        p_ = d.add_paragraph()
        if alinh is not None:
            p_.alignment = alinh
        if not recuo:
            p_.paragraph_format.first_line_indent = Cm(0)
        if esp is not None:
            p_.paragraph_format.line_spacing = esp
        _par_negrito(p_, texto, tam=tam, negrito=negrito)
        return p_

    # capa
    C = WD_ALIGN_PARAGRAPH.CENTER
    par((m.get("empresa") or "").upper(), C, recuo=False, negrito=True)
    par((m.get("autor") or "").upper(), C, recuo=False, negrito=True)
    for _ in range(9):
        par(recuo=False)
    par(doc.titulo.upper(), C, recuo=False, negrito=True, tam=Pt(14))
    par(m.get("natureza") or doc.subtitulo, C, recuo=False)
    for _ in range(9):
        par(recuo=False)
    for k in ("obra", "local", "data"):
        par(m.get(k) or "", C, recuo=False)
    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    # sumário (campo do Word: clique com o botão direito > Atualizar campo)
    par("SUMÁRIO", C, recuo=False, negrito=True)
    p_ = d.add_paragraph()
    p_.paragraph_format.first_line_indent = Cm(0)
    _campo(p_, 'TOC \\o "1-3" \\h \\z \\u', OxmlElement, qn,
           texto="Clique com o botão direito aqui e escolha 'Atualizar campo' para montar o sumário.")
    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    if figs:
        par("LISTA DE FIGURAS", C, recuo=False, negrito=True)
        for n, t in figs:
            par(f"Figura {n} – {t}", recuo=False, esp=1.0)
        d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    if tabs:
        par("LISTA DE TABELAS", C, recuo=False, negrito=True)
        for n, t in tabs:
            par(f"Tabela {n} – {t}", recuo=False, esp=1.0)
    for b in blocos:
        if b[0] == "h":
            if b[1] == 1:      # seção primária começa em página nova
                d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
            txt = f"{b[2]} {b[3].upper() if b[1] == 1 else b[3]}"
            hh = d.add_heading(txt, b[1])
            for r in hh.runs:
                r.font.color.rgb = preto
                r.font.name = "Times New Roman"
        elif b[0] == "p":
            par(b[1])
        elif b[0] == "lista":
            for i in b[1]:
                p_ = d.add_paragraph(style="List Bullet")
                p_.paragraph_format.first_line_indent = Cm(0)
                _par_negrito(p_, i)
        elif b[0] == "eq":
            p_ = d.add_paragraph()
            p_.alignment = C
            try:
                img = _eq_png(b[2])
                from PIL import Image
                w, _h = Image.open(img).size
                img.seek(0)
                p_.add_run().add_picture(img, width=Cm(min(13.0, w / 220 * 2.54)))
            except Exception as e:  # noqa: BLE001
                p_.add_run(b[2]).italic = True
                log(f"  equação como texto (mathtext: {str(e)[:80]})")
            p_.add_run(f"\t({b[1]})")
        elif b[0] == "tab":
            _, n, tit, cab, linhas, nota, fonte = b
            ident = par(f"Tabela {n} – {tit}", C, tam=Pt(10), recuo=False, esp=1.0)
            ident.paragraph_format.keep_with_next = True
            tb = d.add_table(rows=1, cols=len(cab))
            tb.alignment = WD_TABLE_ALIGNMENT.CENTER
            for c, txt in zip(tb.rows[0].cells, cab):
                _cel(c, txt, True, Pt(9), Cm)
            for l in linhas:
                for c, txt in zip(tb.add_row().cells, l):
                    _cel(c, txt, False, Pt(9), Cm)
            _bordas_abnt(tb, OxmlElement, qn)
            par(f"Fonte: {fonte}.", tam=Pt(10), recuo=False, esp=1.0)
            if nota:
                par(f"Nota: {nota}", tam=Pt(10), recuo=False, esp=1.0)
            par(recuo=False, esp=1.0)
        elif b[0] == "img":
            _, n, arq, leg, fonte = b
            ident = par(f"Figura {n} – {leg}", C, tam=Pt(10), recuo=False, esp=1.0)
            ident.paragraph_format.keep_with_next = True
            p_ = d.add_paragraph()
            p_.alignment = C
            p_.paragraph_format.first_line_indent = Cm(0)
            p_.paragraph_format.keep_with_next = True
            p_.add_run().add_picture(io.BytesIO(_cinza_png(arq)), width=Cm(15))
            par(f"Fonte: {fonte}.", tam=Pt(10), recuo=False, esp=1.0)
            par(recuo=False, esp=1.0)
    if doc.refs:
        d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        hh = d.add_heading("REFERÊNCIAS", 1)
        for r in hh.runs:
            r.font.color.rgb = preto
        for r in doc.refs:
            p_ = par(r, WD_ALIGN_PARAGRAPH.LEFT, recuo=False, esp=1.0)
            p_.paragraph_format.space_after = Pt(12)
    d.save(destino)
    return destino


def _campo(paragrafo, instrucao, OxmlElement, qn, texto="", tam=None):
    run = paragrafo.add_run()
    if tam:
        run.font.size = tam
    f1 = OxmlElement("w:fldChar")
    f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = instrucao
    f2 = OxmlElement("w:fldChar")
    f2.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t")
    t.text = texto
    f3 = OxmlElement("w:fldChar")
    f3.set(qn("w:fldCharType"), "end")
    for el in (f1, it, f2, t, f3):
        run._r.append(el)


def _cel(cel, texto, negrito, tam, Cm):
    cel.text = ""
    p_ = cel.paragraphs[0]
    p_.paragraph_format.first_line_indent = Cm(0)
    p_.paragraph_format.line_spacing = 1.0
    for i, parte in enumerate(re.split(r"\*\*", texto)):
        r = p_.add_run(parte)
        r.bold = negrito or bool(i % 2)
        r.font.size = tam
        r.font.name = "Times New Roman"


def _bordas_abnt(tb, OxmlElement, qn):
    """Só traços horizontais: topo e base da tabela e abaixo do cabeçalho."""
    tblPr = tb._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for lado, val in (("top", "single"), ("bottom", "single"), ("left", "nil"), ("right", "nil"),
                      ("insideH", "nil"), ("insideV", "nil")):
        el = OxmlElement(f"w:{lado}")
        el.set(qn("w:val"), val)
        if val == "single":
            el.set(qn("w:sz"), "8")
            el.set(qn("w:color"), "000000")
        b.append(el)
    tblPr.append(b)
    for c in tb.rows[0].cells:
        tcPr = c._tc.get_or_add_tcPr()
        bd = OxmlElement("w:tcBorders")
        el = OxmlElement("w:bottom")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "6")
        el.set(qn("w:color"), "000000")
        bd.append(el)
        tcPr.append(bd)


def _par_negrito(par, texto, tam=None, negrito=False):
    for i, parte in enumerate(re.split(r"\*\*", texto)):
        r = par.add_run(parte)
        r.bold = negrito or bool(i % 2)
        if tam:
            r.font.size = tam
