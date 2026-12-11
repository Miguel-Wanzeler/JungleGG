// ==================================================================
// SINERGIA ADC + SUPORTE: ranking de duplas da bot lane.
// Fluxo: busca /api/sinergias (com ?adc= na URL já abre filtrado, pra
// dar pra compartilhar o link), desenha o ranking por win rate com
// selo de amostra e preenche o filtro com os ADCs que têm duplas.
// Sem duplas com amostra mínima, mostra o aviso — nunca inventa ranking.
// ==================================================================
const $ = (seletor) => document.querySelector(seletor);
const { escapar: esc, urlImagemSegura } = window.JungleSeguranca;

// 60.4 -> "60,4%" em pt-BR, "60.4%" em inglês
const pct = (v) => (v == null ? "--" : I18N.num(v) + "%");

let adcAtual = new URLSearchParams(location.search).get("adc") || "";
const filtro = $("#filtro-adc");

function seloAmostra(confianca) {
  const chave = { forte: "sinergias.amostraForte", moderada: "sinergias.amostraModerada", baixa: "sinergias.amostraBaixa" }[confianca] || "sinergias.amostraBaixa";
  return `<span class="counter-selo counter-selo--${esc(confianca)}">${esc(I18N.t(chave))}</span>`;
}

function itemDupla(dupla, posicao) {
  const sup = dupla.suporte;
  const adc = dupla.adc;
  return `
    <li class="sinergia-item">
      <span class="sinergia-item__posicao">#${posicao}</span>
      <a class="sinergia-item__dupla" href="campeao.html?id=${encodeURIComponent(sup.id)}&rota=suporte">
        <img src="${esc(urlImagemSegura(sup.icone))}" alt="" width="40" height="40" loading="lazy">
        <span>${esc(sup.nome)}</span>
      </a>
      <span class="sinergia-item__mais" aria-hidden="true">+</span>
      <a class="sinergia-item__dupla" href="campeao.html?id=${encodeURIComponent(adc.id)}">
        <img src="${esc(urlImagemSegura(adc.icone))}" alt="" width="40" height="40" loading="lazy">
        <span>${esc(adc.nome)}</span>
      </a>
      <span class="sinergia-item__win">${esc(pct(dupla.win))}</span>
      <span class="sinergia-item__jogos">${esc(I18N.t("sinergias.emJogos", { n: dupla.jogos.toLocaleString(I18N.locale) }))}</span>
      ${seloAmostra(dupla.confianca)}
    </li>`;
}

async function carregarSinergias() {
  $("#lista-duplas").innerHTML = "";
  $("#sinergias-escolha").hidden = true;
  try {
    const url = "/api/sinergias" + (adcAtual ? "?adc=" + encodeURIComponent(adcAtual) : "");
    const r = await fetch(url);
    if (r.status === 404) throw new Error("nao-encontrado");
    if (!r.ok) throw new Error("status " + r.status);
    const dados = await r.json();
    const opcoes = filtro.querySelectorAll("option:not([value=''])");
    if (!opcoes.length) {
      dados.adcs.forEach((a) => {
        const op = document.createElement("option");
        op.value = a.id;
        op.textContent = a.nome;
        filtro.appendChild(op);
      });
    }
    if (adcAtual) filtro.value = adcAtual;
    $("#lista-duplas").innerHTML = dados.duplas.length
      ? dados.duplas.map((d, i) => itemDupla(d, i + 1)).join("")
      : `<li class="counter-vazio">${esc(I18N.t("sinergias.semDuplas", { n: dados.corte_minimo }))}</li>`;
    $("#sinergias-fonte").textContent = dados.fonte === "sem_dados"
      ? I18N.t("sinergias.semDados", { n: dados.corte_minimo }) : "";
  } catch (erro) {
    console.error("Sinergias:", erro);
    $("#sinergias-fonte").textContent = erro.message === "nao-encontrado"
      ? I18N.t("sinergias.naoEncontrado") : I18N.t("sinergias.erro");
  }
}

filtro.addEventListener("change", () => {
  adcAtual = filtro.value;
  const url = new URL(location.href);
  if (adcAtual) url.searchParams.set("adc", adcAtual);
  else url.searchParams.delete("adc");
  history.replaceState(null, "", url);
  carregarSinergias();
});

document.addEventListener("junglegg:lang", () => carregarSinergias());

carregarSinergias();
