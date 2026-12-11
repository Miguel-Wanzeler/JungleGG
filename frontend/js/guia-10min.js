// ==================================================================
// GUIA "PRIMEIROS 10 MINUTOS" POR CAMPEÃO (checklist)
// Fluxo: lê ?id= da URL (ou a busca), busca /api/guia-10min/<id>?rota=
// e desenha 3 passos marcáveis: clear, itens até 10 min e ordem de
// habilidades. O que é marcado fica salvo SÓ neste navegador
// (localStorage, por campeão e rota) — nada sai daqui.
// Tudo é padrão OBSERVADO nas partidas, não prescrição: cada passo
// mostra a amostra e o aviso fica no topo da página.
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
let campeaoAtual = new URLSearchParams(location.search).get("id") || "";
const linkCampeao = (id) => "campeao.html?id=" + encodeURIComponent(id) + (rota === "suporte" ? "&rota=suporte" : "");

const campo = $("#busca-guia");
const datalist = $("#lista-guia");

function chaveChecklist() {
  return "junglegg-guia-10min-" + campeaoAtual + "-" + rota;
}

function lerMarcados() {
  try {
    const salvo = JSON.parse(localStorage.getItem(chaveChecklist()) || "[]");
    return Array.isArray(salvo) ? salvo : [];
  } catch { return []; }
}

function salvarMarcados(marcados) {
  try { localStorage.setItem(chaveChecklist(), JSON.stringify(marcados)); } catch { /* sem localStorage — segue sem salvar */ }
}

function atualizarProgresso() {
  const caixas = [...document.querySelectorAll("#lista-passos input[type='checkbox']")];
  const marcados = caixas.filter((c) => c.checked).length;
  $("#guia-progresso").textContent = I18N.t("guia.progresso", { n: marcados, total: caixas.length });
}

function passo(id, titulo, fonte, corpoHtml) {
  const marcados = lerMarcados();
  return `
    <li class="guia-passo">
      <label class="guia-passo__cabecalho">
        <input type="checkbox" data-passo="${esc(id)}" ${marcados.includes(id) ? "checked" : ""}>
        <span><strong>${esc(titulo)}</strong> <span class="guia-passo__selo">${esc(I18N.t("guia.observado"))}</span></span>
      </label>
      <p class="guia-passo__fonte">${esc(fonte)}</p>
      <div class="guia-passo__corpo">${corpoHtml}</div>
    </li>`;
}

function corpoClear(clear) {
  if (!clear.length) return `<p class="guia-vazio">${esc(I18N.t("guia.semClear"))}</p>`;
  return `<ol class="guia-clear">${clear.map((c) => `
    <li><img src="${esc(urlImagemSegura(c.imagem))}" alt="" width="36" height="36" loading="lazy">
    <span>${esc(c.nome)}</span><time>${esc(c.tempo)}</time></li>`).join("")}</ol>`;
}

function corpoItens(itens) {
  if (!itens.length) return `<p class="guia-vazio">${esc(I18N.t("guia.semItens"))}</p>`;
  return `<ul class="guia-itens">${itens.map((e) => {
    const item = e.itens[0];
    return `<li><img src="${esc(urlImagemSegura(item.icone))}" alt="${esc(item.nome)}" title="${esc(item.nome)}" width="40" height="40" loading="lazy">
      <span>${esc(item.nome)}</span><span>${esc(pct(e.percentual))} · ${esc(I18N.t("guia.emJogos", { n: e.jogos.toLocaleString(I18N.locale) }))}</span></li>`;
  }).join("")}</ul>`;
}

function corpoHabilidades(ordem, skills) {
  if (!ordem.length) return `<p class="guia-vazio">${esc(I18N.t("guia.semHabilidades"))}</p>`;
  const porTecla = {};
  (skills || []).forEach((s) => { porTecla[s.tecla] = s; });
  return `<ol class="guia-habilidades">${ordem.map((tecla, i) => {
    const skill = porTecla[tecla] || { nome: tecla, icone: "" };
    return `<li><span class="guia-habilidades__nivel">${i + 1}</span>
      <img src="${esc(urlImagemSegura(skill.icone))}" alt="${esc(skill.nome)}" title="${esc(skill.nome)}" width="36" height="36" loading="lazy">
      <span><strong>${esc(tecla)}</strong> ${esc(skill.nome)}</span></li>`;
  }).join("")}</ol>`;
}

function aplicarRota() {
  document.querySelectorAll(".rota-seletor button").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.rota === rota)));
  const sup = rota === "suporte";
  $("#guia-titulo").textContent = I18N.t(sup ? "guia.tituloSuporte" : "guia.titulo");
  $("#guia-subtitulo").textContent = I18N.t(sup ? "guia.subtituloSuporte" : "guia.subtitulo");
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
    if (campeaoAtual) carregarGuia(campeaoAtual);
  }));

async function carregarLista() {
  try {
    const r = await fetch("/api/campeoes?rota=" + rota);
    if (!r.ok) throw new Error("status " + r.status);
    campeoes = await r.json();
    datalist.innerHTML = campeoes.map((c) => `<option value="${esc(c.nome)}">`).join("");
    $("#guia-fonte").textContent = "";
    if (campeaoAtual) {
      const achado = campeoes.find((c) => semAcento(c.nome) === semAcento(campeaoAtual) || semAcento(c.id) === semAcento(campeaoAtual));
      if (achado) { campo.value = achado.nome; carregarGuia(achado.id); }
      else $("#guia-fonte").textContent = I18N.t("guia.naoEncontrado");
    }
  } catch (erro) {
    console.error("Lista de campeões:", erro);
    $("#guia-fonte").textContent = I18N.t("guia.erro");
  }
}

campo.addEventListener("change", () => {
  const texto = campo.value.trim();
  if (!texto) return;
  const achado = campeoes.find((c) => semAcento(c.nome) === semAcento(texto) || semAcento(c.id) === semAcento(texto));
  if (!achado) { $("#guia-fonte").textContent = I18N.t("guia.naoEncontrado"); return; }
  campeaoAtual = achado.id;
  const url = new URL(location.href);
  url.searchParams.set("id", achado.id);
  history.replaceState(null, "", url);
  carregarGuia(achado.id);
});

async function carregarGuia(id) {
  $("#guia-escolha").hidden = true;
  $("#lista-passos").innerHTML = "";
  try {
    const r = await fetch("/api/guia-10min/" + encodeURIComponent(id) + "?rota=" + rota);
    if (r.status === 404) throw new Error("nao-encontrado");
    if (!r.ok) throw new Error("status " + r.status);
    const dados = await r.json();
    $("#secao-guia").hidden = false;
    $("#guia-campeao-titulo").textContent = dados.nome;
    $("#guia-ver-campeao").href = linkCampeao(dados.id);
    $("#guia-fonte").textContent = I18N.t("guia.ate10") + " · " + pct(dados.win) +
      " · " + I18N.t("guia.emJogos", { n: dados.jogos.toLocaleString(I18N.locale) });
    const passos = [];
    if (rota === "selva") {
      passos.push(passo("clear", I18N.t("guia.passoClear"), I18N.t("guia.clearEstimado"), corpoClear(dados.clear)));
      passos.push(passo("itens", I18N.t("guia.passoItens"),
        I18N.t("guia.itensFonte", { n: dados.amostra_itens_10_min.toLocaleString(I18N.locale) }),
        corpoItens(dados.itens_10_min)));
    }
    passos.push(passo("habilidades", I18N.t("guia.passoHabilidades"),
      I18N.t("guia.habilidadesFonte", { n: dados.amostra_habilidades.toLocaleString(I18N.locale), m: dados.ordem_habilidades.length }),
      corpoHabilidades(dados.ordem_habilidades, dados.skills)));
    $("#lista-passos").innerHTML = passos.join("");
    document.querySelectorAll("#lista-passos input[type='checkbox']").forEach((caixa) =>
      caixa.addEventListener("change", () => {
        const marcados = [...document.querySelectorAll("#lista-passos input[type='checkbox']:checked")]
          .map((c) => c.getAttribute("data-passo"));
        salvarMarcados(marcados);
        atualizarProgresso();
      }));
    atualizarProgresso();
  } catch (erro) {
    console.error("Guia:", erro);
    $("#guia-fonte").textContent = erro.message === "nao-encontrado"
      ? I18N.t("guia.naoEncontrado") : I18N.t("guia.erro");
  }
}

document.addEventListener("junglegg:lang", () => {
  aplicarRota();
  if (campeaoAtual) carregarGuia(campeaoAtual);
});

aplicarRota();
carregarLista();
