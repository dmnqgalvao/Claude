/* seu editor · interface
   Lê e grava o projeto pelo servidor local. O Claude mexe no mesmo arquivo
   pela linha de comando, e a interface recarrega sozinha quando percebe a
   mudança. O que aparece por cima do vídeo é desenhado por motion.js, o
   mesmo arquivo que a exportação usa. */

const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];

const RITMOS = {
  domi: { pausa_max: 0.40, folga: 0.14 },
  seco: { pausa_max: 0.14, folga: 0.05 },
  calmo: { pausa_max: 0.70, folga: 0.16 },
  natural: { pausa_max: 0.40, folga: 0.10 },
  acelerado: { pausa_max: 0.18, folga: 0.06 },
  selfie: { pausa_max: 0.40, folga: 0.14 },
};
const NOMES_TIPO = { cascata: "cascata", impacto: "palavra de impacto", imagem: "foto", video: "vídeo", desenho: "desenho", texto: "texto", efeito: "efeito", som: "efeito sonoro" };
const NOMES_EFEITO = { zoom: "zoom rápido", escada: "escada de zoom", tremida: "tremida", flash: "flash", pb: "preto e branco" };

const S = {
  proj: null, mtime: null, plano: null, estilos: null,
  modo: "ouvir", aba: "cortes", sujo: false, salvando: false,
  selIni: null, selFim: null, arrastando: false,
  sel: null, insertos: [], ultimoExport: null, estadoMsg: "",
};

const video = $("#video");
const fundo = $("#fundo");

/* ============================================================ oncinha do site */
function oncinha({ base, centro, mancha, tam = 360, n = 58, semente = 7 }) {
  const c = document.createElement("canvas"); c.width = c.height = tam; const g = c.getContext("2d");
  let s = semente; const r = () => (s = (s * 16807) % 2147483647) / 2147483647;
  g.fillStyle = base; g.fillRect(0, 0, tam, tam);
  const emenda = fn => { for (const dx of [-tam, 0, tam]) for (const dy of [-tam, 0, tam]) { g.save(); g.translate(dx, dy); fn(); g.restore(); } };
  for (let i = 0; i < n; i++) {
    const x = r() * tam, y = r() * tam, raio = 6 + r() * 10, rot = r() * Math.PI;
    emenda(() => {
      g.save(); g.translate(x, y); g.rotate(rot); g.fillStyle = centro; g.beginPath(); g.ellipse(0, 0, raio * .85, raio * .65, 0, 0, 7); g.fill();
      g.strokeStyle = mancha; g.lineCap = "round"; let a = r() * 6; const k = 3 + Math.floor(r() * 3);
      for (let j = 0; j < k; j++) { const len = .7 + r() * .9; g.lineWidth = raio * (.32 + r() * .2); g.beginPath(); g.ellipse(0, 0, raio * 1.05, raio * .82, 0, a, a + len); g.stroke(); a += len + .35 + r() * .4; }
      g.restore();
    });
  }
  for (let i = 0; i < n * 1.4; i++) { const x = r() * tam, y = r() * tam, rr = 2 + r() * 4; emenda(() => { g.fillStyle = mancha; g.beginPath(); g.ellipse(x, y, rr, rr * .8, r() * 3, 0, 7); g.fill(); }); }
  g.globalAlpha = .07;
  for (let i = 0; i < 2600; i++) { const x = r() * tam, y = r() * tam; g.strokeStyle = r() > .5 ? "#fff" : "#000"; g.lineWidth = .8; g.beginPath(); g.moveTo(x, y); g.lineTo(x + 2 + r() * 3, y + 3 + r() * 3); g.stroke(); }
  return `url(${c.toDataURL("image/png")})`;
}
document.documentElement.style.setProperty("--leo", oncinha({ base: "#c98a4b", centro: "#a9662f", mancha: "#2a1c12", semente: 11 }));

/* ============================================================ utilidades */
const fmt = t => { t = Math.max(0, t || 0); const m = Math.floor(t / 60); const s = t - m * 60; return `${m}:${s.toFixed(1).padStart(4, "0")}`; };
const fmtCurto = t => { t = Math.max(0, t || 0); const m = Math.floor(t / 60); const s = Math.floor(t - m * 60); return `${m}:${String(s).padStart(2, "0")}`; };
const seg = n => `${(+n).toFixed(1).replace(".", ",")}s`;
const esc = t => String(t ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const limpa = t => String(t || "").replace(/^[\s"'“”(]+|[\s"'“”).,;:!?…]+$/g, "");
const novoId = p => p + Math.random().toString(36).slice(2, 7);

let tAviso;
function aviso(txt) {
  const el = $("#aviso"); el.textContent = txt; el.classList.add("mostra");
  clearTimeout(tAviso); tAviso = setTimeout(() => el.classList.remove("mostra"), 3200);
}

async function api(metodo, rota, corpo, bruto) {
  const r = await fetch(rota, {
    method: metodo,
    headers: corpo && !bruto ? { "Content-Type": "application/json" } : {},
    body: bruto ? corpo : (corpo ? JSON.stringify(corpo) : undefined),
  });
  const dados = await r.json().catch(() => ({}));
  return { ok: r.ok, status: r.status, dados };
}

/* ============================================================ salvar e plano */
let tSalvar, tPlano;
function mudou({ transcricao = false, controles = true } = {}) {
  S.sujo = true;
  registrar();
  clearTimeout(tSalvar); tSalvar = setTimeout(salvar, 450);
  clearTimeout(tPlano); tPlano = setTimeout(atualizarPlano, 50);
  if (transcricao) desenharTranscricao();
  if (controles) desenharControles();
}

async function salvar() {
  if (S.salvando) { clearTimeout(tSalvar); tSalvar = setTimeout(salvar, 300); return; }
  S.salvando = true;
  const r = await api("PUT", "/api/projeto", { projeto: S.proj, mtime: S.mtime });
  S.salvando = false;
  if (r.status === 409) {
    S.proj = r.dados.projeto; S.mtime = r.dados.mtime; S.sujo = false;
    aviso("o claude mexeu no projeto agora, carreguei a versão dele");
    tudo();
    return;
  }
  if (r.ok) { S.mtime = r.dados.mtime; S.sujo = false; }
}

async function atualizarPlano() {
  const r = await api("POST", "/api/plano", S.proj);
  if (!r.ok) return;
  S.plano = r.dados;
  desenharResumo();
  desenharTrilhas();
  desenharOnda();
  desenharTomadas();
  if (S.sel) desenharEditorCamada(false);
}

/* ============================================================ tomadas: versões da mesma frase */
function desenharTomadas() {
  const el = $("#tomadas"), gs = S.plano?.tomadas || [];
  el.hidden = !gs.length;
  if (!gs.length) { el.innerHTML = ""; return; }
  el.innerHTML = `<div class="cabeca-cartao"><p class="rotulo">tomadas</p><span class="mini">frases que você gravou mais de uma vez. a rosa é a que está no vídeo. ouça as outras e clique em usar esta pra trocar.</span></div>` +
    gs.map(g => `<div class="grupo">` + g.tomadas.map((t, k) => [t, k]).sort((a, b) => a[0].ini - b[0].ini).map(([t, k]) =>
      `<div class="tomada${t.no_video ? " no-video" : ""}">
        <button class="btn borda ouvir" data-ouvir="${g.id}:${k}" title="ouvir">▶</button>
        <span class="texto">${esc(t.texto)}</span><span class="quando">${fmtCurto(t.ini)}</span>
        ${t.no_video ? `<span class="selo">no vídeo</span>` : `<button class="btn borda pequeno" data-usar="${g.id}:${k}">usar esta</button>`}
      </div>`).join("") + `</div>`).join("");
}
function tomadaDe(chave) {
  const [id, k] = chave.split(":");
  const g = (S.plano?.tomadas || []).find(g => g.id === id);
  return g ? { g, t: g.tomadas[+k] } : null;
}
function ouvirTomada({ t }) {
  S.trecho = { fim: t.fim + 0.15, volta: video.currentTime };
  video.currentTime = Math.max(0, t.ini - 0.1);
  video.play();
}
function usarTomada({ g, t: alvo }) {
  const atual = g.tomadas.find(t => t.no_video);
  if (!atual || atual === alvo) return;
  const porI = new Map(S.proj.palavras.map(p => [p.i, p]));
  for (let i = atual.i_ini; i <= atual.i_fim; i++) {
    const p = porI.get(i);
    if (p && !p.cortada) Object.assign(p, { cortada: true, motivo: "tomada", origem: "voce" });
  }
  for (let i = alvo.i_ini; i <= alvo.i_fim; i++) {
    const p = porI.get(i);
    if (p && p.cortada && ["regravação", "tomada"].includes(p.motivo)) { p.cortada = false; p.origem = "voce"; delete p.motivo; delete p.regra; }
  }
  aviso("troquei a tomada. dá play pra ouvir como ficou");
  mudou({ transcricao: true });
}
$("#tomadas").onclick = e => {
  const b = e.target.closest("[data-ouvir], [data-usar]"); if (!b) return;
  const tm = tomadaDe(b.dataset.ouvir || b.dataset.usar); if (!tm) return;
  b.dataset.ouvir ? ouvirTomada(tm) : usarTomada(tm);
};

async function recarregar() {
  const r = await api("GET", "/api/projeto");
  S.proj = r.dados.projeto; S.mtime = r.dados.mtime;
  tudo();
  registrar();
}

function tudo() {
  desenharTipos();
  desenharControles();
  desenharTranscricao();
  desenharKits();
  desenharPaleta();
  desenharVisuais();
  desenharExtras();
  desenharCor();
  desenharTrilhaFundo();
  atualizarPlano();
  if (S.sel && !camada(S.sel)) { S.sel = null; $("#editor-camada").hidden = true; }
  else if (S.sel) desenharEditorCamada(true);
}

/* ============================================================ tempo: original <-> editado */
function segDe(t) {
  for (const s of S.plano?.segmentos || []) if (t >= s.ini - 0.0005 && t < s.fim) return s;
  return null;
}
function paraSaida(t) {
  const segs = S.plano?.segmentos || [];
  const s = segDe(t);
  if (s) return s.out + (t - s.ini) / (s.vel || 1);
  const prox = segs.find(s => s.ini > t);
  return prox ? prox.out : (S.plano?.duracao_saida || 0);
}
function paraOriginal(out) {
  const segs = S.plano?.segmentos || [];
  for (const s of segs) { const v = s.vel || 1, d = (s.fim - s.ini) / v; if (out >= s.out && out < s.out + d) return s.ini + (out - s.out) * v; }
  return segs.length ? segs[segs.length - 1].fim - 0.01 : 0;
}
function palavraAtual() {
  const t = video.currentTime;
  const pal = S.proj.palavras.filter(p => !p.cortada);
  return pal.find(p => p.fim > t) || pal[pal.length - 1] || null;
}
function palavraMaisPerto(out) {
  let melhor = null, dist = 1e9;
  for (const p of S.proj.palavras) {
    if (p.cortada) continue;
    const d = Math.abs(paraSaida(p.ini) - out);
    if (d < dist) { dist = d; melhor = p; }
  }
  return melhor;
}

/* ============================================================ reprodução */
function tocar() {
  const segs = S.plano?.segmentos || [];
  if (!segs.length) return;
  if (!segDe(video.currentTime)) {
    const prox = segs.find(s => s.ini > video.currentTime);
    video.currentTime = prox ? prox.ini : segs[0].ini;
  }
  video.play();
}
function alternar() { video.paused ? tocar() : video.pause(); }
function irParaSaida(out) { video.currentTime = paraOriginal(out); }

function laco() {
  const segs = S.plano?.segmentos || [];
  const t = video.currentTime;
  if (S.trecho) {
    if (t >= S.trecho.fim) { video.pause(); video.currentTime = S.trecho.volta; S.trecho = null; }
  } else if (!video.paused && segs.length && !segDe(t)) {
    const prox = segs.find(s => s.ini > t - 0.001);
    if (prox) video.currentTime = prox.ini; else { video.pause(); video.currentTime = segs[0].ini; }
  }
  if (S.proj?.formato?.enquadramento === "ajustar") {
    if (Math.abs(fundo.currentTime - video.currentTime) > 0.2) fundo.currentTime = video.currentTime;
    if (video.paused !== fundo.paused) video.paused ? fundo.pause() : fundo.play().catch(() => {});
  }
  aplicarEnquadramento();
  if (S.aba === "cortes") moverAgulha();
  if (S.enquadrando) { const a = arquivoNoTempo(video.currentTime); if (a && a.id !== S.quadroArq) { S.quadroArq = a.id; desenharEnquadramento(); } }
  desenharQuadro();
  efeitosPrevia();
  requestAnimationFrame(laco);
}

video.addEventListener("play", () => { $("#celular").classList.add("tocando"); $("#btn-play").textContent = "❚❚"; });
video.addEventListener("pause", () => { S.trecho = null; $("#celular").classList.remove("tocando"); $("#btn-play").textContent = "▶"; });
$("#btn-play").onclick = alternar;
$("#play-grande").onclick = tocar;
$("#celular").addEventListener("click", e => { if (e.target.id !== "play-grande" && !e.target.closest("[data-id]")) alternar(); });
$("#linha-tempo").addEventListener("click", e => {
  const r = e.currentTarget.getBoundingClientRect();
  irParaSaida((e.clientX - r.left) / r.width * (S.plano?.duracao_saida || 0));
});
document.addEventListener("keydown", e => {
  if (e.target.matches("input, textarea, select")) return;
  if (e.code === "Space") { e.preventDefault(); alternar(); }
  if ((e.key === "Delete" || e.key === "Backspace") && S.sel && S.aba === "camadas") { apagarCamada(S.sel); }
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? refazer() : desfazer(); }
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "y") { e.preventDefault(); refazer(); }
});

/* ============================================================ quadro (motion.js) */
let escalaAtual = 1;
function desenharQuadro() {
  if (!S.plano || !S.estilos) return;
  const tela = $("#tela");
  const w = $("#sobreposicao").clientWidth;
  escalaAtual = w / 1080;
  tela.style.transform = `scale(${escalaAtual})`;
  const out = paraSaida(video.currentTime);
  const total = S.plano.duracao_saida || 0;
  $("#tempo").textContent = `${fmtCurto(out)} / ${fmtCurto(total)}`;
  $("#preenchido").style.width = total ? `${Math.min(100, out / total * 100)}%` : "0";
  const temAtras = (S.plano.camadas || []).some(c => c.atras);
  const ctx = { proj: S.proj, plano: S.plano, base: "", videos: true, tocando: !video.paused,
                selecionada: S.aba === "camadas" ? S.sel : null };
  const telaAtras = $("#tela-atras");
  telaAtras.style.transform = `scale(${escalaAtual})`;
  Motion.cena(telaAtras, { ...ctx, camada: temAtras ? "atras" : "atras-nada" }, out);
  Motion.cena(tela, { ...ctx, camada: temAtras ? "frente" : null }, out);
  sincronizarRecortes(temAtras);
  const ag = $("#trilhas .agulha");
  if (ag && total) ag.style.left = (out / total * 100) + "%";
  marcarPalavraAtual();
}

let palavraAgora = null;
(function vigiarCaixaTexto() {
  const caixa = $("#transcricao"); if (!caixa) return;
  for (const ev of ["wheel", "touchstart", "pointerdown", "keydown"]) caixa.addEventListener(ev, () => { caixa._mexeu = Date.now(); }, { passive: true });
  try { S.seguirTexto = localStorage.getItem("seu-editor-seguir-texto") !== "nao"; } catch {}
})();
function marcarPalavraAtual() {
  const t = video.currentTime;
  let achada = null;
  for (const p of S.proj?.palavras || []) { if (t >= p.ini && t < p.fim + 0.05) { achada = p.i; break; } if (p.ini > t) break; }
  if (achada === palavraAgora) return;
  if (palavraAgora !== null) document.querySelector(`.w[data-i="${palavraAgora}"]`)?.classList.remove("agora");
  palavraAgora = achada;
  const el = achada !== null ? document.querySelector(`.w[data-i="${achada}"]`) : null;
  if (el) {
    el.classList.add("agora");
    // acompanha a fala só dentro da caixa da transcrição, nunca rola a página; para de
    // acompanhar por 5 s quando a pessoa mexe na caixa
    const caixa = $("#transcricao");
    if (!video.paused && S.aba === "cortes" && S.seguirTexto !== false && Date.now() - (caixa._mexeu || 0) > 5000) {
      const rc = caixa.getBoundingClientRect(), r = el.getBoundingClientRect();
      if (r.top < rc.top + 30 || r.bottom > rc.bottom - 30)
        caixa.scrollTo({ top: caixa.scrollTop + (r.top - rc.top) - caixa.clientHeight / 2, behavior: "smooth" });
    }
  }
}

/* arrastar camadas direto na prévia */
let arrasteTela = null;
for (const sel of ["#tela", "#tela-atras"]) $(sel).addEventListener("pointerdown", e => {
  const el = e.target.closest("[data-id]"); if (!el || S.aba !== "camadas") return;
  e.preventDefault(); e.stopPropagation();
  const c = camada(el.dataset.id); if (!c) return;
  video.pause();
  selecionar(c.id);
  arrasteTela = { c, x0: e.clientX, y0: e.clientY, cx: c.x ?? .5, cy: c.y ?? .5 };
});
document.addEventListener("pointermove", e => {
  if (!arrasteTela) return;
  const { c, x0, y0, cx, cy } = arrasteTela;
  c.x = Math.round(Math.min(1, Math.max(0, cx + (e.clientX - x0) / escalaAtual / 1080)) * 1000) / 1000;
  c.y = Math.round(Math.min(1, Math.max(0, cy + (e.clientY - y0) / escalaAtual / 1920)) * 1000) / 1000;
  mudou({ controles: false });
});
document.addEventListener("pointerup", () => { if (arrasteTela) { arrasteTela = null; desenharEditorCamada(true); } });

/* ============================================================ resumo */
function desenharResumo() {
  const p = S.plano; if (!p) return;
  const economia = Math.max(0, p.duracao_original - p.duracao_saida);
  $("#economia-txt").textContent = "−" + seg(economia);
  $("#resumo-corte").textContent = `${seg(p.duracao_original)} viraram ${seg(p.duracao_saida)} · ${p.cortes} ${p.cortes === 1 ? "corte" : "cortes"}`;
}

/* ============================================================ componentes de controle */
function controleCor(valor, aoMudar) {
  const caixa = document.createElement("div");
  caixa.className = "cor-ctrl";
  const desenhar = v => {
    caixa.innerHTML = (S.proj.marca.cores || []).map(c =>
      `<button type="button" class="amostra${c.toUpperCase() === (v || "").toUpperCase() ? " ativa" : ""}" style="background:${c}" data-cor="${c}" title="${c}"></button>`).join("")
      + `<label class="espectro" title="qualquer cor"><input type="color" value="${/^#[0-9a-f]{6}$/i.test(v) ? v : "#ffffff"}"></label>`;
  };
  desenhar(valor);
  caixa.addEventListener("click", e => { const c = e.target.dataset.cor; if (c) { desenhar(c); aoMudar(c); } });
  caixa.addEventListener("input", e => { if (e.target.type === "color") { aoMudar(e.target.value.toUpperCase()); } });
  caixa.addEventListener("change", e => { if (e.target.type === "color") desenhar(e.target.value.toUpperCase()); });
  return caixa;
}

function campoFaixa(rotulo, min, max, passo, valor, formato, aoMudar, largo) {
  const l = document.createElement("label");
  l.className = "campo" + (largo ? " largo" : "");
  l.innerHTML = `<span>${rotulo} <output>${formato(valor)}</output></span><input type="range" min="${min}" max="${max}" step="${passo}" value="${valor}">`;
  l.querySelector("input").addEventListener("input", e => { l.querySelector("output").textContent = formato(+e.target.value); aoMudar(+e.target.value); });
  return l;
}
function campoChave(rotulo, valor, aoMudar) {
  const l = document.createElement("label");
  l.className = "interruptor";
  l.innerHTML = `<input type="checkbox" ${valor ? "checked" : ""}><span></span> ${rotulo}`;
  l.querySelector("input").addEventListener("change", e => aoMudar(e.target.checked));
  return l;
}
function campoPilulas(opcoes, valor, aoMudar) {
  const d = document.createElement("div");
  d.className = "pilulas";
  d.innerHTML = opcoes.map(([v, nome]) => `<button type="button" class="pilula${v === valor ? " ativa" : ""}" data-v="${v}">${esc(nome)}</button>`).join("");
  d.addEventListener("click", e => {
    const b = e.target.closest(".pilula"); if (!b) return;
    d.querySelectorAll(".pilula").forEach(x => x.classList.toggle("ativa", x === b));
    aoMudar(b.dataset.v);
  });
  return d;
}
function linha(rotulo, conteudo) {
  const d = document.createElement("div"); d.className = "linha-opcoes largo";
  d.innerHTML = `<span class="mini-rotulo">${rotulo}</span>`; d.appendChild(conteudo); return d;
}

/* "+ enviar uma fonte" aparece no fim de toda lista de fontes e abre o envio */
document.addEventListener("change", e => {
  const sel = e.target;
  if (sel.tagName !== "SELECT" || sel.value !== "__enviar") return;
  e.stopImmediatePropagation();
  sel.value = sel.dataset.anterior || sel.options[0].value;
  $("#enviar-fonte").click();
}, true);
document.addEventListener("focusin", e => { if (e.target.tagName === "SELECT") e.target.dataset.anterior = e.target.value; });
function opcoesFonte(valor, comPapeis = true) {
  const F = S.estilos.fontes, f = S.proj.fontes;
  let html = "";
  if (comPapeis) {
    html += `<optgroup label="do estilo">
      <option value="@destaque" ${valor === "@destaque" ? "selected" : ""}>fonte de destaque (${esc(F[f.destaque]?.nome || f.destaque)})</option>
      <option value="@texto" ${valor === "@texto" ? "selected" : ""}>fonte de texto (${esc(F[f.texto]?.nome || f.texto)})</option></optgroup>`;
  }
  const da = Object.entries(F).filter(([, x]) => x.da_pessoa), nossas = Object.entries(F).filter(([, x]) => !x.da_pessoa);
  const opt = ([id, x]) => `<option value="${id}" ${valor === id ? "selected" : ""} style="font-family:${esc(x.familia)};font-weight:${x.peso}">${esc(x.nome)}</option>`;
  if (da.length) html += `<optgroup label="suas fontes">${da.map(opt).join("")}</optgroup>`;
  html += `<optgroup label="fontes">${nossas.map(opt).join("")}</optgroup>`;
  html += `<optgroup label="sua fonte"><option value="__enviar">+ enviar uma fonte do computador…</option></optgroup>`;
  return html;
}

/* editor completo de visual de texto: fonte, tamanho, cor, contorno, sombra,
   brilho, fundo, entrelinhas e espaçamento */
function editorVisual(alvo, visual, aoMudar, { tamanho = [20, 220], fonteComPapeis = true } = {}) {
  alvo.innerHTML = "";
  const v = visual;
  const grade = document.createElement("div"); grade.className = "vis";
  const set = (k, val, redesenhar) => { aoMudar(k, val); if (redesenhar) editorVisual(alvo, { ...v, [k]: val }, aoMudar, { tamanho, fonteComPapeis }); };

  const lf = document.createElement("label"); lf.className = "campo";
  lf.innerHTML = `fonte <select>${opcoesFonte(v.fonte, fonteComPapeis)}</select>`;
  lf.querySelector("select").onchange = e => set("fonte", e.target.value);
  grade.appendChild(lf);
  grade.appendChild(campoFaixa("tamanho", tamanho[0], tamanho[1], 1, v.tamanho, x => x + "px", x => set("tamanho", x)));
  grade.appendChild(linha("cor do texto", controleCor(v.cor, c => set("cor", c))));

  const estilos = document.createElement("div"); estilos.className = "largo linha-opcoes";
  estilos.appendChild(campoChave("caixa alta", v.caixa_alta, x => set("caixa_alta", x)));
  estilos.appendChild(campoChave("itálico", v.italico, x => set("italico", x)));
  estilos.appendChild(campoChave("sombra", v.sombra, x => set("sombra", x)));
  estilos.appendChild(campoChave("brilho", v.brilho, x => set("brilho", x, true)));
  grade.appendChild(estilos);
  if (v.brilho) grade.appendChild(linha("cor do brilho", controleCor(v.cor_brilho || v.cor, c => set("cor_brilho", c))));

  const cont = document.createElement("div"); cont.className = "largo linha-opcoes";
  cont.appendChild(campoChave("contorno", v.contorno, x => set("contorno", x, true)));
  if (v.contorno) {
    cont.appendChild(campoFaixa("espessura", 1, 18, 1, v.espessura || 6, x => x + "px", x => set("espessura", x)));
    cont.appendChild(controleCor(v.cor_contorno || "#000000", c => set("cor_contorno", c)));
  }
  grade.appendChild(cont);

  grade.appendChild(linha("fundo", campoPilulas([["nenhum", "sem fundo"], ["caixa", "caixa por linha"], ["pilula", "pílula"]], v.fundo || "nenhum", x => set("fundo", x, true))));
  if (v.fundo && v.fundo !== "nenhum") grade.appendChild(linha("cor do fundo", controleCor(v.cor_fundo || "#FFFFFF", c => set("cor_fundo", c))));

  grade.appendChild(campoFaixa("espaço entre linhas", 0.7, 2.2, 0.02, v.entrelinhas ?? 1.14, x => x.toFixed(2).replace(".", ","), x => set("entrelinhas", x)));
  grade.appendChild(campoFaixa("espaço entre letras", -10, 40, 1, v.espacamento || 0, x => (x > 0 ? "+" : "") + x, x => set("espacamento", x)));
  alvo.appendChild(grade);
}

function desenharExtras() {
  const aj = S.proj.ajustes, zc = aj.zoom_cortes ||= { ativo: false, intensidade: 1.3, frequencia: .35 };
  const r = $("#ritmo-extra"); r.innerHTML = "";
  const g = document.createElement("div"); g.className = "vis";
  g.appendChild(linha("velocidade", campoPilulas([["1", "normal"], ["1.1", "1,1×"], ["1.2", "1,2×"], ["1.3", "1,3×"]], String(aj.velocidade || 1),
    v => { aj.velocidade = +v; mudou({ controles: false }); setTimeout(desenharExtras, 50); })));
  g.appendChild(campoFaixa("velocidade exata", .8, 1.6, .01, aj.velocidade || 1, x => Math.abs(x - 1) < .005 ? "normal" : x.toFixed(2).replace(".", ",") + "×", v => { aj.velocidade = v; mudou({ controles: false }); }));
  const ch = campoChave("zoom nos cortes (alterna plano normal e fechado)", zc.ativo, v => { zc.ativo = v; mudou({ controles: false }); setTimeout(desenharExtras, 50); });
  g.appendChild(ch);
  if (zc.ativo) {
    g.appendChild(campoFaixa("quanto fecha", 1.05, 1.7, .01, zc.intensidade, x => "+" + Math.round((x - 1) * 100) + "%", v => { zc.intensidade = v; mudou({ controles: false }); }));
    g.appendChild(campoFaixa("em quantos cortes", .1, .5, .01, zc.frequencia, x => Math.round(x * 100) + "%", v => { zc.frequencia = v; mudou({ controles: false }); }));
  }
  r.appendChild(g);

  const lv = S.proj.legenda.visual, d = $("#legenda-destaque"); d.innerHTML = "";
  const gd = document.createElement("div"); gd.className = "vis";
  gd.appendChild(linha("palavra destacada", campoPilulas([["substitui", "aparece sozinha, maior"], ["cor", "muda de cor no meio da frase"]], lv.modo_destaque || "substitui", v => { lv.modo_destaque = v; mudou({ controles: false }); setTimeout(desenharExtras, 50); })));
  if ((lv.modo_destaque || "substitui") === "substitui") {
    const f1 = document.createElement("label"); f1.className = "campo"; f1.innerHTML = `fonte do destaque <select>${opcoesFonte(lv.fonte_destaque || "@destaque")}</select>`;
    f1.querySelector("select").onchange = e => { lv.fonte_destaque = e.target.value; mudou({ controles: false }); };
    const f2 = document.createElement("label"); f2.className = "campo"; f2.innerHTML = `segunda fonte (alterna) <select><option value="">nenhuma</option>${opcoesFonte(lv.fonte_destaque2 || "")}</select>`;
    f2.querySelector("select").onchange = e => { lv.fonte_destaque2 = e.target.value || null; mudou({ controles: false }); };
    gd.appendChild(f1); gd.appendChild(f2);
    gd.appendChild(linha("cor do destaque", controleCor(lv.cor_destaque || "#FFFFFF", c => { lv.cor_destaque = c; mudou({ controles: false }); })));
    gd.appendChild(linha("segunda cor", controleCor(lv.cor_destaque2 || lv.cor_destaque || "#FFFFFF", c => { lv.cor_destaque2 = c; mudou({ controles: false }); })));
    gd.appendChild(campoFaixa("tamanho do destaque", 1.2, 3, .05, lv.escala_destaque || 1.8, x => x.toFixed(1).replace(".", ",") + "×", v => { lv.escala_destaque = v; mudou({ controles: false }); }));
  }
  gd.appendChild(campoFaixa("máximo de letras por bloco", 10, 40, 1, lv.max_caracteres || 22, x => x, v => { lv.max_caracteres = v; mudou({ controles: false }); }));
  d.appendChild(gd);

  desenharSons();
}

function desenharSons() {
  const sa = $("#sons-auto"); if (!sa || !S.proj) return;
  const aj = S.proj.ajustes;
  sa.innerHTML = "";
  sa.appendChild(campoChave("sons automáticos nos destaques, palavras-chave e fotos que entram", aj.sons_auto, v => { aj.sons_auto = v; desenharSons(); mudou({ controles: false }); }));
  if (!aj.sons_auto) return;
  const padrao = S.estilos.sons_mapa || {};
  const mapa = aj.sons_mapa = { ...padrao, ...(aj.sons_mapa || {}) };
  const nomes = Object.keys(S.estilos.sons);
  const opcoes = v => `<option value="nenhum" ${v === "nenhum" ? "selected" : ""}>sem som</option>` +
    nomes.map(n => `<option ${n === v ? "selected" : ""}>${esc(n)}</option>`).join("");
  const grade = document.createElement("div"); grade.className = "vis"; grade.style.marginTop = "10px";
  for (const [momento, rotulo] of S.estilos.sons_momentos || []) {
    const valor = mapa[momento];
    const lista = Array.isArray(valor) ? valor : [valor];
    const l = document.createElement("div"); l.className = "campo largo";
    l.innerHTML = `<span>${esc(rotulo)}${Array.isArray(valor) ? " <small class=\"mini\">(alterna entre os dois)</small>" : ""}</span>`;
    const fila = document.createElement("div"); fila.style.cssText = "display:flex;gap:6px;align-items:center";
    lista.forEach((v, i) => {
      const sel = document.createElement("select"); sel.innerHTML = opcoes(v || "nenhum");
      sel.onchange = e => {
        const novo = e.target.value;
        if (Array.isArray(mapa[momento])) { mapa[momento] = [...mapa[momento]]; mapa[momento][i] = novo; } else mapa[momento] = novo;
        tocarSom(novo, .6); mudou({ controles: false });
      };
      const ouvir = document.createElement("button"); ouvir.type = "button"; ouvir.className = "btn borda pequeno"; ouvir.textContent = "ouvir";
      ouvir.onclick = () => tocarSom(sel.value, .6);
      fila.appendChild(sel); fila.appendChild(ouvir);
    });
    l.appendChild(fila); grade.appendChild(l);
  }
  grade.appendChild(campoFaixa("volume dos sons", .2, 2, .05, mapa.volume ?? 1, x => Math.round(x * 100) + "%", v => { mapa.volume = v; mudou({ controles: false }); }, true));
  const envio = document.createElement("label"); envio.className = "btn borda pequeno"; envio.style.marginTop = "6px";
  envio.innerHTML = `+ enviar meu som <input type="file" accept=".wav,.mp3,.m4a,.aac,.ogg,audio/*" hidden>`;
  envio.querySelector("input").onchange = async e => {
    const arq = e.target.files[0]; if (!arq) return;
    const r = await api("POST", `/api/sons?nome=${encodeURIComponent(arq.name)}`, arq, true);
    e.target.value = "";
    if (!r.ok) { aviso(r.dados.erro || "não consegui guardar o som"); return; }
    S.estilos = (await api("GET", "/api/estilos")).dados;
    desenharSons(); tocarSom(r.dados.id, .7);
    aviso(`som "${r.dados.id}" guardado. ele aparece nas opções de todos os vídeos`);
  };
  grade.appendChild(envio);
  sa.appendChild(grade);
}

function desenharVisuais() {
  const leg = S.proj.legenda.visual;
  editorVisual($("#visual-legenda"), leg, (k, val) => { leg[k] = val; mudou({ controles: false }); }, { tamanho: [24, 160] });
  const g = S.proj.gancho.visual;
  editorVisual($("#visual-gancho"), g, (k, val) => { g[k] = val; mudou({ controles: false }); }, { tamanho: [24, 160] });
  const cd = $("#l-cor-destaque"); cd.innerHTML = "";
  cd.appendChild(controleCor(leg.cor_destaque, c => { leg.cor_destaque = c; mudou({ controles: false }); }));
}

/* ============================================================ controles gerais */
function desenharControles() {
  const pj = S.proj; if (!pj) return;
  const aj = pj.ajustes;
  $$("#ritmos .pilula").forEach(b => b.classList.toggle("ativa", b.dataset.ritmo === aj.ritmo));
  $("#r-pausa").value = aj.pausa_max; $("#o-pausa").textContent = seg(aj.pausa_max);
  $("#r-folga").value = aj.folga; $("#o-folga").textContent = seg(aj.folga);
  $("#c-pausas").checked = !!aj.cortar_pausas;
  $$("#modos .pilula").forEach(b => b.classList.toggle("ativa", b.dataset.modo === S.modo));
  $("#dica-modo").textContent = {
    ouvir: "clique numa palavra pra ouvir a partir dali.",
    cortar: "clique ou arraste por cima das palavras pra cortar. clique de novo pra trazer de volta.",
    destacar: "clique ou arraste pra deixar as palavras em destaque na legenda.",
  }[S.modo];

  const g = pj.gancho;
  $("#g-ativo").checked = !!g.ativo;
  if (document.activeElement !== $("#g-texto")) $("#g-texto").value = g.texto || "";
  $("#g-dur").value = g.duracao; $("#o-gdur").textContent = seg(g.duracao);
  $("#g-pos").value = g.posicao ?? 0.2; $("#o-gpos").textContent = Math.round((g.posicao ?? 0.2) * 100) + "%";
  desenharModelosGancho();
  const sug = pj.sugestoes?.ganchos || [];
  $("#sugestoes").innerHTML = sug.length ? `<p>sugestões do claude, clique pra usar</p>` + sug.map((t, k) => `<button class="sugestao" data-k="${k}">${esc(t)}</button>`).join("") : "";

  const l = pj.legenda, lv = l.visual;
  $("#l-ativa").checked = l.ativa !== false;
  $("#l-pal").value = lv.palavras || 3; $("#o-lpal").textContent = lv.palavras || 3;
  $("#l-pos").value = l.posicao; $("#o-lpos").textContent = Math.round(l.posicao * 100) + "%";
  $$("#l-ativa-modo .pilula").forEach(b => b.classList.toggle("ativa", b.dataset.v === (lv.modo_ativa || "cor")));
  $$("#l-anim .pilula").forEach(b => b.classList.toggle("ativa", b.dataset.v === (lv.animacao || "pop")));
  $$("#l-formato .pilula").forEach(b => b.classList.toggle("ativa", b.dataset.v === (lv.formato || "corrida")));
  const letras = lv.caixa_alta ? "maiusculas" : lv.minusculas ? "minusculas" : "normal";
  $$("#l-letras .pilula").forEach(b => b.classList.toggle("ativa", b.dataset.v === letras));
  $("#l-pont").checked = l.sem_pontuacao !== false;

  $$("#enquadramento .pilula").forEach(b => b.classList.toggle("ativa", b.dataset.enq === pj.formato.enquadramento));
  desenharEnquadramento();
  $("#celular").classList.toggle("ajustar", pj.formato.enquadramento === "ajustar");
  $("#f-volume").checked = pj.formato.volume !== false;

  const grupos = {};
  for (const p of pj.palavras) if (p.cortada && p.origem !== "voce") (grupos[p.motivo || "claude"] ||= []).push(p.i);
  const chaves = Object.keys(grupos);
  $("#cortes-claude").hidden = !chaves.length;
  $("#cortes-claude").innerHTML = chaves.length ? `<p class="rotulo">o que já saiu</p>` + chaves.map(m =>
    `<div class="linha"><span><span class="motivo">${esc(m)}</span> ${grupos[m].length} ${grupos[m].length === 1 ? "palavra" : "palavras"}</span>
     <button class="btn borda pequeno" data-desfazer="${esc(m)}">trazer de volta</button></div>`).join("") : "";
}

/* ============================================================ transcrição */
function desenharTranscricao() {
  const el = $("#transcricao");
  const pj = S.proj;
  el.classList.toggle("modo-cortar", S.modo === "cortar");
  el.classList.toggle("modo-destacar", S.modo === "destacar");
  if (!pj.palavras.length) {
    el.innerHTML = `<div class="carregando" id="carregando">${esc(S.estadoMsg || "esperando a transcrição")}</div>`;
    return;
  }
  const aj = pj.ajustes;
  const partes = ['<p class="paragrafo">'];
  let motivoAnterior = null;
  pj.palavras.forEach((p, k) => {
    if (k) {
      const gap = p.ini - pj.palavras[k - 1].fim;
      if (gap > 1.4) partes.push('</p><p class="paragrafo">');
      if (gap > 0.25) partes.push(`<span class="pausa${aj.cortar_pausas && gap > aj.pausa_max ? " cortada" : ""}">${seg(gap)}</span>`);
    }
    const m = p.cortada ? (p.motivo || "") : null;
    if (m && m !== motivoAnterior && m !== "você") partes.push(`<span class="motivo${p.origem === "auto" ? " auto" : ""}">${esc(m)}</span>`);
    motivoAnterior = m;
    const cls = ["w"];
    if (p.cortada) cls.push("cortada");
    if (p.destaque) cls.push("destaque");
    partes.push(`<span class="${cls.join(" ")}" data-i="${p.i}" title="${fmt(p.ini)}">${esc(p.t)}</span> `);
  });
  partes.push("</p>");
  el.innerHTML = partes.join("");
  palavraAgora = null;
}

$("#transcricao").addEventListener("pointerdown", e => {
  const w = e.target.closest(".w"); if (!w) return;
  const i = +w.dataset.i;
  if (S.modo === "ouvir") { video.currentTime = S.proj.palavras[i].ini; tocar(); return; }
  S.arrastando = true; S.selIni = S.selFim = i; marcarSelecao();
});
$("#transcricao").addEventListener("pointerover", e => {
  if (!S.arrastando) return;
  const w = e.target.closest(".w"); if (!w) return;
  S.selFim = +w.dataset.i; marcarSelecao();
});
document.addEventListener("pointerup", () => {
  if (!S.arrastando) return;
  S.arrastando = false;
  const a = Math.min(S.selIni, S.selFim), b = Math.max(S.selIni, S.selFim);
  const faixa = S.proj.palavras.slice(a, b + 1);
  if (S.modo === "cortar") {
    const todas = faixa.every(p => p.cortada);
    for (const p of faixa) {
      if (todas) { p.cortada = false; delete p.motivo; p.origem = "voce"; }
      else { p.cortada = true; p.motivo = "você"; p.origem = "voce"; }
    }
  } else if (S.modo === "destacar") {
    const todas = faixa.every(p => p.destaque);
    for (const p of faixa) p.destaque = !todas;
  }
  S.selIni = S.selFim = null;
  mudou({ transcricao: true });
});
function marcarSelecao() {
  $$(".w.sel").forEach(el => el.classList.remove("sel"));
  const a = Math.min(S.selIni, S.selFim), b = Math.max(S.selIni, S.selFim);
  for (let i = a; i <= b; i++) document.querySelector(`.w[data-i="${i}"]`)?.classList.add("sel");
}

/* ============================================================ estilo: duplas de fontes */
function desenharKits() {
  const F = S.estilos.fontes, f = S.proj.fontes;
  $("#kits").innerHTML = S.estilos.kits.map(k => {
    const d = F[k.destaque], t = F[k.texto];
    return `<button class="kit${f.kit === k.id ? " ativa" : ""}" data-kit="${k.id}">
      <span class="kit-nome">${esc(k.nome)}</span>
      <span class="kit-destaque" style="font-family:${esc(d.familia)};font-weight:${d.peso}">seu gancho aqui</span>
      <span class="kit-texto" style="font-family:${esc(t.familia)};font-weight:${t.peso}">e a legenda acompanha a fala assim</span>
      <span class="kit-fontes">${esc(d.nome)} + ${esc(t.nome)}</span></button>`;
  }).join("");
  $("#f-destaque").innerHTML = opcoesFonte(f.destaque, false);
  $("#f-texto").innerHTML = opcoesFonte(f.texto, false);
}
$("#kits").onclick = e => {
  const b = e.target.closest(".kit"); if (!b) return;
  const k = S.estilos.kits.find(x => x.id === b.dataset.kit);
  Object.assign(S.proj.fontes, { kit: k.id, destaque: k.destaque, texto: k.texto });
  desenharKits(); desenharVisuais(); mudou();
};
$("#f-destaque").onchange = e => { Object.assign(S.proj.fontes, { destaque: e.target.value, kit: "personalizado" }); desenharKits(); desenharVisuais(); mudou(); };
$("#f-texto").onchange = e => { Object.assign(S.proj.fontes, { texto: e.target.value, kit: "personalizado" }); desenharKits(); desenharVisuais(); mudou(); };
$("#enviar-fonte").onchange = async e => {
  const arq = e.target.files[0]; if (!arq) return;
  const nome = (prompt("nome dessa fonte:", arq.name.replace(/\.[^.]+$/, "").replace(/[-_]/g, " ")) || "").trim();
  if (!nome) return;
  const r = await api("POST", `/api/fontes?arquivo=${encodeURIComponent(arq.name)}&nome=${encodeURIComponent(nome)}`, arq, true);
  e.target.value = "";
  if (!r.ok) { aviso(r.dados.erro || "não consegui instalar a fonte"); return; }
  S.estilos = (await api("GET", "/api/estilos")).dados;
  Motion.configurar(S.estilos);
  desenharKits(); desenharVisuais();
  aviso(`fonte ${nome} instalada, ela já aparece nas listas`);
};

function desenharPaleta() {
  const cores = S.proj.marca.cores;
  $("#paleta-marca").innerHTML = cores.map((c, k) =>
    `<span class="cor-marca" style="background:${c}" title="${c}"><input type="color" value="${c}" data-k="${k}"><button data-tirar="${k}" title="tirar">×</button></span>`).join("")
    + `<button class="mais" id="mais-cor" title="acrescentar cor">+</button>`;
}
$("#paleta-marca").addEventListener("input", e => {
  const k = e.target.dataset.k; if (k === undefined) return;
  S.proj.marca.cores[+k] = e.target.value.toUpperCase();
  e.target.parentElement.style.background = e.target.value;
  mudou({ controles: false });
});
$("#paleta-marca").addEventListener("change", () => { desenharVisuais(); if (S.sel) desenharEditorCamada(true); });
$("#paleta-marca").addEventListener("click", e => {
  if (e.target.id === "mais-cor") { S.proj.marca.cores.push("#FB76B2"); desenharPaleta(); desenharVisuais(); mudou({ controles: false }); }
  const k = e.target.dataset.tirar;
  if (k !== undefined) { e.preventDefault(); S.proj.marca.cores.splice(+k, 1); desenharPaleta(); desenharVisuais(); mudou({ controles: false }); }
});

/* ============================================================ camadas */
const camada = id => (S.proj.camadas || []).find(c => c.id === id);
const camadaNoPlano = id => (S.plano?.camadas || []).find(c => c.id === id);

async function listarInsertos() {
  const r = await api("GET", "/api/insertos");
  S.insertos = r.dados.itens || [];
  $("#insertos").innerHTML = S.insertos.map(it => {
    const src = "/insertos/" + encodeURIComponent(it.nome);
    const midia = it.tipo === "video" ? `<video src="${src}#t=0.5" muted preload="metadata"></video>`
      : it.tipo === "audio" ? `<span class="icone-audio">♫</span>` : `<img src="${src}" alt="" loading="lazy">`;
    return `<button class="inserto" data-nome="${esc(it.nome)}" data-tipo="${it.tipo}" title="${esc(it.nome)}">${midia}<span class="selo-tipo">${{ video: "vídeo", audio: "música", imagem: "foto" }[it.tipo]}</span></button>`;
  }).join("");
}

async function enviarInsertos(arquivos) {
  let n = 0;
  for (const f of arquivos) {
    aviso(`enviando ${f.name}`);
    const r = await api("POST", `/api/insertos?nome=${encodeURIComponent(f.name)}`, f, true);
    if (r.ok) n++; else aviso(r.dados.erro || `não deu pra enviar ${f.name}`);
  }
  await listarInsertos();
  desenharTrilhaFundo();
  if (n) aviso(`${n} ${n === 1 ? "arquivo enviado" : "arquivos enviados"}. clique pra colocar no vídeo`);
}
$("#enviar-insertos").onchange = e => { enviarInsertos([...e.target.files]); e.target.value = ""; };
const cartaoInsertos = $("#insertos").closest(".cartao");
cartaoInsertos.addEventListener("dragover", e => { e.preventDefault(); cartaoInsertos.classList.add("solta-aqui"); });
cartaoInsertos.addEventListener("dragleave", () => cartaoInsertos.classList.remove("solta-aqui"));
cartaoInsertos.addEventListener("drop", e => { e.preventDefault(); cartaoInsertos.classList.remove("solta-aqui"); enviarInsertos([...e.dataTransfer.files]); });

$("#buscar-link").onclick = async () => {
  const link = $("#link-insertos").value.trim(); if (!link) { aviso("cole o link primeiro"); return; }
  const r = await api("POST", "/api/insertos-link", { link });
  if (!r.ok) { aviso(r.dados.erro || "não deu"); return; }
  $("#link-insertos").value = "";
  aviso("trazendo os insertos, eles aparecem aqui quando chegarem");
};

let ladoCartao = 1;
$("#insertos").onclick = e => {
  const b = e.target.closest(".inserto"); if (!b) return;
  if (b.dataset.tipo === "audio") {
    Object.assign(S.proj.trilha, { arquivo: b.dataset.nome });
    desenharTrilhaFundo(); mudou(); aviso("música colocada como trilha de fundo");
    return;
  }
  const p = palavraAtual(); if (!p) return;
  ladoCartao *= -1;
  const c = b.dataset.tipo === "video"
    ? { id: novoId("vid"), tipo: "video", arquivo: b.dataset.nome, modo: "tela", palavra: p.i, duracao: 3, inicio_clip: 0, x: .5, y: .4, tamanho: .5, rot: 0 }
    : { id: novoId("img"), tipo: "imagem", arquivo: b.dataset.nome, modo: "cartao", palavra: p.i, duracao: 2.5, x: ladoCartao > 0 ? .7 : .3, y: .3, tamanho: .36, rot: ladoCartao * 6, entrada: "pop" };
  adicionarCamada(c);
};

$$(".adicionar [data-novo]").forEach(b => b.onclick = () => {
  const p = palavraAtual(); if (!p) { aviso("espere a transcrição terminar"); return; }
  const tipo = b.dataset.novo;
  let c;
  if (tipo === "impacto") c = { id: novoId("imp"), tipo: "impacto", estilo: "pincel", texto: limpa(p.t) || "uau", palavra: p.i, duracao: 1.6, x: .5, y: .42, tamanho: 1 };
  if (tipo === "desenho") c = { id: novoId("des"), tipo: "desenho", forma: "circulo", cor: "#E8352E", palavra: p.i, duracao: 2, x: .5, y: .45, tamanho: .7, espessura: 12, rot: 0 };
  if (tipo === "texto") c = { id: novoId("txt"), tipo: "texto", estilo: "frase", texto: "seu texto aqui", palavra: p.i, duracao: 3, x: .5, y: .3, tamanho: 1 };
  if (tipo === "cta") c = { id: novoId("txt"), tipo: "texto", estilo: "cta", texto: "comenta EU QUERO", ini: 0, ate_o_fim: true, x: .5, y: .8, tamanho: 1 };
  if (tipo === "efeito") c = { id: novoId("efe"), tipo: "efeito", efeito: "zoom", palavra: p.i, duracao: 1.2, intensidade: 1.18, x: .5, y: .42 };
  if (tipo === "som") c = { id: novoId("som"), tipo: "som", som: "whoosh", palavra: p.i, volume: .8 };
  if (tipo === "cascata") {
    const prox = S.proj.palavras.filter(w => !w.cortada && w.i >= p.i).slice(0, 3);
    c = { id: novoId("cas"), tipo: "cascata", y: .3, espaco: 1, tamanho: 1, variar: true,
          linhas: prox.map(w => ({ texto: limpa(w.t), palavra: w.i })) };
  }
  adicionarCamada(c);
});

function adicionarCamada(c) {
  (S.proj.camadas ||= []).push(c);
  video.pause();
  selecionar(c.id);
  mudou();
}
function apagarCamada(id) {
  S.proj.camadas = S.proj.camadas.filter(c => c.id !== id);
  S.sel = null; $("#editor-camada").hidden = true;
  mudou();
}
function selecionar(id) {
  S.sel = id;
  desenharEditorCamada(true);
  desenharTrilhas();
}

/* linha do tempo */
function desenharTrilhas() {
  const alvo = $("#trilhas"); if (!alvo || !S.plano) return;
  const total = S.plano.duracao_saida || 1;
  const lista = [...(S.plano.camadas || [])].sort((a, b) => a.ini_out - b.ini_out);
  const faixas = [];
  for (const c of lista) {
    let f = faixas.findIndex(fim => fim <= c.ini_out + 0.01);
    if (f < 0) { faixas.push(0); f = faixas.length - 1; }
    faixas[f] = c.fim_out; c._faixa = f;
  }
  const passo = total > 60 ? 10 : total > 20 ? 5 : 2;
  let regua = "";
  for (let t = 0; t <= total; t += passo) regua += `<span style="left:${t / total * 100}%">${fmtCurto(t)}</span>`;
  let html = `<div class="regua" id="regua">${regua}</div><div class="agulha"></div>`;
  for (let f = 0; f < Math.max(1, faixas.length); f++) {
    html += `<div class="faixa">` + lista.filter(c => c._faixa === f).map(c => {
      const nome = c.texto || (c.linhas || []).map(l => l.texto).join(" / ") || c.arquivo || (S.estilos.desenhos[c.forma]?.nome) || NOMES_EFEITO[c.efeito] || (c.tipo === "som" ? "♪ " + c.som : NOMES_TIPO[c.tipo]);
      return `<div class="barra-camada ${c.tipo}${c.id === S.sel ? " sel" : ""}" data-id="${c.id}"
        style="left:${c.ini_out / total * 100}%;width:${(c.fim_out - c.ini_out) / total * 100}%" title="${esc(nome)}">${esc(String(nome).replace(/\|/g, " "))}<span class="ponta"></span></div>`;
    }).join("") + `</div>`;
  }
  alvo.innerHTML = html;
}

let arrasteBarra = null;
$("#trilhas").addEventListener("pointerdown", e => {
  const alvo = $("#trilhas");
  const total = S.plano?.duracao_saida || 1;
  const r = alvo.getBoundingClientRect();
  if (e.target.closest("#regua")) { irParaSaida((e.clientX - r.left) / r.width * total); return; }
  const barra = e.target.closest(".barra-camada"); if (!barra) return;
  const c = camada(barra.dataset.id), cp = camadaNoPlano(barra.dataset.id); if (!c || !cp) return;
  e.preventDefault();
  selecionar(c.id);
  video.pause();
  irParaSaida(cp.ini_out + 0.05);
  arrasteBarra = { c, cp, ponta: !!e.target.closest(".ponta"), x0: e.clientX, largura: r.width, total };
});
document.addEventListener("pointermove", e => {
  if (!arrasteBarra) return;
  const { c, cp, ponta, x0, largura, total } = arrasteBarra;
  const dt = (e.clientX - x0) / largura * total;
  if (ponta) {
    c.duracao = Math.max(0.3, Math.round((cp.fim_out - cp.ini_out + dt) * 10) / 10);
    delete c.ate_o_fim;
  } else {
    const novo = Math.max(0, cp.ini_out + dt);
    if (c.palavra !== undefined && c.palavra !== null) {
      const p = palavraMaisPerto(novo); if (p) { c.palavra = p.i; delete c.atraso; }
    } else c.ini = Math.round(novo * 10) / 10;
  }
  mudou({ controles: false });
});
document.addEventListener("pointerup", () => { if (arrasteBarra) { arrasteBarra = null; desenharEditorCamada(true); } });

/* editor da camada selecionada */
function desenharEditorCamada(forcar) {
  const ed = $("#editor-camada");
  const c = S.sel && camada(S.sel);
  if (!c) { ed.hidden = true; return; }
  if (!forcar && ed.dataset.id === c.id) return;
  ed.hidden = false; ed.dataset.id = c.id;
  const cp = camadaNoPlano(c.id);
  const mexe = (k, v) => { if (v === null) delete c[k]; else c[k] = v; mudou({ controles: false }); };
  ed.innerHTML = `<div class="topo-editor">
      <p class="rotulo" style="margin:0">${NOMES_TIPO[c.tipo]}${cp ? ` · entra em ${fmtCurto(cp.ini_out)}` : ""}</p>
      <div class="acoes"><button class="btn borda pequeno" data-acao="ir">ver na prévia</button>
      <button class="btn borda pequeno" data-acao="duplicar">duplicar</button>
      <button class="btn escuro pequeno" data-acao="apagar">apagar</button></div></div>`;
  const corpo = document.createElement("div"); corpo.className = "vis";

  if (c.tipo === "impacto" || c.tipo === "texto") {
    const ta = document.createElement("textarea"); ta.rows = 2; ta.value = c.texto || ""; ta.className = "largo";
    ta.placeholder = "texto ( | quebra a linha)";
    ta.oninput = () => mexe("texto", ta.value);
    corpo.appendChild(ta);
    const tabela = c.tipo === "impacto" ? S.estilos.impacto : S.estilos.textos;
    corpo.appendChild(linha(c.tipo === "impacto" ? "jeito" : "tipo", campoPilulas(Object.entries(tabela).map(([k, d]) => [k, d.nome]), c.estilo,
      v => { c.estilo = v; delete c.visual; delete c.entrada; delete c.rot; mudou({ controles: false }); setTimeout(() => desenharEditorCamada(true), 80); })));
  }
  if (c.tipo === "imagem" || c.tipo === "video") {
    const sel = document.createElement("label"); sel.className = "campo largo";
    sel.innerHTML = `arquivo <select>${S.insertos.filter(i => i.tipo === c.tipo).map(i => `<option ${i.nome === c.arquivo ? "selected" : ""}>${esc(i.nome)}</option>`).join("")}</select>`;
    sel.querySelector("select").onchange = e => mexe("arquivo", e.target.value);
    corpo.appendChild(sel);
    corpo.appendChild(linha("jeito", campoPilulas([["cartao", "cartão flutuando"], ["metade", "meia tela"], ["tela", "tela inteira"]], c.modo || "cartao", v => { mexe("modo", v); setTimeout(() => desenharEditorCamada(true), 80); })));
    if (c.modo === "metade") corpo.appendChild(linha("lado", campoPilulas([["cima", "metade de cima"], ["baixo", "metade de baixo"]], c.lado || "cima", v => mexe("lado", v))));
    if (c.tipo === "imagem" && c.modo !== "tela") {
      corpo.appendChild(linha("moldura", campoPilulas([["polaroid", "borda polaroid"], ["fita", "polaroid com fita"], ["arredondada", "cantos arredondados"], ["celular", "tela de celular"], ["sombra", "só a foto com sombra"], ["nenhuma", "só a foto"], ["sem", "png recortado"]], c.moldura || "polaroid", v => mexe("moldura", v))));
      corpo.appendChild(linha("movimento", campoPilulas([["", "parado"], ["flutua", "flutuando"], ["aproxima", "aproximando devagar"], ["gira", "girando devagar"]], c.movimento || "", v => mexe("movimento", v || null))));
    }
    if (c.tipo === "imagem" && c.modo !== "tela") corpo.appendChild(linha("formato", campoPilulas([["", "original"], ["4/5", "4:5"], ["1/1", "quadrado"], ["9/16", "9:16"]], c.proporcao || "", v => mexe("proporcao", v || null))));
    if (c.tipo === "imagem") {
      corpo.appendChild(campoFaixa("transparência", .1, 1, .05, c.opacidade ?? 1, x => Math.round((1 - x) * 100) + "%", v => mexe("opacidade", v)));
      corpo.appendChild(campoFaixa("bordas esfumadas", 0, 1, .05, c.esfumar || 0, x => x ? Math.round(x * 100) + "%" : "sem", v => mexe("esfumar", v || null)));
    }
    if (c.tipo === "video") corpo.appendChild(campoFaixa("começar o clipe no segundo", 0, 60, 0.1, c.inicio_clip || 0, seg, v => mexe("inicio_clip", v)));
  }
  if (c.tipo === "desenho") {
    corpo.appendChild(linha("forma", campoPilulas(Object.entries(S.estilos.desenhos).map(([k, d]) => [k, d.nome]), c.forma, v => mexe("forma", v))));
    corpo.appendChild(linha("cor", controleCor(c.cor || "#E8352E", v => mexe("cor", v))));
    corpo.appendChild(campoFaixa("espessura do traço", 3, 30, 1, c.espessura || 12, x => x + "px", v => mexe("espessura", v)));
  }
  if (c.tipo === "cascata") {
    const lista = document.createElement("div"); lista.className = "largo lista-titulos";
    (c.linhas || []).forEach((ln, i) => {
      const item = document.createElement("div"); item.className = "item-titulo";
      const p = S.proj.palavras[ln.palavra];
      item.innerHTML = `<span class="quando">${p ? fmtCurto(paraSaida(p.ini)) : "?"}</span><input type="text" value="${esc(ln.texto)}">
        <button class="btn borda pequeno" title="faz essa linha entrar na palavra que está tocando agora">entra agora</button><button class="remover" title="tirar linha">×</button>`;
      item.querySelector("input").oninput = e => { ln.texto = e.target.value; mudou({ controles: false }); };
      item.querySelector(".btn").onclick = () => { const w = palavraAtual(); if (w) { ln.palavra = w.i; delete ln.ini; mudou({ controles: false }); desenharEditorCamada(true); } };
      item.querySelector(".remover").onclick = () => { c.linhas.splice(i, 1); mudou({ controles: false }); desenharEditorCamada(true); };
      lista.appendChild(item);
    });
    corpo.appendChild(lista);
    const mais = document.createElement("button"); mais.className = "btn borda pequeno"; mais.textContent = "+ linha na palavra que está tocando";
    mais.onclick = () => { const w = palavraAtual(); if (!w) return; (c.linhas ||= []).push({ texto: limpa(w.t), palavra: w.i }); mudou({ controles: false }); desenharEditorCamada(true); };
    corpo.appendChild(mais);
    corpo.appendChild(campoChave("cada linha entra de um jeito", c.variar, v => mexe("variar", v)));
    corpo.appendChild(campoFaixa("espaço entre as linhas", .5, 2.2, .05, c.espaco ?? (c.passo != null ? c.passo / .07 * 1.4 : 1), x => x <= .75 ? "bem junto" : x <= 1.1 ? "junto" : x <= 1.5 ? "médio" : "solto",
      v => { delete c.passo; mexe("espaco", v); }, true));
    const todas = document.createElement("button"); todas.type = "button"; todas.className = "btn borda pequeno"; todas.textContent = "usar esse espaço em todas as cascatas";
    todas.onclick = () => { for (const x of S.proj.camadas) if (x.tipo === "cascata") { delete x.passo; x.espaco = c.espaco ?? 1; } mudou({ controles: false }); aviso("espaço aplicado em todas as cascatas"); };
    corpo.appendChild(todas);
  }
  if (c.tipo === "efeito") {
    corpo.appendChild(linha("efeito", campoPilulas(Object.entries(NOMES_EFEITO), c.efeito, v => { mexe("efeito", v); setTimeout(() => desenharEditorCamada(true), 80); })));
    if (c.efeito === "zoom") {
      corpo.appendChild(linha("jeito", campoPilulas([["suave", "suave"], ["seco", "seco, de uma vez"]], c.estilo || "suave", v => mexe("estilo", v))));
      corpo.appendChild(campoFaixa("quanto aproxima", 1.05, 1.6, .01, c.intensidade ?? 1.18, x => "+" + Math.round((x - 1) * 100) + "%", v => mexe("intensidade", v)));
      corpo.appendChild(campoFaixa("ponto de foco na horizontal", 0, 1, .01, c.x ?? .5, x => Math.round(x * 100) + "%", v => mexe("x", v)));
      corpo.appendChild(campoFaixa("ponto de foco na vertical", 0, 1, .01, c.y ?? .42, x => Math.round(x * 100) + "%", v => mexe("y", v)));
    } else if (c.efeito === "tremida") {
      corpo.appendChild(campoFaixa("força", .3, 3, .1, c.intensidade ?? 1, x => x.toFixed(1).replace(".", ","), v => mexe("intensidade", v)));
    } else {
      corpo.appendChild(linha("cor", controleCor(c.cor || "#FFFFFF", v => mexe("cor", v))));
      corpo.appendChild(campoFaixa("força", .2, 1, .05, c.intensidade ?? .9, x => Math.round(x * 100) + "%", v => mexe("intensidade", v)));
    }
  }
  if (c.tipo === "som") {
    corpo.appendChild(linha("som", campoPilulas(Object.keys(S.estilos.sons).map(k => [k, k]), c.som, v => { mexe("som", v); tocarSom(v, c.volume ?? .8); })));
    corpo.appendChild(campoFaixa("volume", .1, 1.5, .05, c.volume ?? .8, x => Math.round(x * 100) + "%", v => mexe("volume", v)));
  } else {
    corpo.appendChild(linha("som na entrada", campoPilulas([["", "nenhum"], ...Object.keys(S.estilos.sons).map(k => [k, k])], c.som || "",
      v => { mexe("som", v || null); if (v) tocarSom(v, c.som_volume ?? .8); })));
  }
  if (c.tipo !== "video" && c.tipo !== "desenho" && c.tipo !== "efeito" && c.tipo !== "som" && c.tipo !== "cascata" && c.modo !== "metade") {
    const ent = cp?.entrada || c.entrada || "pop";
    corpo.appendChild(linha("entrada", campoPilulas([["pop", "pop"], ["desliza", "sobe"], ["cai", "cai do alto"], ["esquerda", "vem da esquerda"], ["direita", "vem da direita"], ["fade", "aparece"], ["fadelento", "esmaece devagar"], ["escreve", "escrevendo"], ["nenhuma", "seco"]], ent, v => mexe("entrada", v))));
  }
  if (c.tipo === "impacto") corpo.appendChild(campoChave("ligar com linhas às fotos que estão na tela", c.ligar, v => mexe("ligar", v)));
  if (["impacto", "texto", "imagem", "video", "desenho"].includes(c.tipo)) {
    const at = campoChave("atrás da pessoa (recorta a pessoa do vídeo)", c.atras, v => { mexe("atras", v || null); if (v) aviso("recortando a pessoa pra prévia, leva alguns segundos"); });
    corpo.appendChild(at);
  }

  const telaInteira = (c.tipo === "imagem" || c.tipo === "video") && (c.modo === "tela" || c.modo === "metade");
  if (!telaInteira && c.tipo !== "efeito" && c.tipo !== "som") {
    const tamDef = c.tipo === "desenho" || c.tipo === "imagem" || c.tipo === "video" ? [.1, 1.2, .01, c.tamanho ?? .36, x => Math.round(x * 100) + "% da largura"] : [.3, 3, .05, c.tamanho ?? 1, x => Math.round(x * 100) + "%"];
    corpo.appendChild(campoFaixa("tamanho", tamDef[0], tamDef[1], tamDef[2], tamDef[3], tamDef[4], v => mexe("tamanho", v)));
    corpo.appendChild(campoFaixa("inclinação", -30, 30, 1, c.rot ?? cp?.rot ?? 0, x => x + "°", v => mexe("rot", v)));
    corpo.appendChild(campoFaixa("posição na horizontal", 0, 1, .01, c.x ?? .5, x => Math.round(x * 100) + "%", v => mexe("x", v)));
    corpo.appendChild(campoFaixa("posição na vertical", 0, 1, .01, c.y ?? .5, x => Math.round(x * 100) + "%", v => mexe("y", v)));
  }
  if (c.tipo === "texto") corpo.appendChild(campoChave("fica até o fim do vídeo", c.ate_o_fim, v => { mexe("ate_o_fim", v || null); setTimeout(() => desenharEditorCamada(true), 80); }));
  if (!c.ate_o_fim && c.tipo !== "som") corpo.appendChild(campoFaixa("duração", .3, 12, .1, c.duracao ?? 2, seg, v => mexe("duracao", v)));
  ed.appendChild(corpo);

  if (c.tipo === "impacto" || c.tipo === "texto" || c.tipo === "cascata") {
    const tabela = c.tipo === "impacto" ? S.estilos.impacto : c.tipo === "cascata" ? S.estilos.cascata : S.estilos.textos;
    const def = tabela[c.estilo] || Object.values(tabela)[0];
    const base = Object.assign({}, S.estilos.visual_padrao, def.visual, c.visual || {});
    const det = document.createElement("details"); det.className = "dobra"; det.open = true;
    det.innerHTML = "<summary>fonte, cor e contorno</summary>";
    const alvo = document.createElement("div"); det.appendChild(alvo);
    editorVisual(alvo, base, (k, val) => { (c.visual ||= {})[k] = val; mudou({ controles: false }); }, { tamanho: [20, 300] });
    ed.appendChild(det);
  }
  ed.querySelector("[data-acao=ir]").onclick = () => cp && irParaSaida(cp.ini_out + Math.min(.6, (cp.fim_out - cp.ini_out) / 2));
  ed.querySelector("[data-acao=duplicar]").onclick = () => {
    const n = JSON.parse(JSON.stringify(c)); n.id = novoId(c.tipo.slice(0, 3));
    n.x = Math.min(.95, (n.x ?? .5) + .06); n.y = Math.min(.95, (n.y ?? .5) + .04);
    adicionarCamada(n);
  };
  ed.querySelector("[data-acao=apagar]").onclick = () => apagarCamada(c.id);
}

/* ============================================================ desfazer e refazer */
const H = { pilha: [], pos: -1, t: null, aplicando: false };
function registrar() {
  if (H.aplicando || !S.proj) return;
  clearTimeout(H.t);
  H.t = setTimeout(gravarHistorico, 350);
}
function gravarHistorico() {
  H.t = null;
  const foto = JSON.stringify(S.proj);
  if (H.pilha[H.pos] === foto) return;
  H.pilha = H.pilha.slice(0, H.pos + 1);
  H.pilha.push(foto);
  if (H.pilha.length > 150) H.pilha.shift();
  H.pos = H.pilha.length - 1;
  botoesHistorico();
}
function botoesHistorico() {
  $("#btn-desfazer").disabled = H.pos <= 0;
  $("#btn-refazer").disabled = H.pos >= H.pilha.length - 1;
}
function aplicarHistorico(pos) {
  H.aplicando = true;
  H.pos = pos;
  S.proj = JSON.parse(H.pilha[pos]);
  S.sujo = true;
  clearTimeout(tSalvar); tSalvar = setTimeout(salvar, 200);
  tudo();
  H.aplicando = false;
  botoesHistorico();
}
function desfazer() {
  if (H.t) { clearTimeout(H.t); gravarHistorico(); }
  if (H.pos > 0) { aplicarHistorico(H.pos - 1); aviso("desfeito"); }
}
function refazer() { if (H.pos < H.pilha.length - 1) { aplicarHistorico(H.pos + 1); aviso("refeito"); } }
$("#btn-desfazer").onclick = desfazer;
$("#btn-refazer").onclick = refazer;

/* ============================================================ linha do tempo, no jeito do CapCut
   cada bloco é um pedaço do vídeo final, em ordem e sem os buracos. clique escolhe o bloco
   e leva a agulha até ali; puxar a ponta aumenta ou diminui o bloco; Delete apaga; Ctrl+B
   divide na agulha. tudo vira cortes_tempo (o que sai) e manter_tempo (o que você esticou). */
let ONDA = null;
const LT = { pxs: null, sel: null, arrasto: null, PAD: 14, REGUA: 22, ALT: 120 };
async function carregarOnda() { ONDA = (await api("GET", "/api/onda")).dados; desenharOnda(); }

function blocosLt() {
  const segs = S.plano?.segmentos || [], div = (S.proj.divisoes || []).slice().sort((a, b) => a - b), out = [];
  segs.forEach((s, k) => {
    const v = s.vel || 1;
    let ini = s.ini;
    for (const d of div) if (d > ini + 0.05 && d < s.fim - 0.05) { out.push({ ini, fim: d, out: s.out + (ini - s.ini) / v, vel: v, seg: k }); ini = d; }
    out.push({ ini, fim: s.fim, out: s.out + (ini - s.ini) / v, vel: v, seg: k });
  });
  return out;
}
function pxsLt() {
  const larg = $("#onda-rolagem").clientWidth - LT.PAD * 2, dur = S.plano?.duracao_saida || 1;
  if (!LT.pxs) LT.pxs = Math.max(14, Math.min(120, larg / dur));
  return LT.pxs;
}
function xLt(out) { return LT.PAD + out * pxsLt(); }
function larguraLt() { return Math.max($("#onda-rolagem").clientWidth, xLt(S.plano?.duracao_saida || 0) + LT.PAD + 40); }

function desenharOnda() {
  const cv = $("#onda"), rol = $("#onda-rolagem");
  if (!cv || !S.plano || !rol.clientWidth) return;
  $("#onda-espaco").style.width = larguraLt() + "px";
  const w = rol.clientWidth, H = LT.ALT, dpr = devicePixelRatio || 1, sx = rol.scrollLeft;
  cv.width = w * dpr; cv.height = H * dpr; cv.style.width = w + "px"; cv.style.height = H + "px";
  const g = cv.getContext("2d"); g.scale(dpr, dpr); g.clearRect(0, 0, w, H);
  g.translate(-sx, 0);
  const pxs = pxsLt(), dur = S.plano.duracao_saida || 0;
  // régua no tempo do vídeo final
  const passo = [1, 2, 5, 10, 15, 30, 60].find(p => p * pxs >= 56) || 60, miudo = passo / 5;
  g.fillStyle = "#b5b5b5"; g.font = "600 10px system-ui, sans-serif"; g.textBaseline = "top";
  for (let n = Math.max(0, Math.floor((sx - LT.PAD) / pxs / miudo)); n * miudo <= dur + miudo && xLt(n * miudo) < sx + w; n++) {
    const t = n * miudo, x = xLt(t), grande = n % 5 === 0;
    g.fillRect(x, grande ? 14 : 18, 1, grande ? 8 : 4);
    if (grande) { g.fillStyle = "#8a8a8a"; g.fillText(fmtCurto(t), x + 3, 2); g.fillStyle = "#b5b5b5"; }
  }
  // blocos
  const top = LT.REGUA + 6, h = H - top - 10, blocos = previaArrasto(blocosLt());
  if (LT.sel && !LT.arrasto) { LT.sel = blocoEscolhido(blocos); botoesLt(); }
  const ps = ONDA?.picos, porS = ONDA?.por_segundo || 1;
  for (const b of blocos) {
    const x0 = xLt(b.out), x1 = xLt(b.out + (b.fim - b.ini) / b.vel);
    if (x1 < sx - 4 || x0 > sx + w + 4) continue;
    const larg = Math.max(1, x1 - x0 - 2), sel = LT.sel && Math.abs(LT.sel.ini - b.ini) < 0.002;
    g.save(); g.beginPath(); g.roundRect(x0 + 1, top, larg, h, 6); g.fillStyle = sel ? "#2b2b2b" : "#444"; g.fill(); g.clip();
    if (ps) {
      g.fillStyle = sel ? "#fb76b2" : "#f3a9ca";
      for (let x = Math.max(x0, sx - 2); x < Math.min(x1, sx + w + 2); x += 3) {
        const t = b.ini + (x - x0) / pxs * b.vel, t2 = t + 3 / pxs * b.vel;
        let pico = 0; for (let i = Math.floor(t * porS); i < Math.ceil(t2 * porS) && i < ps.length; i++) pico = Math.max(pico, ps[i]);
        const alt = Math.max(1.5, Math.min(1, pico * 1.6) * (h - 18));
        g.fillRect(x, top + 8 + (h - 8 - alt) / 2, 2, alt);
      }
    }
    if (larg > 44) { g.fillStyle = "rgba(255,255,255,.75)"; g.font = "600 10px system-ui, sans-serif"; g.fillText(seg((b.fim - b.ini) / b.vel), x0 + (sel ? 14 : 6), top + 3); }
    g.restore();
    if (sel) {
      g.strokeStyle = "#fff"; g.lineWidth = 2; g.beginPath(); g.roundRect(x0 + 1, top, larg, h, 6); g.stroke();
      for (const [hx, lado] of [[x0 + 1, 1], [x0 + 1 + larg, -1]]) {
        g.fillStyle = "#fb76b2"; g.beginPath(); g.roundRect(lado > 0 ? hx : hx - 9, top, 9, h, lado > 0 ? [6, 0, 0, 6] : [0, 6, 6, 0]); g.fill();
        g.fillStyle = "#fff"; g.fillRect(hx + (lado > 0 ? 4 : -5), top + h / 2 - 8, 1.5, 16);
      }
    }
  }
  moverAgulha();
}
/* o bloco escolhido continua escolhido depois do replanejamento, mesmo que as pontas mexam um pouco */
function blocoEscolhido(blocos) {
  let melhor = null, mais = 0.01;
  for (const b of blocos) { const s = Math.min(b.fim, LT.sel.fim) - Math.max(b.ini, LT.sel.ini); if (s > mais) { mais = s; melhor = b; } }
  return melhor;
}
function previaArrasto(blocos) {
  const a = LT.arrasto; if (!a || a.tipo !== "ponta") return blocos;
  const k = blocos.findIndex(b => Math.abs(b.ini - a.bloco.ini) < 0.002); if (k < 0) return blocos;
  const novo = blocos.map(b => ({ ...b }));
  if (a.lado === "ini") novo[k].ini = a.valor; else novo[k].fim = a.valor;
  let out = k ? novo[k - 1].out + (novo[k - 1].fim - novo[k - 1].ini) / novo[k - 1].vel : novo[0].out;
  for (let i = k; i < novo.length; i++) { novo[i].out = out; out += (novo[i].fim - novo[i].ini) / novo[i].vel; }
  return novo;
}

/* agulha: segue o vídeo, rola junto quando toca e dá pra arrastar */
function moverAgulha() {
  const ag = $("#agulha"), rol = $("#onda-rolagem"); if (!ag || !S.plano) return;
  const sai = paraSaida(video.currentTime), x = xLt(sai);
  ag.style.left = x + "px";
  const cab = $("#cabeca-agulha"), txt = `${Math.floor(sai / 60)}:${(sai % 60).toFixed(1).padStart(4, "0").replace(".", ",")}`;
  if (cab.textContent !== txt) cab.textContent = txt;
  if (!video.paused && !LT.arrasto && (x < rol.scrollLeft + 20 || x > rol.scrollLeft + rol.clientWidth - 40))
    rol.scrollLeft = Math.max(0, x - rol.clientWidth * .25);
  const bt = $("#lt-tempo"); if (bt) bt.textContent = `${fmtCurto(sai)} / ${fmtCurto(S.plano.duracao_saida || 0)}`;
}
function outDoPonteiro(e) {
  const rol = $("#onda-rolagem"), r = rol.getBoundingClientRect();
  return Math.max(0, Math.min(S.plano?.duracao_saida || 0, (e.clientX - r.left + rol.scrollLeft - LT.PAD) / pxsLt()));
}
function irParaSaidaLt(out) { video.currentTime = paraOriginal(Math.min(out, (S.plano?.duracao_saida || 0) - 0.01)); moverAgulha(); }

/* cortar e esticar, sempre no tempo da gravação original */
function juntarIntervalos(lista) {
  lista.sort((x, y) => x.ini - y.ini);
  for (let i = lista.length - 1; i > 0; i--) if (lista[i].ini <= lista[i - 1].fim + 0.001) { lista[i - 1].fim = Math.max(lista[i - 1].fim, lista[i].fim); lista.splice(i, 1); }
  return lista;
}
function tirarIntervalo(lista, a, b) {
  const out = [];
  for (const c of lista || []) {
    if (c.fim <= a || c.ini >= b) { out.push(c); continue; }
    if (c.ini < a) out.push({ ini: c.ini, fim: a });
    if (c.fim > b) out.push({ ini: b, fim: c.fim });
  }
  return out;
}
const r3 = v => Math.round(v * 1000) / 1000;
function cortarTrecho(a, b) {
  a = r3(a); b = r3(b); if (b - a < 0.02) return;
  S.proj.manter_tempo = tirarIntervalo(S.proj.manter_tempo, a, b);
  S.proj.cortes_tempo = juntarIntervalos([...(S.proj.cortes_tempo || []), { ini: a, fim: b }]);
  for (const p of S.proj.palavras) { const m = (p.ini + p.fim) / 2; if (m >= a && m <= b && !p.cortada) Object.assign(p, { cortada: true, motivo: "linha do tempo", origem: "voce" }); }
}
function manterTrecho(a, b) {
  a = r3(a); b = r3(b); if (b - a < 0.02) return;
  S.proj.cortes_tempo = tirarIntervalo(S.proj.cortes_tempo, a, b);
  S.proj.manter_tempo = juntarIntervalos([...(S.proj.manter_tempo || []), { ini: a, fim: b }]);
  for (const p of S.proj.palavras) { const m = (p.ini + p.fim) / 2; if (m >= a && m <= b && p.cortada) { p.cortada = false; p.origem = "voce"; delete p.motivo; delete p.regra; } }
}
function apagarBloco() {
  const b = LT.sel; if (!b) return;
  cortarTrecho(b.ini, b.fim); LT.sel = null; botoesLt();
  aviso(`${seg(b.fim - b.ini)} apagados. o resto do vídeo encostou`); mudou({ transcricao: true });
}
function dividirNaAgulha() {
  const t = video.currentTime;
  if (!segDe(t)) return aviso("ponha a agulha em cima de um bloco pra dividir");
  const d = r3(t);
  S.proj.divisoes = [...(S.proj.divisoes || []).filter(x => Math.abs(x - d) > 0.05), d];
  LT.sel = blocosLt().find(b => Math.abs(b.ini - d) < 0.002) || null;
  botoesLt(); aviso("dividido. o bloco da direita ficou escolhido"); mudou();
}
function botoesLt() { const a = $("#lt-apagar"); if (a) a.disabled = !LT.sel; }

/* ponteiro: pontas, blocos e régua */
function acharNoPonteiro(e) {
  const out = outDoPonteiro(e), rol = $("#onda-rolagem"), r = rol.getBoundingClientRect();
  const x = e.clientX - r.left + rol.scrollLeft, y = e.clientY - r.top;
  if (y < LT.REGUA + 4) return { tipo: "regua", out };
  for (const b of blocosLt()) {
    const x0 = xLt(b.out), x1 = xLt(b.out + (b.fim - b.ini) / b.vel);
    if (x < x0 || x > x1) continue;
    // a ponta é a beirada de dentro do próprio bloco; bloco curto deixa o meio livre pro clique
    const zona = Math.min(LT.sel && Math.abs(LT.sel.ini - b.ini) < 0.002 ? 10 : 7, (x1 - x0) * 0.3);
    if (x - x0 <= zona) return { tipo: "ponta", lado: "ini", bloco: b };
    if (x1 - x <= zona) return { tipo: "ponta", lado: "fim", bloco: b };
    return { tipo: "bloco", bloco: b, out };
  }
  return { tipo: "vazio", out };
}
function limitesPonta(b, lado) {
  const bs = blocosLt(), k = bs.findIndex(x => Math.abs(x.ini - b.ini) < 0.002);
  const dur = S.proj.info?.duracao || b.fim + 60;
  if (lado === "ini") return [k > 0 ? bs[k - 1].fim : 0, b.fim - 0.1];
  return [b.ini + 0.1, k < bs.length - 1 ? bs[k + 1].ini : dur];
}
(function ponteiroLt() {
  const rol = $("#onda-rolagem"); if (!rol) return;
  rol.addEventListener("pointerdown", e => {
    if (e.button !== 0) return;
    const alvo = e.target.closest("#cabeca-agulha") ? { tipo: "regua", out: outDoPonteiro(e) } : acharNoPonteiro(e);
    rol.setPointerCapture(e.pointerId);
    if (alvo.tipo === "ponta") {
      video.pause();
      LT.sel = alvo.bloco; botoesLt();
      LT.arrasto = { ...alvo, x0: e.clientX, valor: alvo.bloco[alvo.lado], lim: limitesPonta(alvo.bloco, alvo.lado) };
    } else if (alvo.tipo === "bloco") {
      LT.sel = alvo.bloco; botoesLt();
      LT.arrasto = { tipo: "agulha" }; irParaSaidaLt(alvo.out);
    } else {
      if (alvo.tipo === "vazio") { LT.sel = null; botoesLt(); }
      LT.arrasto = { tipo: "agulha" }; video.pause(); irParaSaidaLt(alvo.out);
    }
    desenharOnda(); e.preventDefault();
  });
  rol.addEventListener("pointermove", e => {
    const a = LT.arrasto;
    if (!a) {
      const h = acharNoPonteiro(e);
      rol.style.cursor = h.tipo === "ponta" ? "ew-resize" : h.tipo === "bloco" ? "pointer" : "text";
      return;
    }
    if (a.tipo === "agulha") { irParaSaidaLt(outDoPonteiro(e)); return; }
    const dt = (e.clientX - a.x0) / pxsLt() * a.bloco.vel;
    a.valor = Math.max(a.lim[0], Math.min(a.lim[1], a.bloco[a.lado] + dt));
    $("#lt-tempo").textContent = `${a.valor > a.bloco[a.lado] === (a.lado === "fim") ? "+" : "−"}${seg(Math.abs(a.valor - a.bloco[a.lado]))}`;
    desenharOnda();
  });
  const solta = () => {
    const a = LT.arrasto; LT.arrasto = null; if (!a) return;
    if (a.tipo !== "ponta") return;
    const b = a.bloco, v = a.valor;
    if (Math.abs(v - b[a.lado]) < 0.02) { desenharOnda(); return; }
    if (a.lado === "ini") (v > b.ini ? cortarTrecho(b.ini, v) : manterTrecho(v, b.ini));
    else (v < b.fim ? cortarTrecho(v, b.fim) : manterTrecho(b.fim, v));
    LT.sel = { ...b, [a.lado]: v };
    aviso(v > b[a.lado] === (a.lado === "fim") ? "esticado. o trecho que estava fora voltou" : "encurtado");
    mudou({ transcricao: true });
  };
  rol.addEventListener("pointerup", solta); rol.addEventListener("pointercancel", solta);
  rol.addEventListener("scroll", () => desenharOnda());
  // Ctrl/⌘ + roda ou pinça: zoom no ponto do mouse (a roda sozinha continua rolando a página)
  rol.addEventListener("wheel", e => {
    if (e.ctrlKey || e.metaKey) {
      e.preventDefault();
      const r = rol.getBoundingClientRect(), out = outDoPonteiro(e);
      zoomLt(pxsLt() * Math.exp(-e.deltaY * 0.01), out, e.clientX - r.left);
    }
  }, { passive: false });
  $("#lt-zoom").oninput = e => zoomLt(+e.target.value, paraSaida(video.currentTime));
  $("#lt-mais").onclick = () => zoomLt(pxsLt() * 1.5, paraSaida(video.currentTime));
  $("#lt-menos").onclick = () => zoomLt(pxsLt() / 1.5, paraSaida(video.currentTime));
  $("#lt-dividir").onclick = dividirNaAgulha;
  $("#lt-apagar").onclick = apagarBloco;
  new ResizeObserver(() => desenharOnda()).observe(rol);
})();
function zoomLt(pxs, out, naTela) {
  const rol = $("#onda-rolagem");
  if (naTela === undefined) naTela = xLt(out) - rol.scrollLeft;
  LT.pxs = Math.max(6, Math.min(300, pxs));
  $("#lt-zoom").value = LT.pxs;
  desenharOnda();
  rol.scrollLeft = Math.max(0, xLt(out) - naTela);
  desenharOnda();
}
document.addEventListener("keydown", e => {
  if (S.aba !== "cortes" || e.target.matches("input, textarea, select, [contenteditable]")) return;
  if ((e.key === "Delete" || e.key === "Backspace") && LT.sel) { e.preventDefault(); apagarBloco(); }
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "b") { e.preventDefault(); dividirNaAgulha(); }
  if (e.key === "Escape" && LT.sel) { LT.sel = null; botoesLt(); desenharOnda(); }
});

/* ============================================================ cor do vídeo */
function tabela(v) { return v.join(" "); }
function filtroSvg(id, cv) {
  const ns = "http://www.w3.org/2000/svg";
  let f = document.getElementById(id);
  if (!f) {
    f = document.createElementNS(ns, "filter"); f.id = id; f.setAttribute("color-interpolation-filters", "sRGB");
    f.innerHTML = `<feComponentTransfer><feFuncR type="table"/><feFuncG type="table"/><feFuncB type="table"/></feComponentTransfer><feColorMatrix type="saturate"/>`;
    $("#svg-filtros").appendChild(f);
  }
  const [r, g, b] = f.querySelectorAll("feFuncR, feFuncG, feFuncB");
  r.setAttribute("tableValues", tabela(cv.r)); g.setAttribute("tableValues", tabela(cv.g)); b.setAttribute("tableValues", tabela(cv.b));
  f.querySelector("feColorMatrix").setAttribute("values", cv.saturacao);
}
let quadroLooks = null, quadroLooksDados = null;
function capturarQuadroLooks() {
  try {
    const c = document.createElement("canvas"); c.width = 180; c.height = 280;
    const g = c.getContext("2d"); const vw = video.videoWidth, vh = video.videoHeight; if (!vw) return;
    const e = Math.max(180 / vw, 280 / vh);
    g.drawImage(video, (180 - vw * e) / 2, (280 - vh * e) / 2, vw * e, vh * e);
    quadroLooks = c.toDataURL("image/jpeg", .8);
    quadroLooksDados = g.getImageData(0, 0, 180, 280);
  } catch (err) { quadroLooks = null; }
}
function desenharCor() {
  const alvo = $("#cor"); if (!alvo || !S.proj) return;
  const c = S.proj.cor;
  alvo.innerHTML = "";
  if (!quadroLooks) capturarQuadroLooks();
  const looks = S.estilos.filtros_cor;
  const grade = document.createElement("div"); grade.className = "looks";
  for (const [k, lk] of Object.entries(looks)) {
    const b = document.createElement("button"); b.className = "look" + ((c.look || "nenhum") === k ? " ativa" : "");
    b.title = lk.descricao || "";
    if (lk.lut) {
      b.innerHTML = `<div class="mini-look" style="${quadroLooks ? `background-image:url(${quadroLooks});` : ""}"></div>${esc(lk.nome)}<span class="grupo-look">seu estilo</span>`;
      miniaturaLut(k, lk.url).then(u => { if (u) b.querySelector(".mini-look").style.backgroundImage = `url(${u})`; });
    } else {
      filtroSvg("look-" + k, lk);
      b.innerHTML = `<div class="mini-look" style="${quadroLooks ? `background-image:url(${quadroLooks});` : ""}filter:url(#look-${k})"></div>${esc(lk.nome)}`;
    }
    b.onclick = () => { c.look = k; if (c.intensidade == null) c.intensidade = 1; mudou({ controles: false }); desenharCor(); };
    grade.appendChild(b);
  }
  alvo.appendChild(grade);
  const vis = document.createElement("div"); vis.className = "vis";
  const mexe = (chave, v) => { c[chave] = v; mudou({ controles: false }); };
  vis.appendChild(campoFaixa("intensidade do filtro", 0, 1, .05, c.intensidade ?? 1, x => Math.round(x * 100) + "%", v => mexe("intensidade", v)));
  vis.appendChild(campoFaixa("temperatura", -1, 1, .01, c.temperatura || 0, x => x > .02 ? "mais quente" : x < -.02 ? "mais fria" : "neutra", v => mexe("temperatura", v)));
  vis.appendChild(campoFaixa("brilho", -.25, .25, .005, c.brilho || 0, x => (x > 0 ? "+" : "") + Math.round(x * 100), v => mexe("brilho", v)));
  vis.appendChild(campoFaixa("contraste", .6, 1.6, .01, c.contraste ?? 1, x => Math.round(x * 100) + "%", v => mexe("contraste", v)));
  vis.appendChild(campoFaixa("saturação", 0, 2, .01, c.saturacao ?? 1, x => Math.round(x * 100) + "%", v => mexe("saturacao", v)));
  vis.appendChild(campoFaixa("nitidez", 0, 1.5, .05, c.nitidez || 0, x => x ? Math.round(x * 100) + "%" : "sem", v => mexe("nitidez", v)));
  const auto = campoChave("correção automática de luz e branco (antes do filtro)", c.auto, v => { c.auto = v; mudou({ controles: false }); });
  auto.classList.add("largo"); vis.appendChild(auto);
  alvo.appendChild(vis);
}
$("#enviar-cube").onchange = async e => {
  const arq = e.target.files[0]; if (!arq) return;
  const r = await api("POST", `/api/cores?nome=${encodeURIComponent(arq.name)}`, arq, true);
  e.target.value = "";
  if (!r.ok) { aviso(r.dados.erro || "não consegui instalar o filtro"); return; }
  S.estilos = (await api("GET", "/api/estilos")).dados;
  S.proj.cor.look = r.dados.id; S.proj.cor.intensidade = 1;
  desenharCor(); mudou({ controles: false });
  aviso("filtro instalado e aplicado. ele fica disponível em todos os vídeos");
};
$("#cor-auto").onclick = async e => {
  const b = e.currentTarget;
  b.disabled = true; b.textContent = "analisando o vídeo";
  const r = await api("POST", "/api/cor-auto");
  b.disabled = false; b.textContent = "corrigir a cor automaticamente";
  if (!r.ok) { aviso("não consegui analisar a cor agora"); return; }
  Object.assign(S.proj.cor, r.dados, { auto: true });
  desenharCor(); mudou({ controles: false });
  aviso("cor corrigida: luz e branco acertados. dá pra ajustar nos controles");
};
function aplicarCorPrevia() {
  const c = S.plano?.cor; const cel = $("#celular");
  $(".tela-video").style.filter = S.pbAgora ? (c && !c.neutra ? "url(#filtro-cor) grayscale(1)" : "grayscale(1)") : "";
  if (!c || c.neutra) { cel.classList.remove("cor-ativa"); return; }
  cel.classList.add("cor-ativa");
  const chave = tabela(c.r) + tabela(c.g) + tabela(c.b) + c.saturacao;
  if (chave === aplicarCorPrevia.ultima) return;
  aplicarCorPrevia.ultima = chave;
  $("#fc-r").setAttribute("tableValues", tabela(c.r));
  $("#fc-g").setAttribute("tableValues", tabela(c.g));
  $("#fc-b").setAttribute("tableValues", tabela(c.b));
  $("#fc-sat").setAttribute("values", c.saturacao);
}

/* ============================================================ trilha de fundo e sons */
function desenharTrilhaFundo() {
  const alvo = $("#trilha"); if (!alvo || !S.proj) return;
  const tr = S.proj.trilha, musicas = S.insertos.filter(i => i.tipo === "audio");
  alvo.innerHTML = "";
  if (!musicas.length && !tr.arquivo) { alvo.innerHTML = `<p class="mini">nenhuma música enviada ainda.</p>`; return; }
  const grade = document.createElement("div"); grade.className = "vis";
  const sel = document.createElement("label"); sel.className = "campo";
  sel.innerHTML = `música <select><option value="">sem trilha</option>${musicas.map(m => `<option ${m.nome === tr.arquivo ? "selected" : ""}>${esc(m.nome)}</option>`).join("")}</select>`;
  sel.querySelector("select").onchange = e => { tr.arquivo = e.target.value || null; mudou({ controles: false }); };
  grade.appendChild(sel);
  grade.appendChild(campoFaixa("volume da música", .02, .6, .01, tr.volume ?? .14, x => Math.round(x * 100) + "%", v => { tr.volume = v; mudou({ controles: false }); }));
  const ch = campoChave("abaixar a música quando você fala", tr.abaixar_na_fala !== false, v => { tr.abaixar_na_fala = v; mudou({ controles: false }); });
  ch.classList.add("largo"); grade.appendChild(ch);
  alvo.appendChild(grade);
}
const cacheSons = {};
function tocarSom(nome, volume = .8) {
  if (!nome || nome === "nenhum") return;
  const src = S.estilos.sons[nome] || `/insertos/${encodeURIComponent(nome)}`;
  const base = cacheSons[src] ||= new Audio(src);
  const a = base.cloneNode(); a.volume = Math.min(1, volume); a.play().catch(() => {});
}
let outAnterior = 0;
function efeitosPrevia() {
  if (!S.plano) return;
  const out = paraSaida(video.currentTime);
  const ef = Motion.efeitoBase(S.plano.camadas, out);
  const segAtual = segDe(video.currentTime);
  if (segAtual && segAtual.zoom > 1.001) {
    const z = segAtual.zoom, f = segAtual.foco;
    // recorte do plano fechado: o canto (f) vira a origem; escalar em volta de f*z/(z-1) dá o mesmo resultado
    if (ef.z === 1) { ef.fx = f ? f[0] * z / (z - 1) : .5; ef.fy = f ? f[1] * z / (z - 1) : .42; }
    ef.z *= z;
  }
  const vel = S.plano.velocidade || 1;
  if (Math.abs(video.playbackRate - vel) > .001) { video.playbackRate = vel; fundo.playbackRate = vel; }
  const tv = $(".tela-video");
  tv.style.transformOrigin = `${ef.fx * 100}% ${ef.fy * 100}%`;
  S.pbAgora = (S.plano.camadas || []).some(c => c.tipo === "efeito" && c.efeito === "pb" && out >= c.ini_out && out < c.fim_out);
  tv.style.transform = ef.z !== 1 || ef.sx || ef.sy ? `translate(${-ef.sx * 100}%, ${-ef.sy * 100}%) scale(${ef.z})` : "";
  aplicarCorPrevia();
  desenharLutPrevia();
  if (!video.paused && out > outAnterior && out - outAnterior < .3) {
    for (const s of S.plano.sons || []) if (s.ini_out > outAnterior && s.ini_out <= out) tocarSom(s.som, s.volume);
  }
  outAnterior = out;
  const ta = $("#trilha-audio"), tr = S.plano.trilha;
  if (tr && !video.paused) {
    const src = "/insertos/" + encodeURIComponent(tr.arquivo);
    if (!ta.src.endsWith(src)) ta.src = src;
    ta.volume = Math.min(1, (tr.volume ?? .14) * 1.8);
    if (ta.duration && Math.abs(ta.currentTime - out % ta.duration) > .4) ta.currentTime = out % ta.duration;
    if (ta.paused) ta.play().catch(() => {});
  } else if (!ta.paused) ta.pause();
  if (S.aba === "cortes" && !video.paused) desenharOnda();
}


/* ============================================================ ver o gancho enquanto edita
   Qualquer mudança no cartão do gancho pausa o vídeo num ponto em que a abertura está
   inteira na tela (depois das entradas), pra ver a mudança na hora. */
let tVerGancho;
function verGancho() {
  const g = S.proj?.gancho; if (!g) return;
  const fim = +(g.duracao || 3);
  const alvo = Math.min(fim - .25, (g.modelo === "texto" && g.etiqueta) ? 1.9 : (g.modelo === "imagens" ? 1.4 : 1.0));
  const agora = paraSaida(video.currentTime);
  if (!video.paused) video.pause();
  if (agora < .7 || agora > fim - .2) video.currentTime = paraOriginal(Math.max(.05, alvo));
}
(function ligarVerGancho() {
  const cartao = $("#g-texto")?.closest(".cartao"); if (!cartao) return;
  const dispara = () => { clearTimeout(tVerGancho); tVerGancho = setTimeout(verGancho, 60); };
  cartao.addEventListener("input", dispara);
  cartao.addEventListener("click", e => { if (e.target.id !== "g-ativo" && e.target.closest("button, .pilula, .modelo-g, input, select, textarea, summary")) dispara(); });
  cartao.addEventListener("focusin", dispara);
})();

/* ============================================================ tipo de vídeo (receita) */
function desenharTipos() {
  const alvo = $("#tipos"); if (!alvo || !S.estilos.tipos) return;
  const atual = S.proj.ajustes.tipo || "";
  alvo.innerHTML = Object.entries(S.estilos.tipos).map(([k, t]) =>
    `<button type="button" class="pilula${k === atual ? " ativa" : ""}" data-v="${k}">${esc(t.nome)}</button>`).join("");
  alvo.onclick = async e => {
    const k = e.target.closest(".pilula")?.dataset.v; if (!k) return;
    const t = S.estilos.tipos[k];
    // a receita é aplicada no motor, que mede o ritmo da fala pra escolher a velocidade
    const r = await api("POST", "/api/tipo", { proj: S.proj, tipo: k });
    if (r.ok) {
      S.proj.ajustes = r.dados.ajustes; S.proj.legenda = r.dados.legenda;
      const vel = String(r.dados.ajustes.velocidade).replace(".", ",");
      aviso(`receita de ${t.nome} aplicada: ${vel}x${r.dados.ajustes.silabas_s ? ` (fala a ${String(r.dados.ajustes.silabas_s).replace(".", ",")} sílabas/s)` : ""}`);
      tudo(); mudou(); return;
    }
    const aj = S.proj.ajustes;
    aj.tipo = k; aj.velocidade = t.velocidade; aj.ritmo = t.ritmo; Object.assign(aj, RITMOS[t.ritmo] || {});
    const zc = aj.zoom_cortes ||= { intensidade: 1.18, frequencia: .45 };
    zc.ativo = !!t.zoom; if (t.zoom) zc.intensidade = t.zoom;
    aj.sons_auto = t.sons;
    const leg = S.proj.legenda;
    if (t.legenda === "domi") { leg.ativa = true; leg.posicao = .6; Object.assign(leg.visual, S.estilos.legenda_domi); }
    else leg.ativa = false;
    aviso(`receita de ${t.nome} aplicada: ${String(t.velocidade).replace(".", ",")}x, legenda ${t.legenda === "domi" ? "pequena no centro" : t.legenda === "pontual" ? "só nos momentos-chave" : "desligada"}`);
    tudo(); mudou();
  };
}

/* ============================================================ modelos de abertura (gancho) */
const DESENHO_MODELO = {
  caixa: `<span class="pessoa"></span><span class="t" style="top:26px"><span class="cx">gancho aqui</span></span>`,
  texto: `<span class="pessoa"></span><span class="t" style="top:74px;font-size:10px">gancho|aqui</span>`,
  rosto: `<span class="pessoa"></span><span class="t" style="top:56px;font-size:11px;text-transform:none;font-family:serif">gancho aqui</span>`,
  imagens: `<span class="ft" style="left:8px;top:10px;transform:rotate(-6deg)"></span><span class="ft" style="right:8px;top:10px;transform:rotate(5deg)"></span><span class="ft" style="left:3px;top:52px"></span><span class="ft" style="right:3px;top:52px"></span><span class="pessoa"></span><span class="t" style="top:36px">gancho aqui</span>`,
  icones: `<span class="ic" style="left:6px;top:8px">★</span><span class="ic" style="right:7px;top:6px">✦</span><span class="ic" style="left:12px;top:38px">☆</span><span class="ic" style="right:10px;top:36px">★</span><span class="pessoa"></span><span class="t" style="top:20px;font-size:15px;text-transform:none">gancho</span>`,
  palavras: `<span class="pessoa"></span><span class="t" style="top:32px;text-transform:none;font-size:10px">uma <b style="font-size:15px;font-family:serif">palavra</b></span>`,
};
function desenharModelosGancho() {
  const alvo = $("#g-modelos"); if (!alvo || !S.proj || !S.estilos.modelos_gancho) return;
  const g = S.proj.gancho, atual = g.modelo || "caixa";
  alvo.innerHTML = Object.entries(S.estilos.modelos_gancho).map(([k, m]) =>
    `<button type="button" class="modelo-g${k === atual ? " ativo" : ""}" data-m="${k}"><span class="mini-tela">${(DESENHO_MODELO[k] || "").replace("gancho|aqui", "gancho<br>aqui")}</span><small>${esc(m.nome)}</small></button>`).join("");
  alvo.onclick = e => {
    const b = e.target.closest(".modelo-g"); if (!b) return;
    aplicarModeloGancho(b.dataset.m);
  };
  desenharExtrasGancho();
}
function aplicarModeloGancho(modelo) {
  const g = S.proj.gancho, m = S.estilos.modelos_gancho[modelo];
  const v = { ...(g.visual || {}) }, cor = v.cor;
  g.modelo = modelo; g.posicao = m.posicao; g.duracao = m.duracao;
  if (modelo === "caixa") for (const k of ["fundo", "tamanho", "caixa_alta", "sombra", "entrelinhas"]) v[k] = S.estilos.gancho_padrao[k];
  else { Object.assign(v, m.visual); if (cor && cor.toUpperCase() !== "#FFFFFF") v.cor = cor; }
  g.visual = v;
  if (modelo === "palavras") g.ativo = true;
  if (modelo === "imagens" && !(g.imagens || []).length) g.imagens = S.insertos.filter(i => i.tipo === "imagem").slice(0, 4).map(i => i.nome);
  mudou();
}
function desenharExtrasGancho() {
  const alvo = $("#g-extras"); if (!alvo || !S.proj) return;
  const g = S.proj.gancho, modelo = g.modelo || "caixa";
  if (alvo.contains(document.activeElement) && document.activeElement.tagName === "INPUT") return;
  alvo.innerHTML = "";
  const grade = document.createElement("div"); grade.className = "vis";
  const campoTexto = (rotulo, chave, dica) => {
    const l = document.createElement("label"); l.className = "campo largo";
    l.innerHTML = `<span>${rotulo}</span><input type="text" placeholder="${esc(dica)}" value="${esc(g[chave] || "")}">`;
    l.querySelector("input").oninput = e => { g[chave] = e.target.value; mudou({ controles: false }); };
    grade.appendChild(l);
  };
  if (modelo === "imagens" || modelo === "icones") campoTexto("linha pequena em cima", "linha_pequena", modelo === "icones" ? "ex.: roube essas" : "ex.: como transformar");
  if (modelo === "texto") campoTexto("etiqueta que entra depois", "etiqueta", "ex.: letras ilegíveis");
  if (modelo === "imagens") {
    const fotos = S.insertos.filter(i => i.tipo === "imagem");
    const l = document.createElement("div"); l.className = "campo largo";
    l.innerHTML = `<span>fotos atrás de você (até 6, na ordem em que entram)</span>`;
    if (!fotos.length) l.innerHTML += `<p class="mini">envie fotos na aba camadas e escolha aqui.</p>`;
    const fila = document.createElement("div"); fila.style.cssText = "display:flex;flex-wrap:wrap;gap:6px";
    for (const f of fotos) {
      const sel = (g.imagens || []).includes(f.nome);
      const b = document.createElement("button"); b.type = "button";
      b.style.cssText = `width:54px;height:68px;padding:0;border-radius:8px;overflow:hidden;cursor:pointer;border:3px solid ${sel ? "var(--rosa-forte,#c2366f)" : "transparent"};opacity:${sel ? 1 : .55}`;
      b.innerHTML = `<img src="/insertos/${encodeURIComponent(f.nome)}" style="width:100%;height:100%;object-fit:cover">`;
      b.onclick = () => {
        const lista = g.imagens || [];
        g.imagens = lista.includes(f.nome) ? lista.filter(x => x !== f.nome) : [...lista, f.nome].slice(0, 6);
        mudou({ controles: false }); desenharExtrasGancho();
      };
      fila.appendChild(b);
    }
    l.appendChild(fila); grade.appendChild(l);
    grade.appendChild(campoChave("fotos atrás de você (recorta a pessoa; melhor quando você aparece de longe)", !!g.imagens_atras, v => { g.imagens_atras = v; mudou({ controles: false }); }));
  }
  if (modelo === "icones") {
    const nomes = S.estilos.icones_gancho || [];
    const escolhidos = g.icones && g.icones.length ? g.icones : null;
    const l = document.createElement("div"); l.className = "campo largo";
    l.innerHTML = `<span>ícones ${escolhidos ? "" : '<small class="mini">(mistura padrão)</small>'}</span>`;
    l.appendChild(campoPilulas([["", "mistura"], ...nomes.map(n => [n, n.replace("-", " ")])], escolhidos ? escolhidos[0] : "",
      v => { g.icones = v ? Array(10).fill(v) : null; mudou({ controles: false }); }));
    grade.appendChild(l);
    grade.appendChild(linha("cor dos ícones", controleCor(g.cor_icones || "#FB76B2", c => { g.cor_icones = c; mudou({ controles: false }); })));
    const solta = document.createElement("button"); solta.type = "button"; solta.className = "btn borda pequeno"; solta.textContent = "ícones coloridos (rosa, branco e amarelo)";
    solta.onclick = () => { delete g.cor_icones; mudou({ controles: false }); desenharExtrasGancho(); };
    grade.appendChild(solta);
  }
  if (modelo !== "caixa") grade.appendChild(campoChave("manter a legenda durante a abertura", !!g.legenda_junto, v => { g.legenda_junto = v; mudou({ controles: false }); }));
  if (modelo === "palavras") { const p = document.createElement("p"); p.className = "mini largo"; p.textContent = "as palavras vêm da sua fala, uma por vez. as que estão em destaque na legenda aparecem grandes."; grade.appendChild(p); }
  if (grade.children.length) alvo.appendChild(grade);
}

/* ============================================================ enquadramento
   Cada arquivo tem o seu: zoom (1 = cabe certinho) e qual parte aparece (x e y, 0,5 = centro).
   A conta é a mesma da exportação (render.py). Na prévia, o vídeo é posicionado por estilo. */
function arquivoNoTempo(t) {
  const arqs = S.proj?.arquivos || [];
  return arqs.find(a => t >= a.ini && t < a.fim) || arqs[arqs.length - 1] || null;
}
function quadroDe(a) {
  if (a?.quadro) {
    const q = { zoom: 1, x: .5, y: .5, ...a.quadro };
    return { zoom: Math.max(.5, Math.min(4, +q.zoom)), x: Math.max(0, Math.min(1, +q.x)), y: Math.max(0, Math.min(1, +q.y)) };
  }
  // sem ajuste manual: centraliza o rosto quando sobra imagem (mesma conta de projeto.py)
  const q = { zoom: 1, x: .5, y: .5 }, r = a?.rosto;
  if (r && S.proj?.formato?.enquadramento !== "ajustar") {
    const W = +a.info?.largura || 1080, H = +a.info?.altura || 1920, base = Math.max(1080 / W, 1920 / H);
    const dw = W * base / 1080, dh = H * base / 1920;
    if (dw > 1.001) q.x = Math.max(0, Math.min(1, (.5 - r.x * dw) / (1 - dw)));
    if (dh > 1.001) q.y = Math.max(0, Math.min(1, (.4 - r.y * dh) / (1 - dh)));
  }
  return q;
}
function retanguloArquivo(a, ajustar, capa) {
  const W = +a?.info?.largura || 1080, H = +a?.info?.altura || 1920;
  const q = capa ? { zoom: 1, x: .5, y: .5 } : quadroDe(a);
  const z = ajustar && !capa ? q.zoom : Math.max(1, q.zoom);
  const base = ajustar && !capa ? Math.min(1080 / W, 1920 / H) : Math.max(1080 / W, 1920 / H);
  const dw = W * base * z, dh = H * base * z;
  return { x: (1080 - dw) * q.x / 1080, y: (1920 - dh) * q.y / 1920, w: dw / 1080, h: dh / 1920 };
}
function caixaNaMidia(a) {
  const c = S.proj?.proxy && S.proj?.proxy_caixas && a ? S.proj.proxy_caixas[a.id] : null;
  return c ? { x: c[0], y: c[1], w: c[2], h: c[3] } : { x: 0, y: 0, w: 1, h: 1 };
}
function caixaDoElemento(a, ajustar, capa) {
  const r = retanguloArquivo(a, ajustar, capa), c = caixaNaMidia(a);
  const w = r.w / c.w, h = r.h / c.h;
  return { x: r.x - c.x * w, y: r.y - c.y * h, w, h };
}
function posicionar(el, cx) {
  const chave = `${cx.x.toFixed(4)},${cx.y.toFixed(4)},${cx.w.toFixed(4)},${cx.h.toFixed(4)}`;
  if (el._quadro === chave) return;
  el._quadro = chave;
  Object.assign(el.style, { objectFit: "fill", left: cx.x * 100 + "%", top: cx.y * 100 + "%",
    width: cx.w * 100 + "%", height: cx.h * 100 + "%", right: "auto", bottom: "auto" });
}
let caixaVideo = { x: 0, y: 0, w: 1, h: 1 };
function aplicarEnquadramento() {
  if (!S.proj) return;
  const a = arquivoNoTempo(video.currentTime);
  const ajustar = S.proj.formato.enquadramento === "ajustar";
  caixaVideo = caixaDoElemento(a, ajustar, false);
  posicionar(video, caixaVideo);
  posicionar(fundo, caixaDoElemento(a, false, true));
  for (const v of $("#tela-recorte").querySelectorAll("video")) posicionar(v, caixaVideo);
  const marca = $("#quadro-arquivo");
  if (marca && S.enquadrando) marca.textContent = (S.proj.arquivos || []).length > 1 ? `ajustando: ${a?.nome || ""}` : "";
}

function desenharEnquadramento() {
  const alvo = $("#quadro-ajuste"); if (!alvo || !S.proj) return;
  const a = arquivoNoTempo(video.currentTime);
  const ajustar = S.proj.formato.enquadramento === "ajustar";
  const q = quadroDe(a), varios = (S.proj.arquivos || []).length > 1;
  alvo.innerHTML = "";
  const topo = document.createElement("div"); topo.className = "linha-opcoes largo";
  const b = document.createElement("button"); b.type = "button";
  b.className = "btn pequeno " + (S.enquadrando ? "escuro" : "borda");
  b.textContent = S.enquadrando ? "pronto, terminei de enquadrar" : "mexer no enquadramento";
  b.onclick = () => { S.enquadrando = !S.enquadrando; $("#celular").classList.toggle("enquadrando", S.enquadrando); desenharEnquadramento(); };
  topo.appendChild(b);
  alvo.appendChild(topo);
  if (!S.enquadrando) {
    const p = document.createElement("p"); p.className = "mini";
    p.textContent = "arraste o vídeo na tela pra mudar o que aparece e use o zoom pra aproximar ou afastar" + (varios ? ". cada arquivo guarda o seu" : "");
    alvo.appendChild(p); return;
  }
  const grade = document.createElement("div"); grade.className = "vis";
  if (varios) { const n = document.createElement("p"); n.className = "mini largo"; n.id = "quadro-arquivo"; n.textContent = `ajustando: ${a?.nome || ""}`; grade.appendChild(n); }
  const min = ajustar ? .5 : 1;
  grade.appendChild(campoFaixa("zoom", min, 3, .01, Math.max(min, q.zoom), x => x.toFixed(2).replace(".", ",") + "×", v => mexerQuadro({ zoom: v }), true));
  grade.appendChild(campoFaixa("esquerda ↔ direita", 0, 1, .01, q.x, x => Math.round(x * 100) + "%", v => mexerQuadro({ x: v })));
  grade.appendChild(campoFaixa("cima ↕ baixo", 0, 1, .01, q.y, x => Math.round(x * 100) + "%", v => mexerQuadro({ y: v })));
  const acoes = document.createElement("div"); acoes.className = "linha-opcoes largo"; acoes.style.gap = "8px";
  const centro = document.createElement("button"); centro.type = "button"; centro.className = "btn borda pequeno"; centro.textContent = "voltar ao centro";
  centro.onclick = () => { mexerQuadro({ zoom: 1, x: .5, y: .5 }); desenharEnquadramento(); };
  acoes.appendChild(centro);
  if (varios) {
    const todos = document.createElement("button"); todos.type = "button"; todos.className = "btn borda pequeno"; todos.textContent = "usar em todos os arquivos";
    todos.onclick = () => { const q2 = quadroDe(arquivoNoTempo(video.currentTime)); for (const x of S.proj.arquivos) x.quadro = { ...q2 }; mudou({ controles: false }); aviso("enquadramento aplicado em todos os arquivos"); };
    acoes.appendChild(todos);
  }
  grade.appendChild(acoes);
  alvo.appendChild(grade);
}
function mexerQuadro(mud) {
  const a = arquivoNoTempo(video.currentTime); if (!a) return;
  const q = quadroDe(a);
  a.quadro = { ...q, ...mud };
  for (const k of ["zoom", "x", "y"]) a.quadro[k] = Math.round(a.quadro[k] * 1000) / 1000;
  aplicarEnquadramento();
  mudou({ controles: false });
}
(function arrastarQuadro() {
  const cel = $("#celular"), sup = $("#arrasto-quadro"); if (!sup) return;
  let ini = null;
  sup.addEventListener("pointerdown", e => {
    const a = arquivoNoTempo(video.currentTime); if (!a) return;
    ini = { px: e.clientX, py: e.clientY, q: quadroDe(a), a, r: sup.getBoundingClientRect() };
    sup.setPointerCapture(e.pointerId); e.preventDefault();
  });
  sup.addEventListener("pointermove", e => {
    if (!ini) return;
    const ajustar = S.proj.formato.enquadramento === "ajustar";
    const r = retanguloArquivo({ ...ini.a, quadro: ini.q }, ajustar, false);
    const dx = (e.clientX - ini.px) / ini.r.width, dy = (e.clientY - ini.py) / ini.r.height;
    const fx = Math.abs(1 - r.w) > .001 ? dx / (1 - r.w) : 0, fy = Math.abs(1 - r.h) > .001 ? dy / (1 - r.h) : 0;
    ini.a.quadro = { ...ini.q, x: Math.max(0, Math.min(1, ini.q.x + fx)), y: Math.max(0, Math.min(1, ini.q.y + fy)) };
    aplicarEnquadramento();
  });
  const fim = () => { if (!ini) return; ini = null; mexerQuadro({}); desenharEnquadramento(); };
  sup.addEventListener("pointerup", fim); sup.addEventListener("pointercancel", fim);
  sup.addEventListener("wheel", e => {
    e.preventDefault();
    const a = arquivoNoTempo(video.currentTime); if (!a) return;
    const min = S.proj.formato.enquadramento === "ajustar" ? .5 : 1;
    const q = quadroDe(a);
    mexerQuadro({ zoom: Math.max(min, Math.min(3, q.zoom * (e.deltaY < 0 ? 1.04 : 1 / 1.04))) });
    clearTimeout(sup._t); sup._t = setTimeout(desenharEnquadramento, 250);
  }, { passive: false });
  void cel;
})();

/* ============================================================ pessoa recortada na prévia */
let RECORTES = { chave: null, itens: [] }, pedindoRecorte = false, chaveFaixas = "";
async function carregarRecortes() {
  RECORTES = (await api("GET", "/api/recorte-previa")).dados || { itens: [] };
  const caixa = $("#tela-recorte"); caixa.innerHTML = "";
  for (const it of RECORTES.itens || []) {
    const v = document.createElement("video");
    v.src = "/previa/" + it.arquivo; v.muted = true; v.playsInline = true; v.preload = "auto";
    v.dataset.ini = it.ini; v.dataset.fim = it.fim;
    caixa.appendChild(v);
  }
}
function faixasAtras() {
  const fx = (S.plano?.camadas || []).filter(c => c.atras).map(c => [Math.max(0, c.ini_out - .08), c.fim_out + .08]).sort((a, b) => a[0] - b[0]);
  return JSON.stringify(fx.map(f => f.map(x => Math.round(x * 10) / 10)));
}
let tRecorte;
function sincronizarRecortes(temAtras) {
  const caixa = $("#tela-recorte");
  const tv = $(".tela-video");
  caixa.style.transform = tv.style.transform; caixa.style.transformOrigin = tv.style.transformOrigin;
  if (temAtras) {
    const chave = faixasAtras();
    if (chave !== chaveFaixas) {
      chaveFaixas = chave;
      clearTimeout(tRecorte);
      tRecorte = setTimeout(async () => { await salvar(); api("POST", "/api/recorte-previa"); }, 1500);
    }
  }
  const t = video.currentTime;
  for (const v of caixa.querySelectorAll("video")) {
    const ini = +v.dataset.ini, fim = +v.dataset.fim;
    const dentro = temAtras && t >= ini && t < fim;
    v.style.display = dentro ? "block" : "none";
    if (!dentro) { if (!v.paused) v.pause(); continue; }
    const alvo = t - ini;
    if (!video.paused) { if (v.paused) v.play().catch(() => {}); if (Math.abs(v.currentTime - alvo) > .25) v.currentTime = alvo; }
    else { if (!v.paused) v.pause(); if (Math.abs(v.currentTime - alvo) > .05) v.currentTime = alvo; }
  }
}

/* ============================================================ estilos de cor em .cube (LUT 3D)
   A prévia desenha o vídeo numa tela WebGL com o LUT, a mesma conta do lut3d do FFmpeg.
   As miniaturas aplicam o LUT no quadro capturado, direto no JavaScript. */
const LUTS = {};   // url -> { n, dados: Float32Array }
async function carregarLut(url) {
  if (LUTS[url]) return LUTS[url];
  const txt = await (await fetch(url)).text();
  let n = 33; const nums = [];
  for (const linha of txt.split("\n")) {
    const l = linha.trim();
    if (!l || l.startsWith("#")) continue;
    if (l.startsWith("LUT_3D_SIZE")) { n = parseInt(l.split(/\s+/)[1], 10); continue; }
    if (/^[A-Z_]/.test(l)) continue;
    const p = l.split(/\s+/);
    nums.push(+p[0], +p[1], +p[2]);
  }
  return (LUTS[url] = { n, dados: Float32Array.from(nums) });
}
function aplicarLutPixel(lut, r, g, b) {
  const n = lut.n, d = lut.dados, m = n - 1;
  const fr = r * m, fg = g * m, fb = b * m;
  const r0 = Math.floor(fr), g0 = Math.floor(fg), b0 = Math.floor(fb);
  const r1 = Math.min(r0 + 1, m), g1 = Math.min(g0 + 1, m), b1 = Math.min(b0 + 1, m);
  const tr = fr - r0, tg = fg - g0, tb = fb - b0;
  const at = (ri, gi, bi, c) => d[3 * (ri + gi * n + bi * n * n) + c];
  const out = [0, 0, 0];
  for (let c = 0; c < 3; c++) {
    const c00 = at(r0, g0, b0, c) * (1 - tr) + at(r1, g0, b0, c) * tr;
    const c10 = at(r0, g1, b0, c) * (1 - tr) + at(r1, g1, b0, c) * tr;
    const c01 = at(r0, g0, b1, c) * (1 - tr) + at(r1, g0, b1, c) * tr;
    const c11 = at(r0, g1, b1, c) * (1 - tr) + at(r1, g1, b1, c) * tr;
    out[c] = (c00 * (1 - tg) + c10 * tg) * (1 - tb) + (c01 * (1 - tg) + c11 * tg) * tb;
  }
  return out;
}
const miniLut = {};
async function miniaturaLut(id, url) {
  if (miniLut[id]) return miniLut[id];
  if (!quadroLooksDados) return null;
  const lut = await carregarLut(url);
  const { width: w, height: h, data } = quadroLooksDados;
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const g = c.getContext("2d"); const img = g.createImageData(w, h);
  for (let i = 0; i < data.length; i += 4) {
    const [r, gg, b] = aplicarLutPixel(lut, data[i] / 255, data[i + 1] / 255, data[i + 2] / 255);
    img.data[i] = r * 255; img.data[i + 1] = gg * 255; img.data[i + 2] = b * 255; img.data[i + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  return (miniLut[id] = c.toDataURL("image/jpeg", .85));
}

const GL = { ok: false, url: null };
function iniciarGL() {
  const cv = $("#lut-canvas");
  const gl = cv.getContext("webgl", { premultipliedAlpha: false, alpha: true });
  if (!gl) return false;
  const vs = `attribute vec2 p; attribute vec2 t; varying vec2 uv; void main(){ uv=t; gl_Position=vec4(p,0.,1.); }`;
  const fs = `precision mediump float; uniform sampler2D vid; uniform sampler2D lut; uniform float N; uniform float k; varying vec2 uv;
    vec3 lutc(vec3 c){ float bs=c.b*(N-1.); float b0=floor(bs); float b1=min(b0+1.,N-1.); float f=bs-b0;
      float x=c.r*(N-1.)+.5; float y=(c.g*(N-1.)+.5)/N;
      vec3 a=texture2D(lut, vec2((b0*N+x)/(N*N), y)).rgb; vec3 b=texture2D(lut, vec2((b1*N+x)/(N*N), y)).rgb; return mix(a,b,f); }
    void main(){ vec3 c=texture2D(vid,uv).rgb; gl_FragColor=vec4(mix(c,lutc(c),k),1.); }`;
  const sh = (tipo, src) => { const s = gl.createShader(tipo); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  const pr = gl.createProgram();
  gl.attachShader(pr, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(pr); if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) return false;
  gl.useProgram(pr);
  const tex = () => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
    for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    return t; };
  Object.assign(GL, { gl, pr, cv, tvid: tex(), tlut: tex(), buf: gl.createBuffer(), ok: true });
  gl.uniform1i(gl.getUniformLocation(pr, "vid"), 0); gl.uniform1i(gl.getUniformLocation(pr, "lut"), 1);
  return true;
}
async function prepararLutGL(url) {
  if (!GL.ok && !iniciarGL()) return false;
  if (GL.url === url) return true;
  const lut = await carregarLut(url), n = lut.n, gl = GL.gl;
  const px = new Uint8Array(n * n * n * 3);
  for (let i = 0; i < n * n * n; i++) {
    const r = i % n, g = Math.floor(i / n) % n, b = Math.floor(i / (n * n));
    const o = 3 * (g * n * n + b * n + r);
    px[o] = Math.round(lut.dados[3 * i] * 255); px[o + 1] = Math.round(lut.dados[3 * i + 1] * 255); px[o + 2] = Math.round(lut.dados[3 * i + 2] * 255);
  }
  gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, GL.tlut);
  gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, n * n, n, 0, gl.RGB, gl.UNSIGNED_BYTE, px);
  gl.uniform1f(gl.getUniformLocation(GL.pr, "N"), n);
  GL.url = url;
  return true;
}
let lutPedido = null;
function desenharLutPrevia() {
  const lut = S.plano?.cor?.lut, cv = $("#lut-canvas");
  if (!lut) { cv.style.display = "none"; return; }
  if (GL.url !== lut.url) { if (lutPedido !== lut.url) { lutPedido = lut.url; prepararLutGL(lut.url); } cv.style.display = "none"; return; }
  if (video.readyState < 2) return;
  const gl = GL.gl, dpr = Math.min(2, devicePixelRatio || 1);
  const cw = Math.round(cv.clientWidth * dpr), ch = Math.round(cv.clientHeight * dpr);
  if (cv.width !== cw || cv.height !== ch) { cv.width = cw; cv.height = ch; }
  const vw = video.videoWidth; if (!vw) return;
  const cx = caixaVideo, x0 = cx.x * 2 - 1, x1 = (cx.x + cx.w) * 2 - 1, y0 = 1 - cx.y * 2, y1 = 1 - (cx.y + cx.h) * 2;
  const q = new Float32Array([x0, y1, 0, 1, x1, y1, 1, 1, x0, y0, 0, 0, x1, y0, 1, 0]);
  gl.viewport(0, 0, cw, ch); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
  gl.bindBuffer(gl.ARRAY_BUFFER, GL.buf); gl.bufferData(gl.ARRAY_BUFFER, q, gl.DYNAMIC_DRAW);
  const ap = gl.getAttribLocation(GL.pr, "p"), at = gl.getAttribLocation(GL.pr, "t");
  gl.enableVertexAttribArray(ap); gl.vertexAttribPointer(ap, 2, gl.FLOAT, false, 16, 0);
  gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 16, 8);
  gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, GL.tvid);
  gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
  try { gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, video); } catch (e) { return; }
  gl.uniform1f(gl.getUniformLocation(GL.pr, "k"), lut.intensidade ?? 1);
  gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  cv.style.display = "block";
}

/* ============================================================ abas e eventos */
$$(".aba").forEach(b => b.onclick = () => irPara(b.dataset.aba));
function irPara(aba) {
  S.aba = aba;
  $$(".aba").forEach(x => x.classList.toggle("ativa", x.dataset.aba === aba));
  $$(".conteudo").forEach(x => x.classList.toggle("ativa", x.dataset.conteudo === aba));
  document.body.classList.toggle("camadas-ativa", aba === "camadas");
  if (aba === "exportar") listarExportados();
  if (aba === "camadas") { listarInsertos(); desenharTrilhas(); }
  if (aba === "cortes") setTimeout(desenharOnda, 30);
  scrollTo({ top: 0, behavior: "smooth" });
}
$("#btn-exportar-topo").onclick = () => irPara("exportar");

$("#ritmos").onclick = e => { const r = e.target.dataset.ritmo; if (!r) return; Object.assign(S.proj.ajustes, { ritmo: r }, RITMOS[r]); mudou({ transcricao: true }); };
$("#r-pausa").oninput = e => { Object.assign(S.proj.ajustes, { pausa_max: +e.target.value, ritmo: "personalizado" }); mudou({ transcricao: true }); };
$("#r-folga").oninput = e => { Object.assign(S.proj.ajustes, { folga: +e.target.value, ritmo: "personalizado" }); mudou(); };
$("#c-pausas").onchange = e => { S.proj.ajustes.cortar_pausas = e.target.checked; mudou({ transcricao: true }); };
$("#seguir-texto").checked = S.seguirTexto !== false;
$("#seguir-texto").onchange = e => { S.seguirTexto = e.target.checked; try { localStorage.setItem("seu-editor-seguir-texto", e.target.checked ? "sim" : "nao"); } catch {} };
$("#modos").onclick = e => { const m = e.target.closest(".pilula")?.dataset.modo; if (!m) return; S.modo = m; desenharControles(); desenharTranscricao(); };
$("#cortes-claude").onclick = e => {
  const m = e.target.dataset.desfazer; if (m === undefined) return;
  for (const p of S.proj.palavras) if (p.cortada && p.origem !== "voce" && (p.motivo || "claude") === m) { p.cortada = false; delete p.motivo; p.origem = "voce"; }
  aviso(`os cortes de ${m} voltaram pro vídeo`); mudou({ transcricao: true });
};

$("#g-ativo").onchange = e => { S.proj.gancho.ativo = e.target.checked; mudou(); };
$("#g-texto").oninput = e => { S.proj.gancho.texto = e.target.value; S.proj.gancho.ativo = !!e.target.value.trim(); $("#g-ativo").checked = S.proj.gancho.ativo; mudou(); };
$("#g-dur").oninput = e => { S.proj.gancho.duracao = +e.target.value; mudou(); };
$("#g-pos").oninput = e => { S.proj.gancho.posicao = +e.target.value; mudou(); };
$("#sugestoes").onclick = e => {
  const k = e.target.dataset.k; if (k === undefined) return;
  Object.assign(S.proj.gancho, { texto: S.proj.sugestoes.ganchos[+k], ativo: true });
  $("#g-texto").value = S.proj.gancho.texto;
  video.currentTime = S.plano?.segmentos?.[0]?.ini || 0;
  mudou();
};
$("#l-ativa").onchange = e => { S.proj.legenda.ativa = e.target.checked; mudou(); };
$("#l-pal").oninput = e => { S.proj.legenda.visual.palavras = +e.target.value; mudou(); };
$("#l-pos").oninput = e => { S.proj.legenda.posicao = +e.target.value; mudou(); };
$("#l-ativa-modo").onclick = e => { const v = e.target.dataset.v; if (!v) return; S.proj.legenda.visual.modo_ativa = v; mudou(); };
$("#l-letras").onclick = e => {
  const v = e.target.closest(".pilula")?.dataset.v; if (!v) return;
  const lv = S.proj.legenda.visual;
  lv.caixa_alta = v === "maiusculas"; lv.minusculas = v === "minusculas";
  desenharVisuais(); mudou();
};
$("#l-formato").onclick = e => { const v = e.target.dataset.v; if (!v) return; S.proj.legenda.visual.formato = v; mudou(); };
$("#l-anim").onclick = e => { const v = e.target.dataset.v; if (!v) return; S.proj.legenda.visual.animacao = v; mudou(); };
$("#l-pont").onchange = e => { S.proj.legenda.sem_pontuacao = e.target.checked; mudou(); };
$("#enquadramento").onclick = e => { const v = e.target.dataset.enq; if (!v) return; S.proj.formato.enquadramento = v; mudou(); };
$("#f-volume").onchange = e => { S.proj.formato.volume = e.target.checked; mudou(); };
$("#salvar-marca").onclick = async () => {
  await salvar();
  const r = await api("POST", "/api/marca");
  aviso(r.ok ? "padrão da marca salvo pros próximos vídeos" : "não consegui salvar o padrão");
};
$("#ver-zonas").onchange = e => { $("#zonas").hidden = !e.target.checked; };

/* ============================================================ confirmar alterações pro claude */
async function confirmarAlteracoes() {
  clearTimeout(tSalvar); await salvar();
  const recado = $("#recado").value;
  const r = await api("POST", "/api/confirmar", { recado });
  if (!r.ok) { aviso("não consegui confirmar agora, tente de novo"); return; }
  const msg = $("#confirmado-msg");
  msg.textContent = "alterações confirmadas. agora volte pro chat do claude e escreva \"conferi\" pra ele continuar.";
  msg.hidden = false;
  aviso("confirmado. volte pro chat e diga que conferiu");
}
$("#confirmar").onclick = confirmarAlteracoes;
$("#btn-confirmar-topo").onclick = () => { $$(".aba").find(b => b.dataset.aba === "exportar")?.click(); $("#recado").focus(); };

/* ============================================================ exportar */
async function exportar(previa) {
  await salvar();
  const r = await api("POST", "/api/exportar", { previa });
  if (!r.ok) { aviso(r.dados.erro || "não deu pra exportar agora"); return; }
  $("#progresso").hidden = false; $("#erro").hidden = true;
  $("#progresso-txt").textContent = previa ? "gerando a prévia" : "exportando o vídeo final";
  $("#progresso-barra").style.width = "2%";
}
$("#exp-previa").onclick = () => exportar(true);
$("#exp-final").onclick = () => exportar(false);
$("#exp-capcut").onclick = async () => {
  await salvar();
  const msg = $("#capcut-msg");
  msg.hidden = false; msg.textContent = "montando o projeto do capcut...";
  const r = await api("POST", "/api/capcut", {});
  if (!r.ok) { msg.textContent = r.dados.erro || "não deu pra montar agora"; return; }
  const d = r.dados;
  msg.textContent = (d.capcut_aberto
    ? `pronto: "${d.nome}". feche o capcut e abra de novo pra ele aparecer na lista de projetos.`
    : `pronto: "${d.nome}" já está na lista de projetos do capcut.`);
};

async function listarExportados() {
  const r = await api("GET", "/api/exportados");
  $("#exportados").innerHTML = (r.dados.itens || []).map(it => `
    <div class="exportado">
      <div><div class="nome">${esc(it.nome)}</div>
      <div class="info">${(it.tamanho / 1048576).toFixed(1).replace(".", ",")} MB · ${new Date(it.quando * 1000).toLocaleString("pt-BR")}</div></div>
      <div class="acoes">
        <a class="btn borda pequeno" href="/exportados/${encodeURIComponent(it.nome)}" target="_blank" rel="noopener">assistir</a>
        <button class="btn escuro pequeno" data-caminho="${esc(it.caminho)}">copiar caminho</button>
      </div>
    </div>`).join("");
}
$("#exportados").onclick = async e => {
  const c = e.target.dataset.caminho; if (!c) return;
  try { await navigator.clipboard.writeText(c); aviso("caminho do arquivo copiado"); } catch { aviso(c); }
};

/* ============================================================ estado */
async function vigiar() {
  try {
    const r = await api("GET", "/api/estado");
    const e = r.dados.estado || {};
    const st = $("#status");
    st.classList.remove("trabalhando", "erro");
    let txt = "tudo salvo";
    if (e.tarefa) { st.classList.add("trabalhando"); txt = e.mensagem || "trabalhando"; }
    else if (e.claude?.trabalhando) { st.classList.add("trabalhando"); txt = "claude: " + (e.claude.mensagem || "trabalhando"); }
    else if (e.erro) { st.classList.add("erro"); txt = e.mensagem || "algo deu errado"; }
    else if (S.sujo || S.salvando) txt = "salvando";
    $("#status-txt").textContent = txt;
    S.estadoMsg = e.mensagem;
    const carregando = $("#carregando"); if (carregando && e.mensagem) carregando.textContent = e.mensagem;

    if (e.tarefa === "exportando") {
      $("#progresso").hidden = false;
      $("#progresso-txt").textContent = e.mensagem;
      $("#progresso-barra").style.width = Math.round((e.progresso || 0) * 100) + "%";
    } else if (!$("#progresso").hidden) {
      $("#progresso-barra").style.width = "100%";
      setTimeout(() => { $("#progresso").hidden = true; }, 700);
    }
    if (!e.tarefa && e.erro) { $("#erro").hidden = false; $("#erro").textContent = e.erro; }
    if (e.ultimo_export && e.ultimo_export !== S.ultimoExport && !e.tarefa) {
      if (S.ultimoExport !== null) aviso(e.mensagem === "prévia pronta" ? "prévia pronta" : "vídeo exportado, tá na lista");
      S.ultimoExport = e.ultimo_export;
      listarExportados();
    }
    if (S.ultimoExport === null) S.ultimoExport = e.ultimo_export || "";
    if (e.recorte_chave && e.recorte_chave !== RECORTES.chave) carregarRecortes();
    if (e.insertos_novos && e.atualizado !== S.insertosVistos) { S.insertosVistos = e.atualizado; listarInsertos().then(desenharTrilhaFundo); if (!e.tarefa) aviso(e.mensagem); }
    if (!S.sujo && !S.salvando && !arrasteBarra && !arrasteTela && r.dados.mtime !== S.mtime) await recarregar();
  } catch (err) {
    $("#status-txt").textContent = "sem conexão com o claude code";
    $("#status").classList.add("erro");
  }
  setTimeout(vigiar, 1000);
}

/* ============================================================ início */
(async function iniciar() {
  S.estilos = (await api("GET", "/api/estilos")).dados;
  Motion.configurar(S.estilos);
  const r = await api("GET", "/api/projeto");
  S.proj = r.dados.projeto; S.mtime = r.dados.mtime;
  video.src = "/video"; fundo.src = "/video";
  await document.fonts.ready;
  tudo();
  registrar();
  listarInsertos().then(desenharTrilhaFundo);
  carregarOnda();
  carregarRecortes();
  video.addEventListener("seeked", () => { if (!quadroLooks) { capturarQuadroLooks(); desenharCor(); } }, { once: true });
  setTimeout(() => { video.currentTime = Math.min(2, (S.proj.info?.duracao || 4) / 3); }, 400);
  addEventListener("resize", () => { desenharQuadro(); desenharOnda(); });
  requestAnimationFrame(laco);
  vigiar();
  avisarVersao();
})();

/* aviso de versão nova: some até sair outra versão depois que a pessoa fecha */
async function avisarVersao() {
  const r = await api("GET", "/api/versao"); const v = r.dados;
  if (!r.ok || !v?.nova) return;
  let fechada = null; try { fechada = localStorage.getItem("seu-editor-versao-fechada"); } catch {}
  if (fechada === v.remota) return;
  const f = $("#faixa-versao");
  const itens = (v.novidades || []).flatMap(n => n.itens || []).slice(0, 6);
  f.innerHTML = `<div><b>tem versão nova do seu editor (${esc(v.remota)})</b>. você está na ${esc(v.local)}.
    ${itens.length ? `<ul>${itens.map(i => `<li>${esc(i)}</li>`).join("")}</ul>` : ""}
    pra atualizar, peça numa sessão do claude: <code>${esc(v.comando)}</code> e depois abra uma sessão nova.</div>
    <button class="fechar" title="fechar">×</button>`;
  f.hidden = false;
  f.querySelector(".fechar").onclick = () => { f.hidden = true; try { localStorage.setItem("seu-editor-versao-fechada", v.remota); } catch {} };
}
