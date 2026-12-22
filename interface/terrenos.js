// Tipos de terreno atrás da crista, escolhidos por figura (como o quadro Terrain do GEO5).
// Par de grampo/terreno.py: os mesmos tipos, os mesmos campos e o mesmo perfil. Não depende do resto do app,
// para ser copiado para os outros apps. Uso:
//   Terrenos.seletor(selectDoTipo, aoMudar)   // troca o <select> por uma fileira de figuras
//   Terrenos.perfil(p, xc, xmax)              // [[x, y], ...] depois da crista, terminando em x = xmax
"use strict";
(function () {
  const T = {
    HORIZONTAL: "horizontal", INCLINADO: "inclinado sem fim", INCL_HORIZ: "inclinado e horizontal",
    HORIZ_INCL: "horizontal, inclinado e horizontal", BERMA: "dois taludes com berma",
    DESCENDO: "descendo e horizontal", POLIGONAL: "poligonal (pontos)",
  };
  const n = (v, d = 0) => { const x = parseFloat(String(v ?? "").replace(",", ".")); return isFinite(x) ? x : d; };
  const tg = (a) => Math.tan(a * Math.PI / 180);

  function tipoDe(p) {
    if (Object.values(T).includes(p.terreno_tipo)) return p.terreno_tipo;
    return n(p.omega) > 0 ? T.INCL_HORIZ : T.HORIZONTAL;
  }

  function pontosTexto(txt) {
    const out = [];
    for (const par of String(txt || "").split(";")) {
      const v = par.replace(/,/g, ".").trim().split(/\s+/).filter(Boolean);
      if (v.length === 2 && isFinite(+v[0]) && isFinite(+v[1])) out.push([+v[0], +v[1]]);
    }
    return out;
  }

  // pontos relativos à crista e inclinação final (dy/dx), igual a terreno.relativos
  function relativos(p) {
    const t = tipoDe(p), om = n(p.omega), h = n(p.h_omega);
    if (t === T.HORIZONTAL || (t !== T.POLIGONAL && om <= 0)) return [[], 0];
    if (t === T.INCLINADO) return [[], tg(om)];
    if (t === T.INCL_HORIZ) return [[[h / tg(om), h]], 0];
    if (t === T.HORIZ_INCL) { const a = n(p.terreno_a); return [[[a, 0], [a + h / tg(om), h]], 0]; }
    if (t === T.BERMA) {
      const x1 = h / tg(om), b = n(p.berma_b), om2 = n(p.omega2), h2 = n(p.h_omega2);
      const pts = [[x1, h], [x1 + b, h]];
      if (om2 > 0 && h2 > 0) pts.push([x1 + b + h2 / tg(om2), h + h2]);
      return [pts, 0];
    }
    if (t === T.DESCENDO) return [[[h / tg(om), -h]], 0];
    return [pontosTexto(p.terreno_pts).filter((q) => q[0] > 0), 0];
  }

  function perfil(p, xc, xmax) {
    const [rel, m] = relativos(p);
    const out = []; let xa = xc, ya = 0;
    for (const [dx, dy] of rel) {
      let x = xc + dx, y = dy;
      if (x >= xmax - 1e-6) {
        if (x > xa) y = ya + (y - ya) * (xmax - xa) / (x - xa);
        out.push([xmax, y]); return out;
      }
      if (x > xa + 1e-9 || Math.abs(y - ya) > 1e-9) out.push([x, y]);
      xa = x; ya = y;
    }
    out.push([xmax, ya + m * (xmax - xa)]);
    return out;
  }

  // figura de cada tipo (parâmetros só para o desenho do botão)
  const DEMO = {
    [T.HORIZONTAL]: {}, [T.INCLINADO]: { omega: 25 }, [T.INCL_HORIZ]: { omega: 35, h_omega: 1 },
    [T.HORIZ_INCL]: { terreno_a: 0.9, omega: 40, h_omega: 1 },
    [T.BERMA]: { omega: 40, h_omega: 0.7, berma_b: 0.7, omega2: 40, h_omega2: 0.7 },
    [T.DESCENDO]: { omega: 35, h_omega: 0.7 }, [T.POLIGONAL]: { terreno_pts: "0.6 0.4; 1.2 0.2; 1.8 0.9; 2.4 0.6; 3 1.1" },
  };
  function icone(tipo) {
    const p = Object.assign({ terreno_tipo: tipo }, DEMO[tipo]);
    const W = 54, Hh = 38, H = 1.6, xmin = -0.9, xmax = 3.2, ymin = -H - 0.2, ymax = 1.7;
    const X = (x) => (x - xmin) / (xmax - xmin) * W, Y = (y) => (ymax - y) / (ymax - ymin) * Hh;
    const ter = [[xmin, -H], [0, -H], [0, 0], ...perfil(p, 0, xmax)];
    const solo = [...ter, [xmax, ymin], [xmin, ymin]].map(([x, y]) => X(x).toFixed(1) + "," + Y(y).toFixed(1)).join(" ");
    const linha = ter.map(([x, y]) => X(x).toFixed(1) + "," + Y(y).toFixed(1)).join(" ");
    return `<svg viewBox="0 0 ${W} ${Hh}" width="${W}" height="${Hh}" xmlns="http://www.w3.org/2000/svg">` +
      `<defs><pattern id="hach" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">` +
      `<line x1="0" y1="0" x2="0" y2="4" stroke="#c9a640" stroke-width="0.7"/></pattern></defs>` +
      `<polygon points="${solo}" fill="#fbe27a"/><polygon points="${solo}" fill="url(#hach)"/>` +
      `<polyline points="${linha}" fill="none" stroke="#e53935" stroke-width="1.4"/>` +
      `<rect x="${X(0) - 2}" y="${Y(0)}" width="4" height="${Y(-H) - Y(0)}" fill="#d81b9a" stroke="#3a0a2a" stroke-width="0.5"/></svg>`;
  }

  // troca o <select> do tipo por uma fileira de figuras (o select continua no formulário, escondido)
  function seletor(sel, aoMudar) {
    if (!sel || sel.dataset.figuras) return;
    sel.dataset.figuras = "1";
    const linha = document.createElement("div");
    linha.className = "terrenos";
    const nome = document.createElement("div");
    nome.className = "terreno-nome";
    const marcar = () => {
      linha.querySelectorAll("button").forEach((b) => b.classList.toggle("ativa", b.dataset.tipo === sel.value));
      nome.textContent = sel.value;
    };
    for (const o of sel.options) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "terreno"; b.dataset.tipo = o.value; b.title = o.value;
      b.innerHTML = icone(o.value);
      b.addEventListener("click", (e) => {
        e.preventDefault(); sel.value = o.value; marcar();
        sel.dispatchEvent(new Event("change")); if (aoMudar) aoMudar(o.value);
      });
      linha.append(b);
    }
    sel.style.display = "none";
    sel.addEventListener("change", marcar);
    sel.after(linha, nome);
    marcar();
  }

  window.Terrenos = { TIPOS: T, tipoDe, perfil, icone, seletor };
})();
