"""Documento neutro (títulos, parágrafos, equações LaTeX, tabelas, figuras) e os três renderizadores:
HTML (MathJax), LaTeX/PDF (pdflatex, xelatex, lualatex ou tectonic; sem LaTeX, PDF pelo Chrome/Edge
headless a partir do HTML) e Word .docx (python-docx, equações como imagem pelo mathtext do matplotlib).

As equações usam só o subconjunto de LaTeX que o mathtext do matplotlib entende (\\frac, \\sqrt, \\left(,
\\mathrm, \\quad, \\cdot, \\geq ...), para sair igual nos três formatos.
"""
from __future__ import annotations

import base64
import html
import io
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

AZUL = "#1566D1"   # rgb(21, 102, 209)


class Documento:
    def __init__(self, titulo, subtitulo=""):
        self.titulo, self.subtitulo, self.blocos = titulo, subtitulo, []

    def h(self, nivel, texto):
        self.blocos.append(("h", nivel, texto))

    def p(self, texto):
        self.blocos.append(("p", texto))

    def eq(self, latex):
        self.blocos.append(("eq", latex))

    def lista(self, itens):
        self.blocos.append(("lista", list(itens)))

    def tab(self, cab, linhas, legenda=None):
        self.blocos.append(("tab", list(cab), [list(map(str, l)) for l in linhas], legenda))

    def img(self, caminho, legenda=""):
        if caminho and Path(caminho).exists():
            self.blocos.append(("img", str(caminho), legenda))


# ------------------------------------------------------------------ HTML
def para_html(doc: Documento, destino: Path):
    css = (f"body{{font-family:Segoe UI,Arial,sans-serif;max-width:980px;margin:32px auto;padding:0 20px;"
           f"color:#222;line-height:1.45}}h1,h2,h3{{color:{AZUL}}}h1{{font-size:26px}}"
           "table{border-collapse:collapse;margin:10px 0 18px;font-size:13.5px}"
           "td,th{border:1px solid #c9d3e3;padding:4px 9px;text-align:right}th{background:#eaf1fb}"
           "td:first-child,th:first-child{text-align:left}.eq{overflow-x:auto;margin:6px 0}"
           "figure{margin:12px 0}figure img{max-width:100%;border:1px solid #eee}"
           "figcaption{font-size:12.5px;color:#555}.sub{color:#555}"
           "@media print{body{margin:0;max-width:none}h2{page-break-after:avoid}}")
    out = ["<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>",
           f"<title>{html.escape(doc.titulo)}</title><style>{css}</style>",
           "<script>window.MathJax={tex:{inlineMath:[['\\\\(','\\\\)']]},svg:{fontCache:'global'}};</script>",
           "<script async src='https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js'></script></head><body>",
           f"<h1>{html.escape(doc.titulo)}</h1><p class=sub>{html.escape(doc.subtitulo)}</p>"]
    for b in doc.blocos:
        if b[0] == "h":
            out.append(f"<h{b[1] + 1}>{html.escape(b[2])}</h{b[1] + 1}>")
        elif b[0] == "p":
            out.append(f"<p>{_neg_html(html.escape(b[1]))}</p>")
        elif b[0] == "eq":
            out.append(f"<div class=eq>\\[{html.escape(b[1])}\\]</div>")
        elif b[0] == "lista":
            out.append("<ul>" + "".join(f"<li>{_neg_html(html.escape(i))}</li>" for i in b[1]) + "</ul>")
        elif b[0] == "tab":
            t = "<table><tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in b[1]) + "</tr>"
            for l in b[2]:
                t += "<tr>" + "".join(f"<td>{_neg_html(html.escape(c))}</td>" for c in l) + "</tr>"
            out.append(t + "</table>" + (f"<p class=sub>{html.escape(b[3])}</p>" if b[3] else ""))
        elif b[0] == "img":
            dado = base64.b64encode(Path(b[1]).read_bytes()).decode()
            out.append(f"<figure><img src='data:image/png;base64,{dado}'><figcaption>{html.escape(b[2])}</figcaption></figure>")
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
          "Δ": r"$\Delta$", "ₐ": r"$_a$", "–": "--", "—": "---", "μ": r"$\mu$"}


def _tex_txt(s):
    s = re.sub(r"\*\*(.+?)\*\*", lambda m: "\x01" + m.group(1) + "\x02", s)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"),
                 ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("^", r"\^{}")):
        s = s.replace(a, b)
    s = "".join(_TROCA.get(ch, ch) for ch in s)
    return s.replace("\x01", r"\textbf{").replace("\x02", "}")


def para_latex(doc: Documento, pasta: Path, nome: str):
    pasta.mkdir(parents=True, exist_ok=True)
    L = [r"\documentclass[11pt,a4paper]{article}", r"\usepackage[utf8]{inputenc}", r"\usepackage[T1]{fontenc}",
         r"\IfFileExists{brazil.ldf}{\usepackage[brazil]{babel}}{}", r"\usepackage{amsmath,amssymb,graphicx,booktabs,xcolor}",
         r"\usepackage[margin=2.2cm]{geometry}", r"\usepackage[hidelinks]{hyperref}",
         r"\definecolor{azul}{RGB}{21,102,209}",
         r"\usepackage{titlesec}\titleformat*{\section}{\Large\bfseries\color{azul}}"
         r"\titleformat*{\subsection}{\large\bfseries\color{azul}}",
         r"\setlength{\parskip}{4pt}\setlength{\parindent}{0pt}", r"\begin{document}",
         r"{\LARGE\bfseries\color{azul} " + _tex_txt(doc.titulo) + r"}\\[4pt]",
         r"{\small " + _tex_txt(doc.subtitulo) + r"}\par\medskip"]
    n_img = 0
    for b in doc.blocos:
        if b[0] == "h":
            L.append((r"\section*{" if b[1] == 1 else r"\subsection*{") + _tex_txt(b[2]) + "}")
        elif b[0] == "p":
            L.append(_tex_txt(b[1]) + r"\par")
        elif b[0] == "eq":
            L.append(r"\[" + b[1] + r"\]")
        elif b[0] == "lista":
            L.append(r"\begin{itemize}" + "".join(r"\item " + _tex_txt(i) for i in b[1]) + r"\end{itemize}")
        elif b[0] == "tab":
            ncol = len(b[1])
            corpo = (r"\begin{tabular}{l" + "r" * (ncol - 1) + r"}\toprule " + " & ".join(_tex_txt(c) for c in b[1])
                     + r"\\\midrule " + " ".join(" & ".join(_tex_txt(c) for c in l) + r"\\" for l in b[2])
                     + r"\bottomrule\end{tabular}")
            if ncol >= 5:
                corpo = r"\resizebox{\linewidth}{!}{" + corpo + "}"
            L.append(r"\begin{center}\small " + corpo + (r"\\[2pt]{\footnotesize " + _tex_txt(b[3]) + "}" if b[3] else "")
                     + r"\end{center}")
        elif b[0] == "img":
            n_img += 1
            alvo = pasta / f"fig{n_img:02d}.png"
            shutil.copyfile(b[1], alvo)
            L.append(r"\begin{center}\includegraphics[width=0.82\linewidth]{" + alvo.name + r"}\\[2pt]"
                     + r"{\small\itshape " + _tex_txt(b[2]) + r"}\end{center}")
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
def _eq_png(latex, dpi=220):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(0.01, 0.01))
    fig.text(0, 0, f"${latex}$", fontsize=12)
    buf = io.BytesIO()
    fig.savefig(buf, dpi=dpi, bbox_inches="tight", pad_inches=0.04, transparent=False)
    plt.close(fig)
    buf.seek(0)
    return buf


def para_docx(doc: Documento, destino: Path, log=print):
    try:
        from docx import Document as DocxDocument
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt, RGBColor, Cm
    except ImportError:
        log("  .docx não gerado: falta o pacote python-docx (pip install python-docx)")
        return None
    d = DocxDocument()
    st = d.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(11)
    azul = RGBColor(21, 102, 209)
    t = d.add_heading(doc.titulo, 0)
    for r in t.runs:
        r.font.color.rgb = azul
    d.add_paragraph(doc.subtitulo).runs[0].italic = True
    for b in doc.blocos:
        if b[0] == "h":
            hh = d.add_heading(b[2], b[1])
            for r in hh.runs:
                r.font.color.rgb = azul
        elif b[0] in ("p",):
            _par_negrito(d.add_paragraph(), b[1])
        elif b[0] == "lista":
            for i in b[1]:
                _par_negrito(d.add_paragraph(style="List Bullet"), i)
        elif b[0] == "eq":
            par = d.add_paragraph()
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            try:
                img = _eq_png(b[1])
                from PIL import Image
                w, h = Image.open(img).size
                img.seek(0)
                par.add_run().add_picture(img, width=Cm(min(16.0, w / 220 * 2.54)))
            except Exception as e:  # noqa: BLE001
                par.add_run(b[1]).italic = True
                log(f"  equação como texto (mathtext: {str(e)[:80]})")
        elif b[0] == "tab":
            tb = d.add_table(rows=1, cols=len(b[1]))
            tb.style = "Light Grid Accent 1"
            for c, txt in zip(tb.rows[0].cells, b[1]):
                c.text = txt
            for l in b[2]:
                cel = tb.add_row().cells
                for c, txt in zip(cel, l):
                    c.text = txt.replace("**", "")
            if b[3]:
                d.add_paragraph(b[3]).runs[0].italic = True
            else:
                d.add_paragraph()
        elif b[0] == "img":
            d.add_picture(b[1], width=Cm(15))
            cap = d.add_paragraph(b[2])
            cap.runs[0].italic = True
    d.save(destino)
    return destino


def _par_negrito(par, texto):
    for i, parte in enumerate(re.split(r"\*\*", texto)):
        r = par.add_run(parte)
        r.bold = bool(i % 2)
