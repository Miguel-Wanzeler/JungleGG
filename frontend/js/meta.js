// ==================================================================
// META DA SEMANA — top picks, bans e win rate por rota (Jungle | Suporte)
// Fluxo: lê ?rota= da URL (padrão selva), busca /api/meta?rota=...,
// desenha as 3 listas e troca de rota sem recarregar a página.
// ==================================================================
const $ = (seletor) => document.querySelector(seletor);

// 60.4 -> "60,4%" em pt-BR, "60.4%" em inglês
const pct = (v) => (v == null ? "--" : I18N.num(v) + "%");

// Protege o HTML: nomes vindos da API nunca podem virar código
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// Rota atual (selva é o padrão; suporte vem de ?rota=suporte)
let rota = new URLSearchParams(location.search).get("rota") === "suporte" ? "suporte" : "selva";
const linkCampeao = (id) => "campeao.html?id=" + encodeURIComponent(id) + (rota === "suporte" ? "&rota=suporte" : "");

function itemMeta(campeao, posicao, metrica, rotulo) {
  const bom = metrica === "win" && campeao.win != null && campeao.win >= 50;
  const ruim = metrica === "win" && campeao.win != null && campeao.win < 50;
  const valor = metrica === "win" ? pct(campeao.win) : metrica === "ban" ? pct(campeao.ban) : pct(campeao.pick);
  return `
    <li class="meta-item">
      <span class="meta-item__posicao">${esc(I18N.t("meta.posicao", { n: posicao }))}</span>
      <a class="meta-item__campeao" href="${linkCampeao(campeao.id)}">
        <img src="${esc(campeao.icone)}" alt="" width="40" height="40" loading="lazy">
        <span>${esc(campeao.nome)}</span>
      </a>
      <span class="meta-item__valor ${bom ? "bom" : ruim ? "ruim" : ""}">${esc(valor)}</span>
      <span class="meta-item__jogos">${esc(I18N.t("meta.jogos", { n: campeao.jogos.toLocaleString(I18N.locale) }))}</span>
      <span class="meta-item__rotulo">${esc(rotulo)}</span>
    </li>`;
}

function desenharLista(id, lista, metrica, rotulo) {
  const el = $(id);
  el.innerHTML = lista.length
    ? lista.map((c, i) => itemMeta(c, i + 1, metrica, rotulo)).join("")
    : `<li class="meta-vazio">${I18N.t("meta.semDados")}</li>`;
}

function aplicarRota() {
  document.querySelectorAll(".rota-seletor button").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.rota === rota)));
  const sup = rota === "suporte";
  $("#meta-titulo").textContent = I18N.t(sup ? "meta.tituloSuporte" : "meta.titulo");
  $("#meta-subtitulo").textContent = I18N.t(sup ? "meta.subtituloSuporte" : "meta.subtitulo");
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
    carregarMeta();
  }));

async function carregarMeta() {
  const fonte = $("#meta-fonte");
  fonte.textContent = I18N.t("meta.carregando");
  ["#lista-picks", "#lista-bans", "#lista-wins"].forEach((id) => { $(id).innerHTML = ""; });
  try {
    const r = await fetch("/api/meta?rota=" + rota);
    if (!r.ok) throw new Error("status " + r.status);
    const dados = await r.json();
    fonte.textContent = dados.atualizado
      ? I18N.t("meta.fonte", {
          partidas: dados.partidas.toLocaleString(I18N.locale),
          v: String(dados.versao || "").split(".").slice(0, 2).join("."),
          data: I18N.dataStr(dados.atualizado),
        })
      : I18N.t("meta.fonteSemData", {
          partidas: dados.partidas.toLocaleString(I18N.locale),
          v: String(dados.versao || "").split(".").slice(0, 2).join("."),
        });
    desenharLista("#lista-picks", dados.picks || [], "pick", I18N.t("cat.pick"));
    desenharLista("#lista-bans", dados.bans || [], "ban", I18N.t("cat.ban"));
    desenharLista("#lista-wins", dados.wins || [], "win", I18N.t("cat.win"));
  } catch (erro) {
    console.error("Meta:", erro);
    fonte.textContent = I18N.t("meta.erro");
    ["#lista-picks", "#lista-bans", "#lista-wins"].forEach((id) => {
      $(id).innerHTML = `<li class="meta-vazio"><button type="button" class="meta-tentar">${I18N.t("meta.tentar")}</button></li>`;
    });
    document.querySelectorAll(".meta-tentar").forEach((botao) =>
      botao.addEventListener("click", carregarMeta));
  }
}

document.addEventListener("junglegg:lang", () => {
  aplicarRota();
  carregarMeta();
});

aplicarRota();
carregarMeta();
