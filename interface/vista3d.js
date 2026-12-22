// Vista 3D (axonométrica) de uma contenção: o corte 2D extrudado para fora do plano, com camadas, paramento,
// cabeças dos grampos/tirantes (pontos no paramento), grampos/tirantes dentro do solo e, se houver, estacas e
// viga de coroamento. Arraste para girar; roda do mouse para
// aproximar. Só SVG, sem bibliotecas, e sem nada do solo grampeado dentro: serve aos outros apps (cortina
// atirantada, cortina em balanço, muros) mudando só o modelo passado. Uso:
//   Vista3D.desenhar(div, {
//     terreno: [[x, y], ...],               // da esquerda (fundo da escavação) para a direita, passando pela face
//     fundo: yMin,                          // base do bloco desenhado
//     camadas: [{yTopo, yBase, cor}],       // faixas horizontais (a primeira pode começar acima de 0)
//     paramento: [[x0, y0], [x1, y1]],      // trecho da face (pé e crista) pintado como paramento
//     elementos: [{p1: [x, y], p2: [x, y], cor?, lw?, cabeca?}],// grampos/tirantes: cabeça e ponta no corte
//     estacas: {x, topo, ponta, espacamento, cor?},   // opcional: estacas verticais (cortina)
//     viga: [b, h],                         // opcional: viga de coroamento no topo da face
//     espacamento: Sh, colunas: 5,          // fileiras fora do plano
//     cotas: "texto da legenda",
//   });
"use strict";
(function () {
  const estado = new WeakMap();

  // recorta um polígono à faixa yb ≤ y ≤ yt (Sutherland–Hodgman em dois semiplanos)
  function faixa(pol, yb, yt) {
    const corta = (pts, dentro, cruza) => {
      const out = [];
      pts.forEach((a, i) => {
        const b = pts[(i + 1) % pts.length], da = dentro(a), db = dentro(b);
        if (da) out.push(a);
        if (da !== db) out.push(cruza(a, b));
      });
      return out;
    };
    const em = (y0) => (a, b) => [a[0] + (b[0] - a[0]) * (y0 - a[1]) / (b[1] - a[1]), y0];
    let r = corta(pol, (q) => q[1] >= yb - 1e-9, em(yb));
    if (r.length) r = corta(r, (q) => q[1] <= yt + 1e-9, em(yt));
    return r;
  }

  function desenhar(div, m) {
    let st = estado.get(div);
    if (!st) {
      st = { yaw: 40, pitch: 24, zoom: 1, m };
      estado.set(div, st);
      let arr = null;
      div.addEventListener("pointerdown", (e) => { arr = [e.clientX, e.clientY]; div.setPointerCapture(e.pointerId); });
      div.addEventListener("pointermove", (e) => {
        if (!arr) return;
        st.yaw += (e.clientX - arr[0]) * 0.5;
        st.pitch = Math.max(-5, Math.min(85, st.pitch + (e.clientY - arr[1]) * 0.4));
        arr = [e.clientX, e.clientY];
        render(div, st);
      });
      div.addEventListener("pointerup", () => { arr = null; });
      div.addEventListener("wheel", (e) => {
        e.preventDefault();
        st.zoom = Math.max(0.5, Math.min(3, st.zoom * (e.deltaY < 0 ? 1.1 : 1 / 1.1)));
        render(div, st);
      }, { passive: false });
      div.addEventListener("dblclick", () => { st.yaw = 40; st.pitch = 24; st.zoom = 1; render(div, st); });
      div.style.touchAction = "none"; div.style.cursor = "grab";
    }
    st.m = m;
    render(div, st);
  }

  function render(div, st) {
    const m = st.m;
    const Z = (m.colunas || 5) * m.espacamento;
    const ter = m.terreno, xmin = ter[0][0], xmax = ter[ter.length - 1][0], yb = m.fundo;
    const solo = [...ter, [xmax, yb], [xmin, yb]];
    const cy = Math.cos(st.yaw * Math.PI / 180), sy = Math.sin(st.yaw * Math.PI / 180);
    const cp = Math.cos(st.pitch * Math.PI / 180), sp = Math.sin(st.pitch * Math.PI / 180);
    const xm = (xmin + xmax) / 2, ym = (Math.max(...ter.map((q) => q[1])) + yb) / 2;
    // mundo: x no corte, y para cima, z para fora do plano (0 a Z); câmera ortográfica girada (yaw, pitch)
    const proj = ([x, y, z]) => {
      const X = x - xm, Y = y - ym, Zz = z - Z / 2;
      const x1 = X * cy + Zz * sy, z1 = -X * sy + Zz * cy;
      return [x1, Y * cp - z1 * sp, Y * sp + z1 * cp];       // tela x, tela y (para cima), profundidade (+ perto)
    };
    const prims = [];
    const face = (pts3, cor, extra = {}) => prims.push(Object.assign({ t: "pol", p: pts3.map(proj), cor }, extra));
    // tampas do corte (z = 0 e z = Z), pintadas por camada
    for (const z of [0, Z]) {
      for (const c of m.camadas) {
        const pol = faixa(solo, Math.max(c.yBase, yb), c.yTopo);
        if (pol.length >= 3) face(pol.map(([x, y]) => [x, y, z]), c.cor, { borda: "#7a6a4a", lw: 0.4 });
      }
    }
    // superfície do terreno (cada trecho extrudado) e laterais do bloco
    ter.forEach((a, i) => {
      if (i === ter.length - 1) return;
      const b = ter[i + 1];
      const ehParamento = m.paramento && Math.abs(a[0] - m.paramento[0][0]) < 1e-6 && Math.abs(a[1] - m.paramento[0][1]) < 1e-6
        && Math.abs(b[0] - m.paramento[1][0]) < 1e-6 && Math.abs(b[1] - m.paramento[1][1]) < 1e-6;
      face([[a[0], a[1], 0], [b[0], b[1], 0], [b[0], b[1], Z], [a[0], a[1], Z]],
        ehParamento ? "#b9bcc2" : "#e8d89a", { borda: ehParamento ? "#e53935" : "#9a8a5a", lw: ehParamento ? 1.4 : 0.6 });
    });
    face([[xmax, ter[ter.length - 1][1], 0], [xmax, yb, 0], [xmax, yb, Z], [xmax, ter[ter.length - 1][1], Z]], "#cdbb9a",
      { borda: "#7a6a4a", lw: 0.5 });
    face([[xmin, yb, 0], [xmax, yb, 0], [xmax, yb, Z], [xmin, yb, Z]], "#b8a682", { borda: "#7a6a4a", lw: 0.5 });
    face([[xmin, ter[0][1], 0], [xmin, yb, 0], [xmin, yb, Z], [xmin, ter[0][1], Z]], "#cdbb9a", { borda: "#7a6a4a", lw: 0.5 });
    // grampos (em pedaços, para a ordem de desenho) e cabeças
    const nc = m.colunas || 5;
    for (const g of m.elementos) {
      for (let k = 0; k < nc; k++) {
        const z = (k + 0.5) * m.espacamento;
        const N = 8;
        for (let s = 0; s < N; s++) {
          const a = s / N, b = (s + 1) / N;
          const A = [g.p1[0] + (g.p2[0] - g.p1[0]) * a, g.p1[1] + (g.p2[1] - g.p1[1]) * a, z];
          const B = [g.p1[0] + (g.p2[0] - g.p1[0]) * b, g.p1[1] + (g.p2[1] - g.p1[1]) * b, z];
          prims.push({ t: "lin", p: [proj(A), proj(B)], cor: g.cor || "#c2185b", lw: g.lw || 1.3 });
        }
        if (g.cabeca !== false) prims.push({ t: "pt", p: [proj([g.p1[0] - 0.02, g.p1[1], z])], cor: "#0d1b7a" });
      }
    }
    const es = m.estacas;
    if (es) {
      const ne = Math.max(Math.floor(Z / es.espacamento + 1e-6), 1);
      for (let j = 0; j < ne; j++) {
        const z = (j + 0.5) * es.espacamento, N = 10;
        for (let k = 0; k < N; k++) {
          const ya = es.topo + (es.ponta - es.topo) * k / N, yb2 = es.topo + (es.ponta - es.topo) * (k + 1) / N;
          prims.push({ t: "lin", p: [proj([es.x, ya, z]), proj([es.x, yb2, z])], cor: es.cor || "#d81b60", lw: 4, frente: true });
        }
      }
    }
    if (m.viga) {
      const [b, h] = m.viga;
      face([[-b / 2, 0, 0], [b / 2, 0, 0], [b / 2, 0, Z], [-b / 2, 0, Z]], "#9e9e9e", { borda: "#555", lw: 0.8 });
      face([[-b / 2, -h, 0], [-b / 2, 0, 0], [-b / 2, 0, Z], [-b / 2, -h, Z]], "#bdbdbd", { borda: "#555", lw: 0.8 });
    }
    // ordem: do mais longe para o mais perto; tampas e faces do solo semitransparentes deixam ver os grampos
    const prof = (q) => q.p.reduce((s, v) => s + v[2], 0) / q.p.length;
    // os elementos ficam sempre dentro do solo: faces atrás do centro do bloco, depois os elementos, depois as
    // faces da frente e, por cima de tudo, as cabeças
    const dc = proj([xm, ym, Z / 2])[2];
    const pf = m.paramento ? proj([(m.paramento[0][0] + m.paramento[1][0]) / 2, (m.paramento[0][1] + m.paramento[1][1]) / 2, Z / 2])[2] : dc + 1;
    const cabecasNaFrente = pf >= dc;
    prims.forEach((q) => {
      const d = prof(q);
      q.d = q.t === "pol" ? (d < dc ? d - 1e6 : d + 1e6) : (q.t === "lin" && !q.frente) || !cabecasNaFrente ? d : 1e9 + d;
    });
    prims.sort((a, b) => a.d - b.d);
    const todos = prims.flatMap((q) => q.p);
    const xs = todos.map((v) => v[0]), ys = todos.map((v) => v[1]);
    const W = 480, Hpx = 330, mg = 14;
    const esc = st.zoom * Math.min((W - 2 * mg) / (Math.max(...xs) - Math.min(...xs)), (Hpx - 2 * mg) / (Math.max(...ys) - Math.min(...ys)));
    const cx = (Math.max(...xs) + Math.min(...xs)) / 2, cyy = (Math.max(...ys) + Math.min(...ys)) / 2;
    const S = (v) => [(W / 2 + (v[0] - cx) * esc).toFixed(1), (Hpx / 2 - (v[1] - cyy) * esc).toFixed(1)];
    let s = `<svg viewBox="0 0 ${W} ${Hpx}" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Times New Roman" font-size="10.5">`;
    for (const q of prims) {
      if (q.t === "pol") s += `<polygon points="${q.p.map((v) => S(v).join(",")).join(" ")}" fill="${q.cor}" fill-opacity="0.78" stroke="${q.borda}" stroke-width="${q.lw}" stroke-linejoin="round"/>`;
      else if (q.t === "lin") { const [a, b] = q.p.map(S); s += `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="${q.cor}" stroke-width="${q.lw || 1.3}" stroke-linecap="round"/>`; }
      else { const [a] = q.p.map(S); s += `<circle cx="${a[0]}" cy="${a[1]}" r="2.6" fill="${q.cor}"/>`; }
    }
    if (m.cotas) s += `<text x="6" y="${Hpx - 6}" fill="#333">${m.cotas}</text>`;
    s += `<text x="${W - 6}" y="14" text-anchor="end" fill="#777" font-size="9.5">arraste para girar · roda para aproximar · duplo clique volta</text>`;
    div.innerHTML = s + "</svg>";
  }

  window.Vista3D = { desenhar };
})();
