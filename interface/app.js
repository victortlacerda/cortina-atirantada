// Interface da cortina atirantada: formulário a partir do esquema do servidor, croquis ao vivo e execução.
"use strict";
let ESQ = null, PROG = "", grupoAtivo = "", timer = null, nLog = 0, poll = null;
const $ = (s) => document.querySelector(s);
const el = (tag, attrs = {}, ...filhos) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null) e.setAttribute(k, v);
  }
  for (const f of filhos) if (f !== null && f !== undefined) e.append(f.nodeType ? f : document.createTextNode(f));
  return e;
};
const num = (v, d = 0) => { const x = parseFloat(String(v).replace(",", ".")); return isFinite(x) ? x : d; };
const br = (x, n = 2) => (x === null || x === undefined || x === "") ? "—" :
  Number(x).toLocaleString("pt-BR", { minimumFractionDigits: n, maximumFractionDigits: n });
const lista = (v) => String(v).includes(";") ? String(v).split(";").map((s) => s.trim()).filter(Boolean)
  : String(v).replace(/,/g, " ").split(/\s+/).filter(Boolean);
const listaNum = (v) => lista(v).map((s) => parseFloat(s.replace(",", "."))).filter((x) => isFinite(x));

async function api(url, corpo) {
  const r = await fetch(url, corpo === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo) });
  return r.json();
}

// ------------------------------------------------------------------ formulário
// lista com opções conhecidas: caixas de marcar (+ "outros valores" digitados, quando a lista aceita números livres)
function campoMulti(c, valor) {
  const itens = lista(Array.isArray(valor) ? valor.join(", ") : valor ?? "");
  const mesmo = (a, b) => String(a).toLowerCase() === String(b).toLowerCase()
    || (isFinite(num(a, NaN)) && num(a, NaN) === num(b, NaN));
  const oculto = el("input", { id: "f_" + c.k, type: "hidden", value: itens.join(", ") });
  const caixas = c.opcoes.map((o) => {
    const cb = el("input", { type: "checkbox", value: o });
    cb.checked = itens.some((v) => mesmo(v, o));
    return cb;
  });
  const extras = itens.filter((v) => !c.opcoes.some((o) => mesmo(v, o)));
  const outros = c.livre ? el("input", { type: "text", class: "outros", placeholder: "outros valores",
    value: extras.join(", ") }) : null;
  const atualizar = () => {
    oculto.value = [...caixas.filter((x) => x.checked).map((x) => x.value), ...(outros ? lista(outros.value) : [])].join(", ");
    agendar();
  };
  caixas.forEach((x) => x.addEventListener("change", atualizar));
  if (outros) outros.addEventListener("input", atualizar);
  const grupo = el("div", { class: "multi" }, ...caixas.map((x) => el("label", { class: "marca" }, x, " " + x.value)),
    outros, oculto);
  grupo.addEventListener("focusin", () => { grupoAtivo = c.g; desenhar(); });
  return el("div", { class: "campo largo" }, el("label", {}, c.rot), grupo, el("span", { class: "un" }, c.un || ""),
    c.ajuda ? el("div", { class: "ajuda" }, c.ajuda) : null);
}

function campoHTML(c, valor) {
  if (c.tipo === "lista" && c.opcoes) return campoMulti(c, valor);
  let inp;
  if (c.tipo === "opcao") {
    inp = el("select", { id: "f_" + c.k });
    for (const o of c.opcoes) inp.append(el("option", { value: o }, (c.rotulos && c.rotulos[o]) || o));
    inp.value = valor;
  } else {
    inp = el("input", { id: "f_" + c.k, type: c.k.includes("senha") ? "password" : "text", value: valor ?? "" });
  }
  inp.addEventListener("input", agendar);
  inp.addEventListener("change", agendar);
  inp.addEventListener("focus", () => { grupoAtivo = c.g; desenhar(); });
  const largo = ["txt", "lista"].includes(c.tipo) && String(valor ?? "").length > 18;
  return el("div", { class: "campo" + (largo ? " largo" : ""), "data-k": c.k },
    el("label", { for: "f_" + c.k }, c.rot), inp, el("span", { class: "un" }, c.un || ""),
    c.ajuda ? el("div", { class: "ajuda" }, c.ajuda) : null);
}

function tabelaCamadas(cams) {
  const cols = ESQ.camada_colunas;
  const t = el("table", { class: "tab", id: "tab-camadas" });
  t.append(el("tr", {}, ...cols.map((c) => el("th", {}, c.rot + (c.un ? ` (${c.un})` : ""))), el("th", {}, "Remover")));
  for (const cm of cams) t.append(linhaCamada(cm));
  const add = el("button", { class: "sec peq", onclick: (e) => { e.preventDefault();
    const ult = coletarCamadas().slice(-1)[0] || {};
    t.append(linhaCamada({ ...ult, nome: "Nova camada", espessura: 3 })); agendar(); } }, "+ camada");
  return el("div", { class: "tabela-camadas" }, t, el("p", {}, add,
    " A última camada continua até o fundo do modelo. E em branco: estimado pelo N_SPT conforme o tipo de solo."));
}

function linhaCamada(cm) {
  const tr = el("tr", { class: "camada" });
  for (const c of ESQ.camada_colunas) {
    let inp;
    if (c.k === "tipo") {
      inp = el("select", { "data-k": c.k });
      for (const o of ESQ.tipos_solo) inp.append(el("option", { value: o }, o));
      inp.value = cm.tipo || "silte";
    } else inp = el("input", { "data-k": c.k, value: cm[c.k] ?? "", size: c.k === "nome" ? 18 : 5,
                               title: cm[c.k] ?? "" });
    inp.addEventListener("input", agendar);
    inp.addEventListener("focus", () => { grupoAtivo = "solo"; desenhar(); });
    tr.append(el("td", {}, inp));
  }
  tr.append(el("td", {}, el("button", { class: "sec peq", title: "remover", onclick: (e) => { e.preventDefault();
    if (document.querySelectorAll("tr.camada").length > 1) { tr.remove(); agendar(); } } }, "×")));
  return tr;
}

// planilha .xlsx escolhida pelo usuário, em base64, para o servidor ler
const base64 = (arq) => new Promise((ok, falha) => { const l = new FileReader(); l.onload = () => ok(l.result.split(",")[1] || ""); l.onerror = () => falha(l.error); l.readAsDataURL(arq); });

function tabelaSondagem(son) {
  const t = el("table", { class: "tab", id: "tab-sondagem" });
  t.append(el("tr", {}, el("th", {}, "Profundidade (m)"), el("th", {}, "N_SPT"), el("th", {}, "Remover")));
  const linha = (s) => {
    const tr = el("tr", { class: "spt" }, el("td", {}, el("input", { "data-k": "prof", value: s.prof ?? "" })),
      el("td", {}, el("input", { "data-k": "N", value: s.N ?? "" })));
    tr.append(el("td", {}, el("button", { class: "sec peq", onclick: (e) => { e.preventDefault(); tr.remove(); agendar(); } }, "×")));
    tr.querySelectorAll("input").forEach((i) => i.addEventListener("input", agendar));
    return tr;
  };
  for (const s of son) t.append(linha(s));
  const add = el("button", { class: "sec peq", onclick: (e) => { e.preventDefault(); t.append(linha({})); } }, "+ ensaio");
  const aviso = el("p", { class: "dica", id: "aviso-planilha", role: "status" });
  const usar = (s) => {
    if (t.querySelector("tr.spt") && !confirm("Trocar a sondagem que está na tela pela da planilha?")) return;
    t.querySelectorAll("tr.spt").forEach((tr) => tr.remove());
    s.pontos.forEach((p) => t.append(linha({ prof: String(p.prof).replace(".", ","), N: String(p.N).replace(".", ",") })));
    aviso.className = "ok"; aviso.textContent = `Sondagem ${s.nome} importada: ${s.pontos.length} valores de N_SPT.` +
      ([...document.querySelectorAll("tr.camada [data-k=NSPT]")].some((i) => i.value.trim()) ? " Nas camadas com N_SPT médio preenchido (seção 3), o E é estimado por esse N, não pela sondagem." : ""); agendar();
  };
  const arq = el("input", { type: "file", id: "arq-planilha", accept: ".xlsx", hidden: "", onchange: async () => {
    if (!arq.files[0]) return;
    let r; try { r = await api("/api/ler_spt", { arquivo: await base64(arq.files[0]) }); } catch (e) { r = { erro: "Sem resposta do programa. A janela preta ainda está aberta?" }; }
    arq.value = "";
    if (r.erro) { aviso.className = "nok"; aviso.textContent = r.erro; return; }
    if (r.ensaios.length === 1) return usar(r.ensaios[0]);
    aviso.className = "dica"; aviso.textContent = "A planilha tem mais de uma sondagem. Qual usar? ";
    r.ensaios.forEach((s) => aviso.append(el("button", { class: "sec peq", onclick: (e) => { e.preventDefault(); usar(s); } }, s.nome), " "));
  } });
  const planilha = el("p", {}, el("a", { class: "botao-link", href: "/api/planilha_padrao_SPT.xlsx", download: "" }, "Baixar planilha padrão (.xlsx)"), " ",
    el("button", { class: "sec peq", id: "importar-planilha", onclick: (e) => { e.preventDefault(); arq.click(); } }, "Importar planilha (.xlsx)"), arq);
  return el("div", {}, planilha, aviso, t, el("p", {}, add, " Uma linha por metro de sondagem (N dos 30 cm finais). Deixe vazio para usar o N de cada camada."));
}

function montarFormulario(proj) {
  const f = $("#formulario");
  f.innerHTML = "";
  ESQ.grupos.forEach((g, i) => {
    const corpo = el("div", { class: "corpo" }, el("p", { class: "texto-grupo" }, g.texto));
    if (g.id === "tirante") corpo.append(el("p", {}, el("a", { href: "/static/tirantes.html", target: "_blank", class: "botao-link" },
      "Tabela de tirantes (barras, fios e cordoalhas, provisórios e permanentes)")));
    if (g.id === "solo") corpo.append(tabelaCamadas(proj.camadas || []));
    else if (g.id === "sondagem") corpo.append(tabelaSondagem(proj.sondagem || []));
    for (const c of ESQ.campos.filter((c) => c.g === g.id)) corpo.append(campoHTML(c, proj[c.k] ?? c.padrao));
    if (g.id === "modo") {        // modo de cálculo e memória: na seção Calcular, logo acima dos botões
      const oc = $("#opcoes-calcular"); oc.innerHTML = "";
      for (const c of ESQ.campos.filter((c) => c.g === "modo").sort((a, b) => (a.k === "modo" ? -1 : b.k === "modo" ? 1 : 0))) oc.append(campoHTML(c, proj[c.k] ?? c.padrao));
      $("#f_modo").addEventListener("change", () => mostrarAba("calcular"));
      return;
    }
    const det = el("details", { class: "grupo", "data-g": g.id, "data-aba": ABA_DO_GRUPO[g.id] || "dados" },
      el("summary", {}, g.titulo), corpo);
    if (i < 11) det.open = true;
    det.addEventListener("toggle", () => { if (det.open) { grupoAtivo = g.id; desenhar(); } });
    f.append(det);
  });
  Terrenos.seletor($("#f_terreno_tipo"), agendar);
  condicionais();
  mostrarAba(proj.modo === "solução própria" ? "propria" : abaAtual === "calcular" ? "calcular" : "dados");
}

// ------------------------------------------------------------------ abas
// Dados do projeto | Otimizador | Solução própria | Calcular. A aba Otimizador ou Solução própria escolhe o modo.
const ABA_DO_GRUPO = { variar: "otimizador", otimizador: "otimizador", propria: "propria", modo: "calcular" };
let abaAtual = "dados";

function modoAtual() { const i = $("#f_modo"); return i ? i.value : "otimizador"; }

function mostrarAba(aba) {
  abaAtual = aba;
  if (aba === "otimizador" || aba === "propria") {
    const i = $("#f_modo");
    if (i) i.value = aba === "propria" ? "solução própria" : "otimizador";
  }
  document.querySelectorAll("#abas button").forEach((b) => b.classList.toggle("ativa", b.dataset.aba === aba));
  document.querySelectorAll("#formulario > details.grupo").forEach((d) => {
    d.hidden = d.dataset.aba !== aba;
    if (aba !== "dados" && !d.hidden) d.open = true;
  });
  $("main").hidden = aba === "calcular";
  $("#rodar").hidden = aba !== "calcular";
  $("#exemplos").hidden = aba !== "calcular";
  const propria = modoAtual() === "solução própria";
  document.body.classList.toggle("modo-propria", propria);
  const nome = ({ plaxis: "PLAXIS 2D", slide: "Slide", geo5: "GEO5 2024" })[PROG] || PROG;
  const txt = propria ? "Modo: solução própria (uma cortina montada por você, sem otimizador)"
    : "Modo: otimizador (estuda várias alternativas e escolhe)";
  $("#modo-atual").textContent = txt + ". Troque nas abas 2 ou em Calcular.";
  $("#bt-triagem").textContent = "Só triagem (sem o programa)" + (propria ? ": solução própria" : ": combinações do otimizador");
  $("#bt-rodar").textContent = `Rodar no ${nome}` + (propria ? ": solução própria (sem otimizador)" : ": com otimizador");
  if (aba === "propria") grupoAtivo = "propria";
  if (aba === "otimizador") grupoAtivo = "variar";
  agendar();
}

function coletarCamadas() {
  return [...document.querySelectorAll("tr.camada")].map((tr) => {
    const o = {};
    tr.querySelectorAll("[data-k]").forEach((i) => { o[i.dataset.k] = i.value; });
    return o;
  });
}

function coletar() {
  const p = { programa: PROG };
  for (const c of ESQ.campos) { const i = $("#f_" + c.k); if (i) p[c.k] = i.value; }
  p.camadas = coletarCamadas();
  p.sondagem = [...document.querySelectorAll("tr.spt")].map((tr) => ({
    prof: tr.querySelector("[data-k=prof]").value, N: tr.querySelector("[data-k=N]").value })).filter((s) => s.prof !== "");
  return p;
}

// campos que só valem com certa opção (ex.: cordoalha × barra) somem quando não se aplicam
function condicionais() {
  // em cadeia: um campo some quando o campo de que ele depende tem outro valor OU está escondido
  // (ex.: 'sem viga' esconde 'viga de coroamento como apoio' e, com ele, o vão da mola)
  for (let passo = 0; passo < 4; passo++) {
    for (const c of ESQ.campos) {
      if (!c.se) continue;
      const ok = Object.entries(c.se).every(([k, vs]) => {
        const i = $("#f_" + k); if (!i) return true;
        const dono = document.querySelector(`.campo[data-k="${k}"]`);
        return vs.includes(i.value) && !(dono && dono.hidden);
      });
      const d = document.querySelector(`.campo[data-k="${c.k}"]`);
      if (d) d.hidden = !ok;
    }
  }
}

function agendar() {
  condicionais();
  clearTimeout(timer);
  timer = setTimeout(async () => {
    desenhar();
    const r = await api("/api/derivados", coletar());
    $("#erros").innerHTML = "";
    for (const e of r.erros || []) $("#erros").append(el("div", { class: "e" }, "• " + e));
    const d = $("#derivados");
    d.innerHTML = "";
    for (const a of r.adotados || []) {
      const v = typeof a.valor === "number" ? br(a.valor, Math.abs(a.valor) >= 1000 ? 0 : 3) : a.valor;
      d.append(el("div", { class: "d" }, el("b", {}, a.rot + ": "), `${v} ${a.un || ""}`, el("div", { class: "conta" }, a.conta)));
    }
  }, 350);
}

// ------------------------------------------------------------------ croquis
const CORES = ["#f3e9d2", "#e6d5b8", "#cdbb9a", "#b8a682", "#a3926c", "#8f7f5c"];
const AZUL = "#1566d1", ROSA = "#c2185b", ROSA_CL = "#f8d7e3", LAR = "#e07b00", VERM = "#d62828", REALCE = "#ffb300";

function exemplo(p) {
  const H = num(p.H, 8), ns = listaNum(p.v_n_linhas), n = Math.max(1, Math.round(ns[0] || 2));
  const z1 = listaNum(p.v_z1)[0] || 2, vao = listaNum(p.v_vao)[0] || 2.5, alfa = listaNum(p.v_alfa)[0] || 15;
  const s = listaNum(p.v_s)[0] || 2;
  const cams = coletarCamadas();
  let phi = 0, zz = 0;
  for (let k = 0; k < 100; k++) { const z = (k + 0.5) * H / 100; let acc = 0, ph = 30;
    for (const c of cams) { acc += num(c.espessura, 1); if (z < acc) { ph = num(c.phi, 30); break; } ph = num(c.phi, 30); }
    phi += ph / 100; }
  const th = (45 + phi / 2) * Math.PI / 180, a = alfa * Math.PI / 180;
  const folga = Math.max(num(p.folga_cunha_abs, 1.5), num(p.folga_cunha_H, 0.2) * H);
  const comViga = p.viga_topo === "com viga" || p.viga_topo === "comparar com e sem";
  const tir = [];
  if (p.modo === "solução própria") {
    const zs = listaNum(p.p_zs), ll = listaNum(p.p_L_livre), lb = listaNum(p.p_L_bulbo), ap = num(p.p_alfa, 15) * Math.PI / 180;
    zs.forEach((z, k) => { if (z < H) tir.push({ nome: "T" + (k + 1), z, Lc: Math.max((H - z) / (Math.cos(ap) * Math.tan(th) + Math.sin(ap)), 0),
      Ll: ll[k] || 0, Lb: lb[k] || 0, a: ap }); });
    return { H, D: num(p.p_ficha, 3), tir, alfa: num(p.p_alfa, 15), s: num(p.p_s, 2), phi, comViga, cams };
  }
  for (let k = 0; k < n; k++) {
    // com viga e 1.ª linha na viga: uma linha em z = h/2 e as demais a partir de z1
    const naV = comViga && p.linha1_viga === "na viga";
    const z = naV ? (k === 0 ? num(p.h_viga, 0.8) / 2 : z1 + (k - 1) * vao) : z1 + k * vao;
    if (z >= H) break;
    const Lc = Math.max((H - z) / (Math.cos(a) * Math.tan(th) + Math.sin(a)), 0);
    const Ll = Math.ceil(Math.max(Lc + folga, num(p.livre_min, 5)) * 2) / 2;
    tir.push({ nome: "T" + (k + 1), z, Lc, Ll, Lb: num(p.bulbo_min, 4) + 2, a });
  }
  return { H, D: num(p.ficha_min, 3), tir, alfa, s, phi, comViga, cams };
}

function desenhar() {
  if (!ESQ) return;
  const p = coletar();
  const ex = exemplo(p);
  const cr = corteSVG(p, ex);
  Cotas.desenhar($("#croqui-corte"), cr.svg, cr.cotas);
  $("#croqui-frente").innerHTML = frenteSVG(p, ex);
  desenhar3D(p, ex);
  const txt = {
    geometria: "Em destaque: altura escavada H, o terreno atrás da cortina e a faixa da sobrecarga. As cotas em verde são editáveis.",
    agua: "Em destaque: NA atrás da cortina e rebaixado no fundo da escavação.",
    solo: "Camadas na ordem da tabela; a última vai até o fundo.",
    estaca: "Em destaque: estacas e viga de coroamento.",
    tirante: "Em destaque: tirantes (trecho livre em preto, bulbo em azul).",
    bulbo: "Em destaque: os bulbos (trecho injetado).",
    regras: "Linha tracejada vermelha: cunha ativa (45° + φ/2). O bulbo começa depois dela mais a folga.",
    variar: "Exemplo com o primeiro valor de cada lista. O programa testa todas as combinações.",
    empuxo: "Em destaque: ficha (trecho da estaca abaixo do fundo) e zona passiva.",
  };
  $("#legenda-croqui").textContent = p.modo === "solução própria"
    ? "Sua solução: profundidades, trechos livres, bulbos e ficha da aba Solução própria. Tracejado vermelho: cunha ativa."
    : (txt[grupoAtivo] || "") + " Exemplo de layout: 1.º valor das listas da aba Otimizador (livre pela cunha, bulbo ilustrativo).";
}

function corteSVG(p, ex) {
  const W = 480, H = ex.H, D = ex.D;
  const Lh = Math.max(...ex.tir.map((t) => (t.Ll + t.Lb) * Math.cos(t.a)), H);
  const xmin = -0.45 * H - 1.5, xmax = Lh + 2, ymax = H + D + 1.2, cotas = [];
  // terreno atrás da cortina (terrenos.js, par de cortina/terreno.py): [x, z] com z para baixo
  const ter = [[0, 0], ...Terrenos.perfil(p, 0, xmax).map(([x, y]) => [x, -y])];
  const zTer = (x) => { for (let k = 0; k < ter.length - 1; k++) { const [x0, z0] = ter[k], [x1, z1] = ter[k + 1];
    if (x >= x0 - 1e-9 && x <= x1 + 1e-9 && x1 > x0) return z0 + (z1 - z0) * (x - x0) / (x1 - x0); } return ter[ter.length - 1][1]; };
  const zTopo = Math.min(0, ...ter.map((q) => q[1]));
  const ymin = zTopo - 2.4;
  const sc = W / (xmax - xmin), Hp = (ymax - ymin) * sc;
  const X = (x) => (x - xmin) * sc, Y = (z) => (z - ymin) * sc;
  const r = (cor) => (grupoAtivo && cor) ? REALCE : null;
  let s = `<svg viewBox="0 0 ${W} ${Hp}" width="100%" xmlns="http://www.w3.org/2000/svg">`;
  s += `<defs><marker id="seta" markerWidth="8" markerHeight="8" refX="4" refY="7" orient="auto"><path d="M0,0 L4,7 L8,0" fill="none" stroke="#555"/></marker>`;
  s += `<clipPath id="sob-terreno"><polygon points="${[...ter, [xmax, ymax], [0, ymax]].map(([x, z]) => X(x) + "," + Y(z)).join(" ")}"/></clipPath></defs>`;
  let z = 0;
  ex.cams.forEach((c, i) => {
    const e = num(c.espessura, 1), zb = (i === ex.cams.length - 1) ? ymax : Math.min(z + e, ymax);
    if (z < ymax) {
      const cor = CORES[i % CORES.length], zt = i === 0 ? ymin : z;
      s += `<rect x="${X(0)}" y="${Y(zt)}" width="${X(xmax) - X(0)}" height="${Y(zb) - Y(zt)}" fill="${cor}" clip-path="url(#sob-terreno)"/>`;
      if (zb > H) { const zt = Math.max(z, H); s += `<rect x="${X(xmin)}" y="${Y(zt)}" width="${X(0) - X(xmin)}" height="${Y(zb) - Y(zt)}" fill="${cor}"/>`; }
      s += `<text x="${X(xmax) - 4}" y="${Y(zb) - 4}" font-size="10" text-anchor="end" fill="#5b4a2f">${(c.nome || "").slice(0, 28)} (φ' ${c.phi}°, c' ${c.c})</text>`;
      if (z > 0) s += `<line x1="${X(xmin)}" x2="${X(xmax)}" y1="${Y(z)}" y2="${Y(z)}" stroke="#8a7a5a" stroke-dasharray="4 3" stroke-width=".7"/>`;
    }
    z += e;
  });
  // NA
  const zw = num(p.zw, 99);
  if (zw < ymax) {
    const ze = Math.max(zw, H), cor = grupoAtivo === "agua" ? REALCE : AZUL, lw = grupoAtivo === "agua" ? 2.5 : 1.2;
    s += `<polyline points="${X(xmin)},${Y(ze)} ${X(0)},${Y(ze)} ${X(1)},${Y(zw)} ${X(xmax)},${Y(zw)}" fill="none" stroke="${cor}" stroke-width="${lw}" stroke-dasharray="7 3 2 3"/>`;
    s += `<text x="${X(xmax) - 4}" y="${Y(zw) - 3}" font-size="10" text-anchor="end" fill="${AZUL}">NA −${br(zw, 1)}</text>`;
  }
  // sobrecarga
  const q = num(p.q, 0);
  if (q > 0) {
    const x1 = Math.max(num(p.q_x1, 0), 0), x2 = Math.min(num(p.q_x2, 30), xmax), cor = grupoAtivo === "geometria" ? REALCE : "#555";
    for (let x = x1; x <= x2 + 1e-6; x += Math.max((x2 - x1) / 8, 0.5))
      s += `<line x1="${X(x)}" x2="${X(x)}" y1="${Y(zTer(x) - 1.1)}" y2="${Y(zTer(x) - 0.1)}" stroke="${cor}" stroke-width="1.2" marker-end="url(#seta)"/>`;
    const xm = (x1 + x2) / 2;
    cotas.push({ campo: "q", x: X(xm), y: Y(zTer(xm) - 1.1) - 9, rot: "q =", un: "kPa" });
  }
  // cunhas
  const th = (45 + ex.phi / 2) * Math.PI / 180, tp = (45 - ex.phi / 2) * Math.PI / 180;
  const realceCunha = grupoAtivo === "regras";
  s += `<polygon points="${X(0)},${Y(H)} ${X(H / Math.tan(th))},${Y(0)} ${X(0)},${Y(0)}" fill="${VERM}" opacity=".08"/>`;
  s += `<line x1="${X(0)}" y1="${Y(H)}" x2="${X(H / Math.tan(th))}" y2="${Y(0)}" stroke="${VERM}" stroke-width="${realceCunha ? 2.2 : 1}" stroke-dasharray="5 3"/>`;
  s += `<polygon points="${X(0)},${Y(H + D)} ${X(-D / Math.tan(tp))},${Y(H)} ${X(0)},${Y(H)}" fill="#2e9e5b" opacity="${grupoAtivo === "empuxo" ? .35 : .12}"/>`;
  // terreno e fundo
  s += `<line x1="${X(xmin)}" x2="${X(0)}" y1="${Y(H)}" y2="${Y(H)}" stroke="#333" stroke-width="1.4"/>`;
  s += `<polyline points="${ter.map(([x, z]) => X(x) + "," + Y(z)).join(" ")}" fill="none" stroke="${grupoAtivo === "geometria" ? REALCE : "#333"}" stroke-width="1.4"/>`;
  // estaca e viga
  const De = num(p.D_estaca, 0.6), corE = grupoAtivo === "estaca" || grupoAtivo === "empuxo" ? REALCE : ROSA;
  s += `<rect x="${X(-De / 2)}" y="${Y(0)}" width="${Math.max(De * sc, 3)}" height="${(H + D) * sc}" fill="${ROSA_CL}" stroke="${corE}" stroke-width="${corE === REALCE ? 2.5 : 1.2}"/>`;
  if (ex.comViga) {
    const b = num(p.b_viga, 0.8), h = num(p.h_viga, 0.8);
    s += `<rect x="${X(-b / 2)}" y="${Y(0)}" width="${b * sc}" height="${h * sc}" fill="#d9d9d9" stroke="${corE === REALCE ? REALCE : "#555"}" stroke-width="1.2"/>`;
    const ap = p.viga_apoio || "";
    if (ap.startsWith("apoio fixo") || ap.startsWith("mola")) {
      // símbolo do apoio horizontal no topo, do lado escavado
      const xa = X(-b / 2), ya = Y(h / 2);
      if (ap.startsWith("mola")) {
        s += `<polyline points="${xa},${ya} ${xa - 5},${ya - 4} ${xa - 9},${ya + 4} ${xa - 13},${ya - 4} ${xa - 17},${ya + 4} ${xa - 21},${ya}" fill="none" stroke="${VERM}" stroke-width="1.4"/>`;
      } else {
        s += `<polygon points="${xa},${ya} ${xa - 12},${ya - 7} ${xa - 12},${ya + 7}" fill="none" stroke="${VERM}" stroke-width="1.4"/>`;
      }
      s += `<line x1="${xa - 22}" y1="${ya - 9}" x2="${xa - 22}" y2="${ya + 9}" stroke="${VERM}" stroke-width="2"/>`;
      s += `<text x="${xa - 26}" y="${ya - 12}" font-size="10" fill="${VERM}" text-anchor="end">${ap.startsWith("mola") ? "viga de coroamento = mola" : "viga de coroamento = apoio fixo"}</text>`;
    }
  }
  // tirantes
  const corT = ["tirante", "variar"].includes(grupoAtivo) ? REALCE : "#111", corB = ["bulbo", "variar"].includes(grupoAtivo) ? REALCE : AZUL;
  for (const t of ex.tir) {
    const x1 = t.Ll * Math.cos(t.a), z1 = t.z + t.Ll * Math.sin(t.a), L = t.Ll + t.Lb;
    const x2 = L * Math.cos(t.a), z2 = t.z + L * Math.sin(t.a);
    s += `<line x1="${X(0)}" y1="${Y(t.z)}" x2="${X(x1)}" y2="${Y(z1)}" stroke="${corT}" stroke-width="1.4"/>`;
    s += `<line x1="${X(x1)}" y1="${Y(z1)}" x2="${X(x2)}" y2="${Y(z2)}" stroke="${corB}" stroke-width="6" stroke-linecap="round"/>`;
    s += `<circle cx="${X(0)}" cy="${Y(t.z)}" r="3.5" fill="${AZUL}"/>`;
    s += `<text x="${X(-De / 2) - 4}" y="${Y(t.z) + 3}" font-size="10" text-anchor="end" font-weight="600">${t.nome} −${br(t.z, 1)}</text>`;
    s += `<text x="${X(x2) + 4}" y="${Y(z2) + 3}" font-size="9.5">livre ${br(t.Ll, 1)} + bulbo ${br(t.Lb, 1)} m</text>`;
  }
  // cotas editáveis (cotas.js): caixinhas verdes ligadas aos campos da entrada
  const propria = p.modo === "solução própria";
  const xc = X(xmin) + 14;
  s += Cotas.linha(xc, Y(0), xc, Y(H), [[xc, Y(0), X(0) - 2, Y(0)]]);
  cotas.push({ campo: "H", x: xc + 4, y: Y(H / 2), rot: "H =", un: "m", alinha: "esq" });
  s += Cotas.linha(xc, Y(H), xc, Y(H + D));
  cotas.push({ campo: propria ? "p_ficha" : "ficha_min", x: xc + 4, y: Y(H + D / 2), rot: propria ? "ficha =" : "ficha ≥", un: "m", alinha: "esq" });
  s += `<text x="${X(xmin) + 4}" y="${Y(H) - 4}" font-size="10">fundo da escavação</text>`;
  if (propria && ex.tir.length) {
    const t = ex.tir[ex.tir.length - 1], x1 = t.Ll * Math.cos(t.a), z1 = t.z + t.Ll * Math.sin(t.a);
    cotas.push({ campo: "p_alfa", x: X(x1 / 2), y: Y((t.z + z1) / 2) + 12, rot: "α =", un: "°" });
  }
  // terreno atrás da cortina: as cotas do tipo escolhido (mesmo arranjo do solo grampeado)
  const T = Terrenos.TIPOS, tt = Terrenos.tipoDe(p), t1 = ter[1], t2 = ter[2], t3 = ter[3];
  const rampa = (a, b, campo) => cotas.push({ campo, x: (X(a[0]) + X(b[0])) / 2 - 6, y: (Y(a[1]) + Y(b[1])) / 2 - 10,
    rot: campo === "omega2" ? "ω2 =" : "ω =", un: "°", alinha: "dir" });
  const alt = (x, z0, z1, campo) => { const xx = X(x) + 10; s += Cotas.linha(xx, Y(z0), xx, Y(z1));
    cotas.push({ campo, x: xx + 4, y: (Y(z0) + Y(z1)) / 2, rot: campo === "h_omega2" ? "h2 =" : "h =", un: "m", alinha: "esq" }); };
  const hor = (x0, x1, z, campo, rot) => { const yy = Y(z) - 26; s += Cotas.linha(X(x0), yy, X(x1), yy);
    cotas.push({ campo, x: (X(x0) + X(x1)) / 2, y: yy - 9, rot, un: "m" }); };
  if (tt === T.INCLINADO) rampa(ter[0], [0.25 * H, -0.25 * H * Math.tan(num(p.omega) * Math.PI / 180)], "omega");
  else if ([T.INCL_HORIZ, T.DESCENDO].includes(tt) && t1) { rampa(ter[0], t1, "omega"); alt(t1[0], 0, t1[1], "h_omega"); }
  else if (tt === T.HORIZ_INCL && t2) { hor(0, t1[0], 0, "terreno_a", "a ="); rampa(t1, t2, "omega"); alt(t2[0], 0, t2[1], "h_omega"); }
  else if (tt === T.BERMA && t2) {
    rampa(ter[0], t1, "omega"); alt(t1[0] - 0.01, 0, t1[1], "h_omega"); hor(t1[0], t2[0], t1[1], "berma_b", "b =");
    if (t3 && ter.length > 4) { rampa(t2, t3, "omega2"); alt(t3[0], t2[1], t3[1], "h_omega2"); }
  }
  return { svg: s + "</svg>", cotas };
}

// vista 3D (vista3d.js): trecho com 4 tirantes por linha fora do plano, estacas e viga de coroamento
function desenhar3D(p, ex) {
  const div = $("#croqui-3d");
  if (!div) return;
  const H = ex.H, D = ex.D;
  const xp = Math.max(H, ...ex.tir.map((t) => (t.Ll + t.Lb) * Math.cos(t.a)));
  const xmin = -0.6 * H, xmax = xp + 0.3 * H;
  const terreno = [[xmin, -H], [0, -H], [0, 0], ...Terrenos.perfil(p, 0, xmax)];
  const ytopo = Math.max(...terreno.map((q) => q[1])), fundo = -(H + D) - 1;
  let z = 0;
  const camadas = ex.cams.map((c, k) => {
    const e = num(c.espessura, 1), o = { yTopo: k ? -z : ytopo + 1, yBase: k === ex.cams.length - 1 ? fundo : Math.max(-(z + e), fundo),
      cor: CORES[k % CORES.length] };
    z += e; return o;
  });
  const elementos = [];
  for (const t of ex.tir) {
    const c = Math.cos(t.a), sn = Math.sin(t.a), L = t.Ll + t.Lb;
    elementos.push({ p1: [0, -t.z], p2: [t.Ll * c, -t.z - t.Ll * sn], cor: "#111", lw: 1.3 });
    elementos.push({ p1: [t.Ll * c, -t.z - t.Ll * sn], p2: [L * c, -t.z - L * sn], cor: AZUL, lw: 4, cabeca: false });
  }
  const se = num(p.s_estaca, 1);
  Vista3D.desenhar(div, { terreno, fundo, camadas, paramento: [[0, -H], [0, 0]], elementos, espacamento: ex.s, colunas: 4,
    estacas: { x: 0, topo: 0, ponta: -(H + D), espacamento: se, cor: ROSA },
    viga: ex.comViga ? [num(p.b_viga, 0.8), num(p.h_viga, 0.8)] : null,
    cotas: `${ex.tir.length} linha(s) × 4 tirantes mostrados · s = ${br(ex.s, 2)} m · estacas a cada ${br(se, 2)} m` });
}

function frenteSVG(p, ex) {
  const W = 480, se = num(p.s_estaca, 1), De = num(p.D_estaca, 0.6), H = ex.H, larg = Math.max(8 * se, 4 * ex.s);
  const zmax = H + 1.5, sc = W / (larg + 3), Hp = (zmax + 1.6) * sc;
  const X = (x) => (x + 1.2) * sc, Y = (z) => (z + 1.0) * sc;
  const destE = grupoAtivo === "estaca";
  let s = `<svg viewBox="0 0 ${W} ${Hp}" width="100%" xmlns="http://www.w3.org/2000/svg">`;
  s += `<rect x="${X(-0.1)}" y="${Y(H)}" width="${(larg + 0.2) * sc}" height="${1.5 * sc}" fill="#e9e9e9"/>`;
  const n = Math.round(larg / se);
  for (let i = 0; i < n; i++) {
    const xc = se / 2 + i * se;
    s += `<rect x="${X(xc - De / 2)}" y="${Y(0)}" width="${De * sc}" height="${zmax * sc}" fill="${ROSA_CL}" stroke="${destE ? REALCE : ROSA}" stroke-width="${destE ? 2 : 1}"/>`;
  }
  if (ex.comViga) s += `<rect x="${X(-0.1)}" y="${Y(0)}" width="${(larg + 0.2) * sc}" height="${num(p.h_viga, 0.8) * sc}" fill="#d9d9d9" stroke="#555"/>`;
  const destT = ["tirante", "variar", "bulbo"].includes(grupoAtivo);
  for (const t of ex.tir) {
    const naViga = ex.comViga && t.z <= num(p.h_viga, 0.8);
    if (!naViga) s += `<rect x="${X(0.05)}" y="${Y(t.z - 0.3)}" width="${(larg - 0.1) * sc}" height="${0.6 * sc}" fill="#ffe2bf" stroke="${LAR}"/>`;
    const passo = Math.max(Math.round(ex.s / se), 1);
    for (let i = 0; i < n; i += passo) if ((i + 1) * se < larg + 1e-9)
      s += `<circle cx="${X((i + 1) * se)}" cy="${Y(t.z)}" r="${destT ? 6 : 4.5}" fill="${destT ? REALCE : AZUL}"/>`;
    s += `<text x="${X(-0.15)}" y="${Y(t.z) + 3}" font-size="10" text-anchor="end">${t.nome}</text>`;
  }
  s += `<line x1="${X(0)}" x2="${X(larg)}" y1="${Y(H)}" y2="${Y(H)}" stroke="#333"/>`;
  s += `<text x="${X(larg / 2)}" y="${Y(-0.45)}" font-size="10.5" text-anchor="middle">estacas D ${br(De, 2)} m a cada ${br(se, 2)} m · tirantes a cada ${br(ex.s, 1)} m${ex.comViga ? " · viga de coroamento" : ""}</text>`;
  return s + "</svg>";
}

// ------------------------------------------------------------------ execução
async function rodar(soTriagem, alternativas, separadas) {
  const proj = coletar();
  if (PROG === "plaxis") proj.plaxis_senha = $("#senha-plaxis").value;
  const r = await api("/api/rodar", { projeto: proj, so_triagem: soTriagem, alternativas: alternativas || "", separadas: !!separadas });
  if (!r.ok) { alert("Não foi possível iniciar:\n- " + (r.erros || []).join("\n- ")); return; }
  $("#andamento").hidden = false; $("#resultado").hidden = true; $("#log").textContent = ""; nLog = 0; pidServidor = null;
  $("#p-aviso").className = "dica";
  $("#bt-rodar").disabled = $("#bt-triagem").disabled = $("#bt-memoria-alts").disabled = true;
  clearInterval(poll);
  poll = setInterval(acompanhar, 1000);
}

function hms(s) {
  if (s === null || s === undefined) return "—";
  s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = s % 60;
  return h ? `${h} h ${String(m).padStart(2, "0")} min` : m ? `${m} min ${String(ss).padStart(2, "0")} s` : `${ss} s`;
}

let pidServidor = null, falhas = 0;
function painel(r) {
  const p = r.progresso || {};
  $("#etapa").textContent = r.etapa || p.etapa || "";
  $("#tempo").textContent = hms(r.segundos);
  $("#p-alt").textContent = p.n ? `rodada ${p.rodada} de no máximo ${p.rodadas} · ${p.k} de ${p.n} · ${p.alt}` : "—";
  $("#p-detalhe").textContent = p.detalhe || "—";
  $("#p-media").textContent = p.seg_caso ? hms(p.seg_caso) : "medindo na 1.ª alternativa";
  const tot = (p.casos_feitos || 0) + (p.restantes_max || 0);
  const pct = !r.rodando ? 100 : tot ? Math.min(98, 5 + 90 * (p.casos_feitos || 0) / tot) : 3;
  $("#p-barra").style.width = pct + "%";
  if (p.eta_s && r.rodando) {
    const fim = new Date(Date.now() + p.eta_s * 1000);
    $("#p-eta").textContent = "até " + hms(p.eta_s);
    $("#p-fim").textContent = "até " + fim.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  } else { $("#p-eta").textContent = r.rodando ? "—" : "0 s"; $("#p-fim").textContent = r.rodando ? "—" : "concluído"; }
}

async function acompanhar() {
  let r;
  try { r = await api("/api/status?desde=" + nLog); falhas = 0; }
  catch (e) {
    if (++falhas >= 5) {
      clearInterval(poll);
      $("#p-aviso").className = "erro";
      $("#p-aviso").textContent = "A janela do programa foi fechada (o cálculo parou). Abra o programa de novo e clique em Rodar: " +
        "ele retoma do caso onde parou. O registro completo fica em resultados/<projeto>/execucao.log.";
      $("#bt-rodar").disabled = $("#bt-triagem").disabled = $("#bt-memoria-alts").disabled = false;
    }
    return;
  }
  if (pidServidor === null) pidServidor = r.pid;
  if (r.pid !== pidServidor || (!r.rodando && !r.etapa && nLog > 0)) {
    clearInterval(poll);
    $("#p-aviso").className = "erro";
    $("#p-aviso").textContent = "O programa que estava calculando foi fechado e esta página agora fala com outro. " +
      "Clique em Rodar de novo: os casos já calculados não são refeitos. Registro em resultados/<projeto>/execucao.log.";
    $("#bt-rodar").disabled = $("#bt-triagem").disabled = $("#bt-memoria-alts").disabled = false;
    return;
  }
  nLog = r.n;
  if (r.log.length) { const lg = $("#log"); lg.textContent += r.log.join("\n") + "\n"; lg.scrollTop = lg.scrollHeight; }
  painel(r);
  if (!r.rodando) {
    clearInterval(poll);
    $("#bt-rodar").disabled = $("#bt-triagem").disabled = $("#bt-memoria-alts").disabled = false;
    if (r.resumo) mostrarResultado(r.resumo);
    carregarCalculadas();
  }
}

async function carregarCalculadas() {
  const lista = $("#lista-calculadas"); if (!lista) return;
  let r;
  try { r = await api("/api/calculadas", coletar()); } catch (e) { return; }
  const alts = r.alternativas || [];
  const marcadas = new Set([...lista.querySelectorAll("input:checked")].map((i) => i.value));
  lista.innerHTML = "";
  $("#sum-calculadas").textContent = alts.length
    ? `Alternativas já calculadas no programa (${alts.length}): clique para marcar`
    : "Nenhuma alternativa calculada no programa ainda para este projeto (nome do projeto e programa)";
  const grupos = [["Escolhas do ranking", (a) => a.papel], ["Aprovadas (da mais barata para a mais cara)", (a) => !a.papel && a.aprovada],
                  ["Reprovadas (da maior margem para a menor)", (a) => !a.papel && !a.aprovada]];
  for (const [tit, f] of grupos) {
    const gs = alts.filter(f); if (!gs.length) continue;
    lista.append(el("div", { class: "grupo-tit" }, tit));
    for (const a of gs) {
      const cb = el("input", { type: "checkbox", value: a.id }); cb.checked = marcadas.has(a.id);
      const info = [a.papel ? a.papel.toUpperCase() : "", a.custo ? `R$ ${br(a.custo, 0)}/m` : "", a.FS ? `FS ${br(a.FS, 3)}` : "",
        a.aprovada ? "aprovada" : "reprovada: " + a.motivos.join(", ")].filter(Boolean).join(" · ");
      lista.append(el("label", { class: "item-calc" }, cb, el("span", {}, el("b", {}, a.id), " ", el("span", { class: "dica" }, info)),
        a.descricao ? el("div", { class: "dica desc" }, a.descricao) : ""));
    }
  }
}

function mostrarResultado(rs) {
  const d = $("#resultado"); d.hidden = false; d.innerHTML = "";
  d.append(el("h2", {}, "Resultado"));
  d.append(el("p", {}, `${rs.combinacoes} combinações; ${rs.fecham} fecham no cálculo manual; ` +
    `${rs.analisadas.length} caso(s) na tabela abaixo. Tempo: ${rs.segundos} s.`));
  const links = el("p", { class: "links" });
  const nomes = { html: "Memória (HTML)", pdf: "Memória (PDF)", docx: "Memória (Word)", triagem: "Triagem (CSV)",
    html_simplificada: "Simplificada (HTML)", pdf_simplificada: "Simplificada (PDF)", docx_simplificada: "Simplificada (Word)" };
  for (const [k, v] of Object.entries(rs.arquivos || {})) links.append(el("a", { href: "/" + v, target: "_blank" },
    (nomes[k.split(" ")[0]] || k.split(" ")[0]) + (k.includes(" (memoria_") ? " " + k.split(" (memoria_")[1].replace(")", "") : "")));
  links.append(el("button", { class: "sec peq", onclick: () => api("/api/abrir_pasta", { pasta: rs.pasta }) }, "Abrir a pasta"));
  d.append(links);
  const esc = el("div", { class: "escolhas" });
  const tit = rs.escolhas && rs.escolhas.solucao ? { solucao: "Solução própria" }
    : { mais_economica: "Mais econômica", equilibrada: "Equilibrada", mais_conservadora: "Mais conservadora" };
  for (const k of Object.keys(tit)) {
    const e = rs.escolhas[k];
    esc.append(el("div", { class: "cartao" }, el("h3", {}, tit[k]), e ? el("div", {}, el("b", {}, e.id), el("div", {}, e.descricao),
      (e.alertas || []).length ? el("div", { class: "nok" }, "Atenção: " + e.alertas.join("; ")) : null)
      : el("div", { class: "nok" }, "nenhuma aprovada")));
  }
  d.append(esc);
  const t = el("table", { class: "tab" });
  t.append(el("tr", {}, ...["Caso", "Variante", "Custo (R$/m)", "FS", "δ máx (mm)", "δ/H (%)", "δ calculado por", "M (kN·m/estaca)", "Situação", "Descrição"].map((x) => el("th", {}, x))));
  for (const a of rs.analisadas) {
    const sit = a.aprovado === null ? "triagem" : a.aprovado ? "aprovada" : "reprovada: " + a.motivos.join(", ");
    const al = (a.alertas || []).length ? ` (${a.alertas.length} alerta${a.alertas.length > 1 ? "s" : ""})` : "";
    const cod = el("a", { href: "#", title: "acrescentar à memória de alternativas específicas", onclick: (e) => {
      e.preventDefault(); const inp = $("#alts-memoria");
      const atual = inp.value.split(/[,;\s]+/).filter(Boolean);
      const cb = document.querySelector(`#lista-calculadas input[value="${a.id_alt}"]`);
      if (cb) { cb.checked = true; $("#drop-calculadas").open = true; }
      else if (!atual.includes(a.id_alt)) inp.value = [...atual, a.id_alt].join(", ");
      inp.scrollIntoView({ block: "center" }); } }, a.id);
    t.append(el("tr", {}, el("td", {}, cod), el("td", {}, a.variante || ""), el("td", {}, br(a.custo, 0)), el("td", {}, br(a.FS, 3)),
      el("td", {}, br(a.u_max_mm, 1)), el("td", {}, br(a.delta_H_pct, 3)), el("td", {}, a.delta_fonte),
      el("td", {}, br(a.M_max, 0)), el("td", { class: a.aprovado ? "ok" : a.aprovado === false ? "nok" : "", title: (a.alertas || []).join("; ") }, sit + al),
      el("td", {}, a.descricao)));
  }
  d.append(t);
  mostrarGraficos(d, rs.graficos || []);
}

// gráficos de esforços, empuxos, tirantes, deslocamento e FS × parâmetro (os mesmos da memória)
function mostrarGraficos(d, graficos) {
  if (!graficos.length) return;
  d.append(el("h2", {}, "Gráficos"));
  const grupos = {};
  for (const g of graficos) (grupos[g.grupo] = grupos[g.grupo] || []).push(g);
  for (const [grupo, lst] of Object.entries(grupos)) {
    const det = el("details", { class: "graficos" }, el("summary", {}, `${grupo} (${lst.length})`));
    for (const g of lst) {
      const url = "/" + g.arquivo + "?t=" + Date.now();
      det.append(el("figure", {}, el("a", { href: url, target: "_blank" }, el("img", { src: url, alt: g.legenda, loading: "lazy" })),
        el("figcaption", {}, g.legenda)));
    }
    d.append(det);
  }
  d.querySelector("details.graficos").open = true;
}

// ------------------------------------------------------------------ início
async function iniciar() {
  ESQ = await api("/api/esquema");
  PROG = ESQ.programa;
  document.body.classList.add(PROG);
  const nome = ({ plaxis: "PLAXIS 2D", slide: "Slide", geo5: "GEO5 2024" })[PROG] || PROG;
  $("#titulo").textContent = `Cortina atirantada · ${nome}`;
  document.title = `Cortina atirantada · ${nome}`;
  $("#rodape-prog").textContent = `programa do ${nome}`;
  montarFormulario(ESQ.padrao);
  const sel = $("#lista-projetos");
  for (const n of await api("/api/projetos")) sel.append(el("option", { value: n }, n));
  sel.addEventListener("change", async () => {
    if (!sel.value) return;
    const p = await api("/api/carregar?nome=" + encodeURIComponent(sel.value));
    if (p.erro) { alert(p.erro); return; }
    montarFormulario({ ...ESQ.padrao, ...p }); agendar(); carregarCalculadas();
  });
  $("#bt-arquivo").addEventListener("click", () => $("#arq-projeto").click());
  $("#arq-projeto").addEventListener("change", async (ev) => {
    const f = ev.target.files[0];
    if (!f) return;
    try {
      const p = JSON.parse(await f.text());
      if (!p || typeof p !== "object" || Array.isArray(p)) throw new Error("o arquivo não é um projeto");
      delete p.plaxis_senha;
      montarFormulario({ ...ESQ.padrao, ...p }); agendar(); carregarCalculadas();
      sel.value = "";
      alert(`Projeto "${p.nome || f.name}" carregado de ${f.name}. Para ele aparecer na lista, clique em Salvar projeto.`);
    } catch (e) { alert("Não consegui ler " + f.name + ": " + e.message); }
    ev.target.value = "";
  });
  $("#bt-salvar").addEventListener("click", async () => {
    const r = await api("/api/salvar", coletar());
    alert(r.ok ? `Projeto salvo em ${r.arquivo}` : "Não foi possível salvar.");
  });
  document.querySelectorAll("#abas button").forEach((b) => b.addEventListener("click", () => {
    mostrarAba(b.dataset.aba); window.scrollTo(0, 0); }));
  $("#bt-triagem").addEventListener("click", () => rodar(true));
  $("#bt-rodar").addEventListener("click", () => rodar(false));
  $("#bt-memoria-alts").addEventListener("click", () => {
    const marc = [...document.querySelectorAll("#lista-calculadas input:checked")].map((i) => i.value);
    const dig = $("#alts-memoria").value.split(/[,;\s]+/).filter(Boolean);
    const todas = [...new Set([...marc, ...dig])];
    if (!todas.length) { alert("Marque na lista ou digite o código de pelo menos uma alternativa (ex.: alt_3L_4b8a14)."); return; }
    let separadas = false;
    if (todas.length > 1) {
      const r = prompt(`Você escolheu ${todas.length} alternativas:\n${todas.join(", ")}\n\n` +
        "Digite 1 para TODAS JUNTAS numa memória só, ou 2 para UMA MEMÓRIA (arquivo) PARA CADA alternativa.", "1");
      if (r === null) return;
      separadas = r.trim() === "2";
    }
    rodar(false, todas.join(", "), separadas);
  });
  $("#bt-atualizar-calc").addEventListener("click", (e) => { e.preventDefault(); carregarCalculadas(); });
  carregarCalculadas();
  $("#bt-abrir-plaxis").addEventListener("click", async () => {
    const r = await api("/api/abrir_plaxis", { exe: $("#f_plaxis_exe").value, porta: $("#f_plaxis_porta").value,
      senha: $("#senha-plaxis").value });
    alert(r.ok ? "PLAXIS aberto. Clique em Continue no aviso de licença e depois em Rodar no PLAXIS 2D." : r.erro);
  });
  agendar();
  const st = await api("/api/status");
  if (st.rodando) { $("#andamento").hidden = false; poll = setInterval(acompanhar, 1000); }
  else if (st.resumo) mostrarResultado(st.resumo);
}
iniciar();
