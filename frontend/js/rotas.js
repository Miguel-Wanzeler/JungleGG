const $ = (seletor) => document.querySelector(seletor);

// Coordenadas em % da imagem quadrada do mapa (map11.png, Data Dragon).
// Medidas nas clareiras da selva: Red [30, 70] fica no sudoeste, Blue [30, 36]
// e Gromp [31, 22] no noroeste — as antigas [39, 41] e [38, 29] estavam
// deslocadas para o leste, por isso os marcadores 5 e 6 caíam fora do acampamento.
// Posicoes dos campos no mapa quadrado (map11.png), em % da imagem.
// Fonte: coordenadas reais do mapa do jogo (0 a 15000, origem embaixo-esquerda):
// Gromp (2100, 8400), Blue (3800, 7800), Lobos (5200, 6500),
// Raptores (6800, 5300), Red (7900, 4100), Krugs (8500, 2700).
// Conversao: x% = x / 150 ; y% = 100 - y / 150 (a imagem tem a origem no topo).
// As coordenadas do PR #2 estavam erradas: seguiam a diagonal do rio, por isso
// os marcadores apareciam sobre o rio em vez de nas clareiras da selva azul.
// Estas foram conferidas desenhando os marcadores sobre o map11.png.
const POSICOES_ACAMPAMENTOS = {
  Red: [53, 73],
  Krugs: [57, 82],
  Raptores: [45, 65],
  Lobos: [35, 57],
  Blue: [25, 48],
  Gromp: [14, 44],
};

const escapar = (valor) => String(valor ?? "").replace(/[&<>"']/g, (caractere) => ({
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
}[caractere]));

const semAcentos = (texto) => texto
  .normalize("NFD")
  .replace(/[\u0300-\u036f]/g, "")
  .toLocaleLowerCase("pt-BR");

let campeoes = [];
let resultados = [];
let requisicaoAtual = 0;
let requisicaoRotasPopulares = 0;
let ladoSelecionado = "blue";
let imagemMapa = "";
let passosAtuais = [];
let rotasPopulares = [];
let carregandoRotasPopulares = false;
const campoBusca = $("#busca-rota");
const listaResultados = $("#resultados-rota");
const cacheRotas = new Map();

function fecharResultados() {
  listaResultados.hidden = true;
  campoBusca.setAttribute("aria-expanded", "false");
}

function desenharResultados() {
  const termo = semAcentos(campoBusca.value.trim());
  if (!termo) {
    fecharResultados();
    resultados = [];
    return;
  }

  resultados = campeoes
    .filter((campeao) => semAcentos(`${campeao.nome} ${campeao.id}`).includes(termo))
    .slice(0, 7);

  listaResultados.innerHTML = resultados.length
    ? resultados.map((campeao, indice) => `
      <button class="resultado-rota" type="button" role="option"
              aria-selected="false" data-indice="${indice}" data-id="${escapar(campeao.id)}">
        <img src="${escapar(campeao.icone)}" alt="" width="38" height="38">
        <span class="resultado-rota__texto">
          <strong>${escapar(campeao.nome)}</strong>
          <small>${escapar(campeao.classes.map((classe) => I18N.classe(classe)).join(" · "))}</small>
        </span>
      </button>`).join("")
    : `<p class="erro-lista">${I18N.t("rj.nenhum")}</p>`;
  listaResultados.hidden = false;
  campoBusca.setAttribute("aria-expanded", "true");
}

async function obterDadosCampeao(id) {
  const emCache = cacheRotas.get(id);
  if (emCache) return emCache;

  const resposta = await fetch(`/api/campeao/${encodeURIComponent(id)}`);
  if (!resposta.ok) throw new Error(`Detalhes de ${id}: HTTP ${resposta.status}`);
  const campeao = await resposta.json();
  cacheRotas.set(id, campeao);
  return campeao;
}

async function obterImagemMapa(id) {
  if (imagemMapa) return imagemMapa;
  const resposta = await fetch(`/api/campeao/${encodeURIComponent(id)}/mapa`);
  if (!resposta.ok) throw new Error(`Mapa de Summoner's Rift: HTTP ${resposta.status}`);
  const dados = await resposta.json();
  if (!dados.imagem) throw new Error("A API não retornou a imagem do mapa.");
  imagemMapa = dados.imagem;
  return imagemMapa;
}

const ORDEM_LADO_AZUL = ["Red", "Krugs", "Raptores", "Lobos", "Blue", "Gromp"];
const ORDEM_LADO_VERMELHO = ["Blue", "Gromp", "Lobos", "Raptores", "Red", "Krugs"];

function ordenarPassosPorLado(passos) {
  if (ladoSelecionado !== "red") return passos;
  // No lado vermelho começa-se pelo outro buff: quem começa no Red no azul,
  // começa no Blue no vermelho (e vice-versa, caso do Wukong/Nidalee).
  const ordemVermelha = passos[0]?.nome === "Blue" ? ORDEM_LADO_AZUL : ORDEM_LADO_VERMELHO;
  const tempos = passos.map((passo) => passo.tempo);
  return [...passos]
    .sort((a, b) => ordemVermelha.indexOf(a.nome) - ordemVermelha.indexOf(b.nome))
    .map((passo, indice) => ({
      ...passo,
      tempo: tempos[indice],
    }));
}

function obterCoordenadas(passos) {
  return ordenarPassosPorLado(passos).map((passo, indice) => {
    const [xOriginal, yOriginal] = POSICOES_ACAMPAMENTOS[passo.nome] || [50, 50];
    const x = ladoSelecionado === "red" ? 100 - xOriginal : xOriginal;
    const y = ladoSelecionado === "red" ? 100 - yOriginal : yOriginal;
    return { x, y, indice, passo };
  });
}

function desenharMapa(passos) {
  const pontos = obterCoordenadas(passos);
  $("#rota-caminho").setAttribute(
    "points",
    pontos.map(({ x, y }) => `${x},${y}`).join(" "),
  );
  $("#rota-marcadores").innerHTML = pontos.map(({ x, y, indice, passo }) => `
    <span class="rota-mapa__marcador"
          style="left:${x}%;top:${y}%"
          title="${indice + 1}. ${escapar(I18N.nomeAcampamentoReal(passo.nome))} — ${escapar(passo.tempo)}"
          aria-label="${indice + 1}. ${escapar(I18N.nomeAcampamentoReal(passo.nome))}, ${escapar(passo.tempo)}">
      ${indice + 1}
    </span>`).join("");
  $("#rota-lado-mapa").textContent =
    ladoSelecionado === "blue" ? I18N.t("rj.ladoAzul") : I18N.t("rj.ladoVermelho");
  $("#rota-card").dataset.lado = ladoSelecionado;
}

function desenharPassos(passos) {
  $("#rota-passos").innerHTML = ordenarPassosPorLado(passos).map((passo, indice) => `
    <article class="rota-passo">
      <span class="rota-passo__numero">${indice + 1}</span>
      <img src="${escapar(passo.imagem)}" alt="" loading="lazy">
      <strong>${escapar(I18N.nomeAcampamentoReal(passo.nome))}</strong>
      <small>${escapar(passo.tempo)}</small>
    </article>`).join("");
}

function desenharItensCampeao(campeao) {
  const patchs = campeao.itens_10_min || [];

  if (!patchs.length) {
    $("#rota-build").innerHTML =
      `<p class="estado-rota">${I18N.t("rj.patchSemAmostra")}</p>`;
    return;
  }

  $("#rota-build").innerHTML = `
    <div class="rota-build__etiqueta">${I18N.t("rj.ate10")}</div>
    <div class="rota-build__itens">
      ${patchs.map((patch) => {
        const item = patch.itens[0];
        return `
        <div class="rota-build__item ${patch === patchs[0] ? "rota-build__item--mais-usado" : ""}" title="${escapar(item.nome)}">
          <img src="${escapar(item.icone)}" alt="${escapar(item.nome)}" width="44" height="44" loading="lazy">
          <span>${escapar(item.nome)}</span>
          <small>${patch.percentual == null ? patch.jogos : I18N.num(patch.percentual) + "%"} · ${patch.jogos === 1 ? I18N.t("rj.partida", { n: patch.jogos }) : I18N.t("rj.partidas", { n: patch.jogos })}</small>
        </div>`;
      }).join("")}
    </div>`;
}

function desenharRotasPopulares() {
  const lado = I18N.t(ladoSelecionado === "blue" ? "rj.ladoAzul" : "rj.ladoVermelho");
  const classeLado = ladoSelecionado === "blue" ? "azul" : "vermelho";
  $("#rotas-populares").innerHTML = rotasPopulares.length
    ? rotasPopulares.map((campeao) => `
      <button class="rota-popular ${campeao.id === $("#rota-nome").dataset.id ? "selecionada" : ""}"
              type="button" data-id="${escapar(campeao.id)}"
              aria-pressed="${campeao.id === $("#rota-nome").dataset.id}">
        <span class="rota-popular__identidade">
          <img src="${escapar(campeao.icone)}" alt="" width="42" height="42" loading="lazy">
          <strong>${escapar(campeao.nome)}</strong>
        </span>
        <span class="rota-popular__passos" aria-label="Ordem dos acampamentos">
          ${ordenarPassosPorLado(campeao.clear).map((passo, indice) => `
            ${indice ? '<span class="rota-popular__seta" aria-hidden="true">›</span>' : ""}
            <img src="${escapar(passo.imagem)}" alt="${escapar(I18N.nomeAcampamentoReal(passo.nome))}"
                 title="${escapar(I18N.nomeAcampamentoReal(passo.nome))}" loading="lazy">`).join("")}
        </span>
        <span class="rota-popular__lado rota-popular__lado--${classeLado}">${lado}</span>
      </button>`).join("")
    : `<p class="estado-rota">${carregandoRotasPopulares
      ? I18N.t("rj.rotasCarregando")
      : I18N.t("rj.semRotas")}</p>`;
}

async function carregarItensGerais() {
  try {
    const resposta = await fetch("/api/itens/selva");
    if (!resposta.ok) throw new Error(`Itens gerais: HTTP ${resposta.status}`);
    const dados = await resposta.json();
    const itens = dados.itens || [];
    if (!itens.length) {
      $("#itens-gerais").innerHTML =
        `<p class="estado-rota">${I18N.t("rj.semInventarios")}</p>`;
      $("#fonte-itens-gerais").textContent =
        I18N.t("rj.itensAparecerao");
      return;
    }

    $("#itens-gerais").innerHTML = itens.map((item) => `
      <article class="item-geral">
        <img src="${escapar(item.icone)}" alt="" width="50" height="50" loading="lazy">
        <strong title="${escapar(item.nome)}">${escapar(item.nome)}</strong>
        <small>${I18N.num(item.percentual)}% · ${I18N.t("rj.partidas", { n: item.partidas })}</small>
      </article>`).join("");
    const atualizacao = dados.atualizado
      ? I18N.t("rj.atualizadoEm", { data: dados.atualizado.replace("T", " ") })
      : "";
    $("#fonte-itens-gerais").textContent =
      I18N.t("rj.freqInventarios", { n: dados.amostra }) + atualizacao;
  } catch (erro) {
    console.error("Não foi possível carregar os itens gerais da selva:", erro);
    $("#itens-gerais").innerHTML =
      `<p class="estado-rota">${I18N.t("rj.itensFalha")}</p>`;
    $("#fonte-itens-gerais").textContent = I18N.t("rj.itensFalhaFonte");
  }
}

async function carregarRotasPopulares() {
  const requisicao = ++requisicaoRotasPopulares;
  carregandoRotasPopulares = true;
  desenharRotasPopulares();
  const maisEscolhidos = [...campeoes]
    .sort((a, b) => b.pick - a.pick || a.nome.localeCompare(b.nome, "pt-BR"));
  const candidatos = maisEscolhidos.slice(0, 5);

  const rotas = await Promise.all(candidatos.map(async (resumo) => {
    try {
      return await obterDadosCampeao(resumo.id);
    } catch (erro) {
      console.error(`Não foi possível carregar a rota de ${resumo.nome}:`, erro);
      return null;
    }
  }));
  if (requisicao !== requisicaoRotasPopulares) return;

  rotasPopulares = rotas.filter((campeao) => campeao?.clear?.length);
  carregandoRotasPopulares = false;
  desenharRotasPopulares();
}

async function carregarRota(id) {
  const requisicao = ++requisicaoAtual;
  $("#status-rotas").textContent = I18N.t("rj.carregandoDados");

  try {
    const campeao = await obterDadosCampeao(id);
    if (requisicao !== requisicaoAtual) return;

    const passos = campeao.clear || [];
    if (!passos.length) {
      throw new Error(I18N.t("rj.semRota"));
    }

    try {
      $("#rota-mapa-imagem").src = await obterImagemMapa(campeao.id);
      $("#rota-mapa-imagem").hidden = false;
      $("#rota-mapa-fallback").hidden = true;
    } catch (erroMapa) {
      console.error("Não foi possível carregar o mapa:", erroMapa);
      $("#rota-mapa-imagem").removeAttribute("src");
      $("#rota-mapa-imagem").hidden = true;
      $("#rota-mapa-fallback").hidden = false;
    }
    if (requisicao !== requisicaoAtual) return;

    $("#rota-icone").src = campeao.icone;
    $("#rota-icone").alt = I18N.t("rj.iconeDe", { nome: campeao.nome });
    $("#rota-nome").textContent = campeao.nome;
    $("#rota-nome").dataset.id = campeao.id;
    const classes = campeao.classes.map((classe) => I18N.classe(classe)).join(" · ");
    const resumoAmostra = campeao.jogos >= 30
      ? I18N.t("rj.resumoAmostra", { n: campeao.jogos, win: campeao.win == null ? "--" : I18N.num(campeao.win) + "%" })
      : I18N.t("rj.amostraBaixa", { n: campeao.jogos });
    $("#rota-resumo").textContent = `${classes} · ${resumoAmostra}`;
    $("#rota-guia").href = `campeao.html?id=${encodeURIComponent(campeao.id)}`;

    passosAtuais = passos;
    desenharMapa(passosAtuais);
    desenharPassos(passosAtuais);
    desenharItensCampeao(campeao);
    $("#rota-geral").hidden = true;
    $("#rota-card").hidden = false;
    $("#seletor-lado").hidden = false;
    $("#status-rotas").textContent = I18N.t("rj.rotaExibida", { nome: campeao.nome });
    campoBusca.value = campeao.nome;
    desenharRotasPopulares();
  } catch (erro) {
    if (requisicao !== requisicaoAtual) return;
    console.error("Não foi possível carregar a rota:", erro);
    $("#status-rotas").textContent = I18N.t("rj.rotaFalha");
  }
}

function mostrarVisaoGeral() {
  requisicaoAtual += 1;
  passosAtuais = [];
  const url = new URL(location.href);
  url.searchParams.delete("id");
  history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
  $("#rota-card").hidden = true;
  $("#rota-geral").hidden = false;
  $("#seletor-lado").hidden = true;
  $("#rota-nome").dataset.id = "";
  campoBusca.value = "";
  fecharResultados();
  $("#status-rotas").textContent = I18N.t("rj.visaoGeral");
  desenharRotasPopulares();
}

campoBusca.addEventListener("input", desenharResultados);
campoBusca.addEventListener("focus", desenharResultados);
campoBusca.addEventListener("keydown", (evento) => {
  if (evento.key === "Escape") fecharResultados();
  if (evento.key === "Enter" && resultados.length) {
    evento.preventDefault();
    const campeao = resultados[0];
    campoBusca.value = campeao.nome;
    fecharResultados();
    void carregarRota(campeao.id);
  }
});
listaResultados.addEventListener("click", (evento) => {
  const botao = evento.target.closest("button[data-id]");
  if (!botao) return;
  const campeao = campeoes.find((item) => item.id === botao.dataset.id);
  if (!campeao) return;
  campoBusca.value = campeao.nome;
  fecharResultados();
  void carregarRota(campeao.id);
});
document.querySelectorAll(".seletor-lado__botao").forEach((botao) => {
  botao.addEventListener("click", () => {
    ladoSelecionado = botao.dataset.lado;
    document.querySelectorAll(".seletor-lado__botao").forEach((opcao) => {
      opcao.setAttribute("aria-pressed", String(opcao === botao));
    });
    desenharMapa(passosAtuais);
    desenharPassos(passosAtuais);
    desenharRotasPopulares();
  });
});
$("#rotas-populares").addEventListener("click", (evento) => {
  const botao = evento.target.closest("button[data-id]");
  if (botao) void carregarRota(botao.dataset.id);
});
$("#rota-voltar-geral").addEventListener("click", mostrarVisaoGeral);
document.addEventListener("click", (evento) => {
  if (!evento.target.closest(".seletor-rota")) fecharResultados();
});

async function inicializar() {
  try {
    const resposta = await fetch("/api/campeoes");
    if (!resposta.ok) throw new Error(`Lista de campeões: HTTP ${resposta.status}`);
    campeoes = await resposta.json();
    void carregarRotasPopulares();
    void carregarItensGerais();
    const idInicial = new URLSearchParams(location.search).get("id");
    if (!idInicial) {
      $("#status-rotas").textContent = I18N.t("rj.visaoGeral");
      return;
    }
    const selecionado = campeoes.find((campeao) => campeao.id === idInicial);
    if (!selecionado) {
      $("#status-rotas").textContent = I18N.t("rj.campeaoNaoEncontrado");
      return;
    }
    await carregarRota(selecionado.id);
  } catch (erro) {
    console.error("Não foi possível iniciar as rotas:", erro);
    $("#status-rotas").textContent = I18N.t("rj.falhaDados");
  }
}

// Troca de idioma: recarrega os dados e redesenha a rota e a visão geral
// no novo idioma, sem recarregar a página.
document.addEventListener("junglegg:lang", () => {
  void inicializar();
  if (campoBusca.value.trim()) desenharResultados();
});

inicializar();
