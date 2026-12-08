const $ = (seletor) => document.querySelector(seletor);

const escapar = (valor) => String(valor ?? "").replace(/[&<>"']/g, (caractere) => ({
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
}[caractere]));

const percentual = (valor) => valor == null
  ? "--"
  : I18N.num(valor) + "%";

const splashArt = (id) =>
  `https://ddragon.leagueoflegends.com/cdn/img/champion/splash/${encodeURIComponent(id)}_0.jpg`;

const semAcentos = (texto) => texto
  .normalize("NFD")
  .replace(/[\u0300-\u036f]/g, "")
  .toLocaleLowerCase("pt-BR");

let campeoes = [];
let rota = new URLSearchParams(location.search).get("rota") === "suporte" ? "suporte" : "selva";
const linkCampeao = (id) => "campeao.html?id=" + encodeURIComponent(id) + (rota === "suporte" ? "&rota=suporte" : "");
const grade = $("#grade-campeoes");
const busca = $("#busca-campeao");
const filtroClasse = $("#filtro-classe");
const filtroComDados = $("#filtro-com-dados");
const ordenar = $("#ordenar-campeoes");

function desenharDestaques() {
  const destaques = [...campeoes]
    .filter((campeao) => campeao.jogos >= 30 && campeao.win != null)
    .sort((a, b) => b.pick - a.pick || a.nome.localeCompare(b.nome, "pt-BR"))
    .slice(0, 3);

  $("#grade-destaques").innerHTML = destaques.map((campeao, indice) => {
    const nome = escapar(campeao.nome);
    const arte = escapar(splashArt(campeao.id));
    const classes = escapar(
      campeao.classes.map((classe_) => I18N.classe(classe_)).join(" · "),
    );
    const winClass = campeao.win >= 50 ? "bom" : "ruim";
    return `
      <a class="destaque-campeao" href="${linkCampeao(campeao.id)}">
        <img class="destaque-campeao__splash" src="${arte}" alt="" aria-hidden="true" loading="lazy" decoding="async">
        <div class="destaque-campeao__topo">
          <span class="destaque-campeao__posicao">0${indice + 1}</span>
          <span class="destaque-campeao__tag">${I18N.t("cat.tagMais")}</span>
        </div>
        <div class="destaque-campeao__identidade">
          <img src="${escapar(campeao.icone)}" alt="" width="68" height="68" loading="lazy">
          <div>
            <h3>${nome}</h3>
            <span>${classes}</span>
          </div>
        </div>
        <div class="destaque-campeao__win">
          <span>${I18N.t("cat.win")}</span>
          <strong class="${winClass}">${percentual(campeao.win)}</strong>
        </div>
        <div class="barra"><i class="${winClass}" style="--v:${Math.min(campeao.win, 100)}%"></i></div>
        <div class="destaque-campeao__rodape">
          <span>${I18N.t("cat.pick")} <strong>${percentual(campeao.pick)}</strong></span>
          <span>${I18N.t("cat.ban")} <strong>${percentual(campeao.ban)}</strong></span>
          <span>${I18N.t("cat.partidas", { n: campeao.jogos })}</span>
        </div>
      </a>`;
  }).join("");
}

function desenharCampeoes() {
  const termo = semAcentos(busca.value.trim());
  const classe = filtroClasse.value;
  const ordem = ordenar.value;
  const soComDados = filtroComDados.checked;

  const filtrados = campeoes
    .filter((campeao) => {
      const combinaNome = !termo
        || semAcentos(`${campeao.nome} ${campeao.id}`).includes(termo);
      const combinaClasse = !classe || campeao.classes.includes(classe);
      const temDados = !soComDados || (campeao.jogos >= 30 && campeao.win != null);
      return combinaNome && combinaClasse && temDados;
    })
    .sort((a, b) => {
      if (ordem === "nome") return a.nome.localeCompare(b.nome, "pt-BR");
      const valorA = a[ordem] == null ? Number.NEGATIVE_INFINITY : a[ordem];
      const valorB = b[ordem] == null ? Number.NEGATIVE_INFINITY : b[ordem];
      return valorB - valorA || a.nome.localeCompare(b.nome, "pt-BR");
    });

  $("#contagem-campeoes").textContent = filtrados.length === 1
    ? I18N.t("cat.contagem1", { n: filtrados.length })
    : I18N.t("cat.contagemN", { n: filtrados.length });

  if (!filtrados.length) {
    grade.innerHTML = `<p class="erro-lista">${I18N.t("cat.nenhum")}</p>`;
    return;
  }

  grade.innerHTML = filtrados.map((campeao) => {
    const nome = escapar(campeao.nome);
    const arte = escapar(splashArt(campeao.id));
    const classes = campeao.classes.map((classe_) => I18N.classe(classe_));
    const classesTexto = escapar(classes.join(" · "));
    const href = linkCampeao(campeao.id);
    const temAmostra = campeao.jogos >= 30 && campeao.win != null;
    const winClass = temAmostra
      ? campeao.win >= 50 ? "bom" : "ruim"
      : "";
    const notaAmostra = temAmostra
      ? I18N.t("cat.amostra", { jogos: campeao.jogos, confrontos: campeao.confrontos })
      : `${I18N.t("cat.amostraPequena")} · ${campeao.jogos === 1 ? I18N.t("cat.partida", { n: campeao.jogos }) : I18N.t("cat.partidas", { n: campeao.jogos })}`;

    return `
      <a class="card card-campeao" href="${href}" data-id="${escapar(campeao.id)}">
        <img class="card__fundo card-campeao__splash" src="${arte}" alt="" aria-hidden="true" loading="lazy" decoding="async">
        <div class="card__topo">
          <img class="card__icone" src="${escapar(campeao.icone)}" alt="" width="56" height="56" loading="lazy">
          <div>
            <h3>${nome}</h3>
            <span class="card__classe">${classesTexto}</span>
          </div>
        </div>
        <div class="card-campeao__wr">
          <span>${I18N.t("cat.win")}</span>
          <strong class="${winClass}">${percentual(temAmostra ? campeao.win : null)}</strong>
        </div>
        <div class="barra"><i class="${winClass}" style="--v:${temAmostra ? Math.min(campeao.win, 100) : 0}%"></i></div>
        <div class="card-campeao__metricas">
          <span class="card-campeao__metrica">${I18N.t("cat.pick")} <strong>${percentual(campeao.pick)}</strong></span>
          <span class="card-campeao__metrica">${I18N.t("cat.ban")} <strong>${percentual(campeao.ban)}</strong></span>
          <span class="card-campeao__metrica">${I18N.t("cat.builds")} <strong>${campeao.amostra_build}</strong></span>
          <span class="card-campeao__metrica">${I18N.t("cat.runas")} <strong>${campeao.amostra_runas}</strong></span>
        </div>
        <span class="card-campeao__meta ${temAmostra ? "" : "card-campeao__meta--pendente"}">${notaAmostra}</span>
      </a>`;
  }).join("");

  requestAnimationFrame(() => {
    grade.classList.add("pronto");
    $("#grade-destaques").classList.add("pronto");
  });
}

async function carregarCampeoes() {
  grade.innerHTML = '<div class="card card--esqueleto" aria-hidden="true"></div>'.repeat(6);
  try {
    const [respostaCampeoes, respostaDestaques] = await Promise.all([
      fetch("/api/campeoes?rota=" + rota),
      fetch("/api/destaques?rota=" + rota),
    ]);
    if (!respostaCampeoes.ok) throw new Error(`Lista de campeões: HTTP ${respostaCampeoes.status}`);
    if (!respostaDestaques.ok) throw new Error(`Estatísticas: HTTP ${respostaDestaques.status}`);

    campeoes = await respostaCampeoes.json();
    const destaques = await respostaDestaques.json();
    const comWinRate = campeoes.filter((campeao) => campeao.win != null).length;
    const atualizado = destaques.atualizado
      ? I18N.dataHoraStr(destaques.atualizado)
      : I18N.t("cat.semAtualizacao");
    const patch = destaques.versao
      ? I18N.t("cat.patch", { v: destaques.versao.split(".").slice(0, 2).join(".") })
      : "";
    $("#fonte-campeoes").textContent = destaques.exemplo
      ? I18N.t("cat.fonteExemplo", { n: campeoes.length }) + patch
      : I18N.t("cat.fonte", { partidas: destaques.partidas.toLocaleString(I18N.locale), n: comWinRate, data: atualizado, patch });
    desenharDestaques();
    desenharCampeoes();
  } catch (erro) {
    console.error("Não foi possível carregar o catálogo:", erro);
    grade.innerHTML = `
      <div class="erro-lista">
        <p>${I18N.t("cat.erro")}</p>
        <button type="button" id="tentar-novamente">${I18N.t("cat.tentar")}</button>
      </div>`;
    $("#tentar-novamente").addEventListener("click", carregarCampeoes);
  }
}

busca.addEventListener("input", desenharCampeoes);
filtroClasse.addEventListener("change", desenharCampeoes);
filtroComDados.addEventListener("change", desenharCampeoes);
ordenar.addEventListener("change", desenharCampeoes);

// Troca de idioma: recarrega o catálogo e redesenha tudo no novo idioma,
// sem recarregar a página.
// Seletor Selva | Suporte: troca textos, URL, navbar e dados
function aplicarRota() {
  document.querySelectorAll(".rota-seletor button").forEach((b) =>
    b.setAttribute("aria-pressed", b.dataset.rota === rota));
  const sup = rota === "suporte";
  $("#dir-titulo").textContent = I18N.t(sup ? "dir.tituloSuporte" : "dir.titulo");
  $("#dir-subtitulo").textContent = I18N.t(sup ? "dir.subtituloSuporte" : "dir.subtitulo");
  $("#dir-encontre").textContent = I18N.t(sup ? "dir.encontreSuporte" : "dir.encontre");
  $("#titulo-lista").textContent = I18N.t(sup ? "dir.todosTituloSuporte" : "dir.todosTitulo");
  document.querySelectorAll(".navbar__links a").forEach((a) => {
    const ehSuporte = a.getAttribute("href") === "campeoes.html?rota=suporte";
    const ehCampeoes = a.getAttribute("href") === "campeoes.html";
    if (ehSuporte || ehCampeoes) {
      if ((sup && ehSuporte) || (!sup && ehCampeoes)) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    }
  });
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
    carregarCampeoes();
  }));
aplicarRota();

document.addEventListener("junglegg:lang", () => { aplicarRota(); carregarCampeoes(); });

carregarCampeoes();
