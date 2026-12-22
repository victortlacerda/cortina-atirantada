// Cotas editáveis no desenho esquemático (como no GEO5): cada cota do croqui é uma caixinha que mostra o valor do
// campo do formulário e, ao digitar, muda o campo (e o campo muda a caixinha). Não depende do resto do app: serve a
// qualquer croqui em SVG com viewBox. Uso, a cada vez que o croqui é redesenhado:
//   let s = "...svg...";  s += Cotas.linha(x1, y1, x2, y2);          // traço de cota (verde, com marcas)
//   Cotas.desenhar(div, s + "</svg>", [{ campo: "H", x, y, rot: "H", un: "m" }, ...]);   // x, y em unidades do viewBox
// (desenhar troca só o <svg> e mantém as caixinhas, para não perder o foco enquanto você digita)
// O campo é o <input>/<select> #f_<campo> do formulário. Cotas sem campo (só leitura) usam { texto: "1,20" }.
"use strict";
(function () {
  const COR = "#1b8a2e";

  // traço de cota entre dois pontos (unidades do viewBox), com marcas a 45° nas pontas e linhas de chamada opcionais
  function linha(x1, y1, x2, y2, chamada) {
    const m = (x, y) => `<line x1="${x - 4}" y1="${y + 4}" x2="${x + 4}" y2="${y - 4}" stroke="${COR}" stroke-width="1"/>`;
    let s = `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${COR}" stroke-width="0.9"/>` + m(x1, y1) + m(x2, y2);
    for (const c of chamada || []) s += `<line x1="${c[0]}" y1="${c[1]}" x2="${c[2]}" y2="${c[3]}" stroke="${COR}" stroke-width="0.6" stroke-dasharray="3 2"/>`;
    return s;
  }

  // caixinhas HTML por cima do SVG; reaproveita as que já existem (não perde o foco enquanto você digita)
  function sobrepor(div, cotas) {
    const svg = div.querySelector("svg");
    if (!svg) return;
    let cam = div.querySelector(":scope > .cotas-camada");
    if (!cam) {
      cam = document.createElement("div");
      cam.className = "cotas-camada";
      div.style.position = "relative";
      div.append(cam);
    }    // não mover a camada no DOM: mover tira o foco da caixa em edição (desenhar() já põe o SVG antes dela)
    const vb = svg.viewBox.baseVal, r = svg.getBoundingClientRect(), rd = div.getBoundingClientRect();
    const ex = r.width / vb.width, ey = r.height / vb.height;
    const vistas = new Set();
    for (const c of cotas) {
      const id = c.campo || ("txt_" + c.x + "_" + c.y);
      vistas.add(id);
      let caixa = cam.querySelector(`[data-cota="${CSS.escape(id)}"]`);
      if (!caixa) {
        caixa = document.createElement("label");
        caixa.className = "cota" + (c.campo ? "" : " so-leitura");
        caixa.dataset.cota = id;
        if (c.campo) {
          const alvo = document.getElementById("f_" + c.campo);
          const inp = document.createElement("input");
          inp.addEventListener("input", () => {
            inp.style.width = (Math.max(2, inp.value.length) + 0.6) + "ch";
            const f = document.getElementById("f_" + c.campo);
            if (f) { f.value = inp.value; f.dispatchEvent(new Event("input", { bubbles: true })); }
          });
          inp.addEventListener("focus", () => inp.select());
          caixa.append(inp);
          if (alvo) caixa.title = (alvo.closest(".campo")?.querySelector("label")?.textContent || c.campo);
        }
        cam.append(caixa);
      }
      const inp = caixa.querySelector("input");
      const pre = c.rot ? c.rot + " " : "";
      if (inp) {
        const f = document.getElementById("f_" + c.campo);
        if (document.activeElement !== inp && f) inp.value = f.value;
        inp.style.width = (Math.max(2, String(inp.value).length) + 0.6) + "ch";
        caixa.dataset.rot = pre; caixa.dataset.un = c.un || "";
      } else caixa.textContent = pre + c.texto + (c.un ? " " + c.un : "");
      caixa.style.left = (r.left - rd.left + c.x * ex) + "px";
      caixa.style.top = (r.top - rd.top + c.y * ey) + "px";
      caixa.style.transform = `translate(${c.alinha === "esq" ? "0" : c.alinha === "dir" ? "-100%" : "-50%"}, -50%)`;
    }
    cam.querySelectorAll(".cota").forEach((k) => { if (!vistas.has(k.dataset.cota)) k.remove(); });
  }

  const ultimas = new WeakMap();
  const obs = typeof ResizeObserver !== "undefined"
    ? new ResizeObserver((es) => es.forEach((e) => { const c = ultimas.get(e.target); if (c) sobrepor(e.target, c); }))
    : null;

  function desenhar(div, svgTexto, cotas) {
    const velho = div.querySelector(":scope > svg");
    const t = document.createElement("template");
    t.innerHTML = svgTexto.trim();
    if (velho) velho.replaceWith(t.content.firstElementChild); else div.prepend(t.content.firstElementChild);
    if (obs && !ultimas.has(div)) obs.observe(div);     // a janela mudou de largura: recoloca as caixinhas
    ultimas.set(div, cotas);
    sobrepor(div, cotas);
  }

  window.Cotas = { linha, sobrepor, desenhar, COR };
})();
