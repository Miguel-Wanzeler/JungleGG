// ==================================================================
// COMPARADOR "QUAL JUNGLER COUNTERA X?"
// Fluxo: carrega a lista de campeões pra busca (?alvo= na URL já abre
// um alvo direto, pra dar pra compartilhar o link), busca
// /api/counter?alvo=...&rota=... e desenha quem countera o alvo (com
// build e runas do counter) e os piores matchups do alvo.
// ==================================================================
const $ = (seletor) => document.querySelector(seletor);
const { escapar: esc, urlImagemSegura } = window.JungleSeguranca;

// 60.4 -> "60,4%" em pt-BR, "60.4%" em inglês
const pct = (v) => (v == null ? "--" : I18N.num(v) + "%");

// Tira acentos e maiúsculas pra a busca achar "Cho'Gath" digitando "chogath"
const semAcento = (t) => String(t ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

// Rota atual (selva é o padrão; suporte vem de ?rota=suporte)
let rota = new URLSearchParams(location.search).get("rota") === "suporte" ? "suporte" : "selva";
let campeoes = [];
let alvoAtual = new URLSearchParams(location.search).get("alvo") || "";
const linkCampeao = (id) => "campeao.html?id=" + encodeURIComponent(id) + (rota === "suporte" ? "&rota=suporte" : "");

const campo = $("#busca-alvo");
const datalist = $("#lista-alvos");

function seloAmostra(confianca) {
  const chave = { forte: "counter.amostraForte", moderada: "counter.amostraModerada", baixa: "counter.amostraBaixa" }[confianca] || "counter.amostraBaixa";
  return `<span class="counter-selo counter-selo--${esc(confianca)}">${esc(I18N.t(chave))}</span>`;
}

function iconesItens(itens) {
  return (itens || []).map((item) =>
    `<img src="${esc(urlImagemSegura(item.icone))}" alt="${esc(item.nome)}" title="${esc(item.nome)}" width="36" height="36" loading="lazy">`).join("");
}

function iconesRunas(runas) {
  return (runas || []).map((runa) =>
    `<img src="${esc(urlImagemSegura(runa.icone))}" alt="${esc(runa.nome)}" title="${esc(runa.nome)}" width="32" height="32" loading="lazy">`).join("");
}

function itemCounter(counter, posicao, alvoNome) {
  return `
    <li class="counter-item">
      <span class="counter-item__posicao">#${posicao}</span>
      <a class="counter-item__campeao" href="${linkCampeao(counter.id)}">
        <img src="${esc(urlImagemSegura(counter.icone))}" alt="" width="40" height="40" loading="lazy">
        <span>${esc(counter.nome)}</span>
      </a>
      <span class="counter-item__win">${esc(I18N.t("counter.winContra", { win: pct(counter.win), nome: alvoNome }))}</span>
      <span class="counter-item__jogos">${esc(I18N.t("counter.emJogos", { n: counter.jogos.toLocaleString(I18N.locale) }))}</span>
      ${seloAmostra(counter.confianca)}
      <div class="counter-item__kit">
        <div><strong>${esc(I18N.t("counter.buildDoCounter"))}</strong><div class="counter-kit">${counter.build && counter.build.length ? iconesItens(counter.build) : esc(I18N.t("counter.semBuild"))}</div></div>
        <div><strong>${esc(I18N.t("counter.runasDoCounter"))}</strong><div class="counter-kit">${counter.runas && counter.runas.length ? iconesRunas(counter.runas) : esc(I18N.t("counter.semRunas"))}</div></div>
        <a class="counter-item__guia" href="${linkCampeao(counter.id)}">${esc(I18N.t("counter.verGuia"))}</a>
      </div>
    </li>`;
}

function itemPior(matchup, posicao) {
  return `
    <li class="counter-item">
      <span class="counter-item__posicao">#${posicao}</span>
      <a class="counter-item__campeao" href="${linkCampeao(matchup.id)}">
        <img src="${esc(urlImagemSegura(matchup.icone))}" alt="" width="40" height="40" loading="lazy">
        <span>${esc(matchup.nome)}</span>
      </a>
      <span class="counter-item__win">${esc(pct(matchup.win))}</span>
      <span class="counter-item__jogos">${esc(I18N.t("counter.emJogos", { n: matchup.jogos.toLocaleString(I18N.locale) }))}</span>
      ${seloAmostra(matchup.confianca)}
    </li>`;
}

function aplicarRota() {
  document.querySelectorAll(".rota-seletor button").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.rota === rota)));
  const sup = rota === "suporte";
  $("#counter-titulo").textContent = I18N.t(sup ? "counter.tituloSuporte" : "counter.titulo");
  $("#counter-subtitulo").textContent = I18N.t(sup ? "counter.subtituloSuporte" : "counter.subtitulo");
}
document.querySelectorAll(".rota-seletor button").forEach((b) =>
  b.addEventListener("click", () => {
    if (b.dataset.rota === rota) return;
    rota = b.dataset.rota;
    const url = new URL(location.href);
    if (rota === "suporte") url.searchParams.set("rota", "suporte");
    else url.searchParams.delete("rota");
    history.replaceState(null, "", url);
    aplicarRota();
    if (alvoAtual) carregarCounter(alvoAtual);
  }));

async function carregarLista() {
  try {
    const r = await fetch("/api/campeoes?rota=" + rota);
    if (!r.ok) throw new Error("status " + r.status);
    campeoes = await r.json();
    datalist.innerHTML = campeoes.map((c) => `<option value="${esc(c.nome)}">`).join("");
    $("#counter-fonte").textContent = "";
    if (alvoAtual) {
      const achado = campeoes.find((c) => semAcento(c.nome) === semAcento(alvoAtual) || semAcento(c.id) === semAcento(alvoAtual));
      if (achado) { campo.value = achado.nome; carregarCounter(achado.id); }
      else $("#counter-fonte").textContent = I18N.t("counter.naoEncontrado");
    }
  } catch (erro) {
    console.error("Lista de campeões:", erro);
    $("#counter-fonte").textContent = I18N.t("counter.erro");
  }
}

campo.addEventListener("change", () => {
  const texto = campo.value.trim();
  if (!texto) return;
  const achado = campeoes.find((c) => semAcento(c.nome) === semAcento(texto) || semAcento(c.id) === semAcento(texto));
  if (!achado) { $("#counter-fonte").textContent = I18N.t("counter.naoEncontrado"); return; }
  alvoAtual = achado.id;
  const url = new URL(location.href);
  url.searchParams.set("alvo", achado.id);
  history.replaceState(null, "", url);
  carregarCounter(achado.id);
});

async function carregarCounter(idAlvo) {
  $("#counter-escolha").hidden = true;
  $("#lista-counters").innerHTML = "";
  $("#lista-piores").innerHTML = "";
  try {
    const r = await fetch("/api/counter?alvo=" + encodeURIComponent(idAlvo) + "&rota=" + rota);
    if (r.status === 404) throw new Error("nao-encontrado");
    if (!r.ok) throw new Error("status " + r.status);
    const dados = await r.json();
    const alvo = dados.alvo;
    $("#secao-alvo").hidden = false;
    $("#counter-alvo-titulo").textContent = I18N.t("counter.contra", { nome: alvo.nome });
    $("#counter-quem-titulo").textContent = I18N.t("counter.quemCountera", { nome: alvo.nome });
    $("#counter-piores-titulo").textContent = I18N.t("counter.piores", { nome: alvo.nome });
    $("#alvo-card").innerHTML = `
      <a class="counter-alvo__link" href="${linkCampeao(alvo.id)}">
        <img src="${esc(urlImagemSegura(alvo.icone))}" alt="" width="56" height="56">
        <span><strong>${esc(alvo.nome)}</strong> · ${esc(pct(alvo.win))} · ${esc(I18N.t("counter.emJogos", { n: alvo.jogos.toLocaleString(I18N.locale) }))}</span>
      </a>`;
    $("#lista-counters").innerHTML = dados.counters.length
      ? dados.counters.map((c, i) => itemCounter(c, i + 1, alvo.nome)).join("")
      : `<li class="counter-vazio">${esc(I18N.t("counter.semCounters", { n: dados.corte_confronto }))}</li>`;
    $("#lista-piores").innerHTML = dados.piores.length
      ? dados.piores.map((c, i) => itemPior(c, i + 1)).join("")
      : `<li class="counter-vazio">${esc(I18N.t("counter.semPiores", { n: dados.corte_confronto }))}</li>`;
    $("#counter-fonte").textContent = dados.fonte === "sem_dados"
      ? I18N.t("counter.semDados", { n: dados.corte_confronto }) : "";
  } catch (erro) {
    console.error("Counter:", erro);
    $("#counter-fonte").textContent = erro.message === "nao-encontrado"
      ? I18N.t("counter.naoEncontrado") : I18N.t("counter.erro");
  }
}

document.addEventListener("junglegg:lang", () => {
  aplicarRota();
  if (alvoAtual) carregarCounter(alvoAtual);
});

aplicarRota();
carregarLista();
