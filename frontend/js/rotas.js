const $ = (seletor) => document.querySelector(seletor);
const Tracking = window.JungleTracking;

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
let campeaoAtual = null;
let rotaAtual = null;
let pontosAtuais = [];
let inimigoId = "";
let inimigoAtual = null;
let rotaInimigo = null;
let pontosInimigo = [];
let requisicaoInimigo = 0;
let chavePainelTracking = "";
let animacaoTempoMs = 0;
let animacaoDuracaoMs = 0;
let animacaoTocando = false;
let animacaoFrame = null;
let animacaoUltimoTimestamp = null;
let animacaoUltimoPassoReduzido = 0;
const VELOCIDADE_ANIMACAO = 30; // 30s de jogo por segundo real
const movimentoReduzido = window.matchMedia("(prefers-reduced-motion: reduce)");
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


function tempoPassoMs(passo) {
  return Tracking.tempoPassoMs(passo);
}

function formatarTempoMs(tempoMs) {
  const segundos = Math.max(Math.round(tempoMs / 1000), 0);
  return `${Math.floor(segundos / 60)}:${String(segundos % 60).padStart(2, "0")}`;
}

function obterRotaSelecionada(campeao, lado = ladoSelecionado) {
  return Tracking.selecionarRota(campeao, lado);
}

function obterPassosPopulares(campeao) {
  return obterRotaSelecionada(campeao).passos;
}

function obterCoordenadas(passos, lado = ladoSelecionado) {
  return passos.map((passo, indice) => {
    const [xOriginal, yOriginal] = POSICOES_ACAMPAMENTOS[passo.nome] || [50, 50];
    const x = lado === "red" ? 100 - xOriginal : xOriginal;
    const y = lado === "red" ? 100 - yOriginal : yOriginal;
    return { x, y, indice, passo };
  });
}

function pontoBase(lado = ladoSelecionado) {
  return lado === "red" ? { x: 93, y: 7 } : { x: 7, y: 93 };
}

function desenharMapa(passos) {
  const pontos = obterCoordenadas(passos);
  pontosAtuais = pontos;
  const base = pontoBase();
  $("#rota-caminho").setAttribute(
    "points",
    [base, ...pontos].map(({ x, y }) => `${x},${y}`).join(" "),
  );
  $("#rota-marcadores").innerHTML = pontos.map(({ x, y, indice, passo }) => `
    <span class="rota-mapa__marcador rota-mapa__marcador--futuro"
          data-indice="${indice}"
          style="left:${x}%;top:${y}%"
          title="${indice + 1}. ${escapar(I18N.nomeAcampamentoReal(passo.nome))} — ${escapar(passo.tempo)}"
          aria-label="${indice + 1}. ${escapar(I18N.nomeAcampamentoReal(passo.nome))}, ${escapar(passo.tempo)}">
      ${indice + 1}
    </span>`).join("");
  $("#rota-lado-mapa").textContent =
    ladoSelecionado === "blue" ? I18N.t("rj.ladoAzul") : I18N.t("rj.ladoVermelho");
  $("#rota-card").dataset.lado = ladoSelecionado;
}

function desenharMapaInimigo() {
  const marcador = $("#rota-inimigo-marcador");
  if (!inimigoAtual || !rotaInimigo?.passos?.length) {
    pontosInimigo = [];
    $("#rota-caminho-inimigo").setAttribute("points", "");
    $("#rota-progresso-inimigo").setAttribute("points", "");
    $("#rota-marcadores-inimigo").innerHTML = "";
    marcador.hidden = true;
    return;
  }

  const ladoInimigo = Tracking.ladoOposto(ladoSelecionado);
  pontosInimigo = obterCoordenadas(rotaInimigo.passos, ladoInimigo);
  const base = pontoBase(ladoInimigo);
  $("#rota-caminho-inimigo").setAttribute(
    "points",
    [base, ...pontosInimigo].map(({ x, y }) => `${x},${y}`).join(" "),
  );
  $("#rota-marcadores-inimigo").innerHTML = pontosInimigo.map(({ x, y, indice, passo }) => `
    <span class="rota-mapa__marcador-inimigo"
          style="left:${x}%;top:${y}%"
          title="${escapar(inimigoAtual.nome)} · ${indice + 1}. ${escapar(I18N.nomeAcampamentoReal(passo.nome))} — ${escapar(passo.tempo)}"
          aria-label="${escapar(inimigoAtual.nome)}, ${indice + 1}. ${escapar(I18N.nomeAcampamentoReal(passo.nome))}, ${escapar(passo.tempo)}">
    </span>`).join("");
  $("#rota-inimigo-marcador-img").src = inimigoAtual.icone;
  marcador.hidden = false;
}

function desenharPassos(passos) {
  $("#rota-passos").innerHTML = passos.map((passo, indice) => `
    <article class="rota-passo">
      <span class="rota-passo__numero">${indice + 1}</span>
      <img src="${escapar(passo.imagem)}" alt="" loading="lazy">
      <strong>${escapar(I18N.nomeAcampamentoReal(passo.nome))}</strong>
      <small>${escapar(passo.tempo)}</small>
    </article>`).join("");
}


function pontosAnimacao(pontos = pontosAtuais, lado = ladoSelecionado) {
  return [
    { ...pontoBase(lado), tempoMs: 0 },
    ...pontos.map((ponto) => ({
      x: ponto.x,
      y: ponto.y,
      tempoMs: tempoPassoMs(ponto.passo),
    })),
  ];
}

function posicaoAnimacao(tempoMs, pontos = pontosAtuais, lado = ladoSelecionado) {
  return Tracking.posicaoInterpolada(pontosAnimacao(pontos, lado), tempoMs);
}

function desenharProgresso(tempoMs, pontos, lado, posicao, seletor) {
  const pontosComTempo = pontosAnimacao(pontos, lado);
  const concluidos = pontosComTempo.filter((ponto) => ponto.tempoMs <= tempoMs);
  const ultimoConcluido = concluidos[concluidos.length - 1];
  const pontosProgresso = [...concluidos];
  if (
    !ultimoConcluido ||
    Math.abs(ultimoConcluido.x - posicao.x) > 0.01 ||
    Math.abs(ultimoConcluido.y - posicao.y) > 0.01
  ) {
    pontosProgresso.push(posicao);
  }
  $(seletor).setAttribute(
    "points",
    pontosProgresso.map(({ x, y }) => `${x},${y}`).join(" "),
  );
}

function atualizarBotaoAnimacao() {
  const botao = $("#rota-play");
  botao.textContent = animacaoTocando ? "❚❚" : "▶";
  botao.setAttribute("aria-pressed", String(animacaoTocando));
  const rotulo = I18N.t(animacaoTocando ? "rj.pause" : "rj.play");
  botao.setAttribute("aria-label", rotulo);
  botao.title = rotulo;
  $("#rota-tempo").setAttribute("aria-label", I18N.t("rj.tempoRota"));
}

function pararAnimacao() {
  animacaoTocando = false;
  animacaoUltimoTimestamp = null;
  if (animacaoFrame !== null) cancelAnimationFrame(animacaoFrame);
  animacaoFrame = null;
  atualizarBotaoAnimacao();
}

function atualizarAnimacao(tempoMs) {
  animacaoTempoMs = Math.min(Math.max(tempoMs, 0), animacaoDuracaoMs);
  const slider = $("#rota-tempo");
  slider.max = String(animacaoDuracaoMs);
  slider.value = String(Math.round(animacaoTempoMs));
  $("#rota-tempo-atual").textContent = formatarTempoMs(animacaoTempoMs);

  const posicao = posicaoAnimacao(animacaoTempoMs);
  const marcadorCampeao = $("#rota-campeao-marcador");
  marcadorCampeao.style.left = `${posicao.x}%`;
  marcadorCampeao.style.top = `${posicao.y}%`;

  desenharProgresso(
    animacaoTempoMs,
    pontosAtuais,
    ladoSelecionado,
    posicao,
    "#rota-progresso",
  );

  if (inimigoAtual && rotaInimigo?.passos?.length) {
    const ladoInimigo = Tracking.ladoOposto(ladoSelecionado);
    const posicaoInimigo = posicaoAnimacao(animacaoTempoMs, pontosInimigo, ladoInimigo);
    const marcadorInimigo = $("#rota-inimigo-marcador");
    marcadorInimigo.style.left = `${posicaoInimigo.x}%`;
    marcadorInimigo.style.top = `${posicaoInimigo.y}%`;
    marcadorInimigo.style.opacity =
      animacaoTempoMs > Tracking.ultimoTempoMs(rotaInimigo.passos) ? "0.55" : "1";
    desenharProgresso(
      animacaoTempoMs,
      pontosInimigo,
      ladoInimigo,
      posicaoInimigo,
      "#rota-progresso-inimigo",
    );
  }
  atualizarPainelTracking(animacaoTempoMs);

  const temposPassos = pontosAtuais.map((ponto) => tempoPassoMs(ponto.passo));
  const indiceAtivo = temposPassos.findIndex(
    (tempoPasso) => animacaoTempoMs < tempoPasso,
  );
  document.querySelectorAll(".rota-mapa__marcador").forEach((marcador) => {
    const indice = Number(marcador.dataset.indice);
    const concluido = animacaoTempoMs >= temposPassos[indice];
    const ativo = !concluido && indice === indiceAtivo;
    marcador.classList.toggle("rota-mapa__marcador--concluido", concluido);
    marcador.classList.toggle("rota-mapa__marcador--ativo", ativo);
    marcador.classList.toggle("rota-mapa__marcador--futuro", !concluido && !ativo);
  });
}

function quadroAnimacao(timestamp) {
  if (!animacaoTocando) return;
  if (animacaoUltimoTimestamp === null) {
    animacaoUltimoTimestamp = timestamp;
    animacaoUltimoPassoReduzido = timestamp;
  }
  const deltaRealMs = timestamp - animacaoUltimoTimestamp;
  animacaoUltimoTimestamp = timestamp;

  if (movimentoReduzido.matches) {
    // Sem movimento contínuo: avança em passos discretos de 15s de jogo.
    if (timestamp - animacaoUltimoPassoReduzido >= 600) {
      atualizarAnimacao(animacaoTempoMs + 15000);
      animacaoUltimoPassoReduzido = timestamp;
    }
  } else {
    atualizarAnimacao(animacaoTempoMs + deltaRealMs * VELOCIDADE_ANIMACAO);
  }

  if (animacaoTempoMs >= animacaoDuracaoMs) {
    pararAnimacao();
    return;
  }
  animacaoFrame = requestAnimationFrame(quadroAnimacao);
}

function alternarAnimacao() {
  if (animacaoTocando) {
    pararAnimacao();
    return;
  }
  if (animacaoTempoMs >= animacaoDuracaoMs) atualizarAnimacao(0);
  animacaoTocando = true;
  animacaoUltimoTimestamp = null;
  atualizarBotaoAnimacao();
  animacaoFrame = requestAnimationFrame(quadroAnimacao);
}

function reiniciarAnimacao(passos, passosInimigo = []) {
  pararAnimacao();
  animacaoDuracaoMs = Tracking.duracaoAnimacao(passos, passosInimigo);
  chavePainelTracking = "";
  atualizarAnimacao(0);
  atualizarBotaoAnimacao();
}

function rotuloQuadrante(quadrante) {
  if (quadrante === "top") return I18N.t("tk.topSide");
  if (quadrante === "bot") return I18N.t("tk.botSide");
  return I18N.t("tk.centro");
}

function textoLeituraTracking(leitura) {
  if (!leitura || leitura.estado === "sem-dados") return I18N.t("tk.semDados");
  if (leitura.estado === "antes") {
    return I18N.t("tk.antes", {
      campo: I18N.nomeAcampamentoReal(leitura.proximo.nome),
      quadrante: rotuloQuadrante(leitura.quadrante),
    });
  }
  if (leitura.estado === "no-campo") {
    return I18N.t("tk.noCampo", {
      campo: I18N.nomeAcampamentoReal(leitura.anterior.nome),
      quadrante: rotuloQuadrante(leitura.quadrante),
    });
  }
  if (leitura.estado === "transicao") {
    return I18N.t("tk.transicao", {
      de: rotuloQuadrante(leitura.de),
      para: rotuloQuadrante(leitura.para),
    });
  }
  if (leitura.estado === "depois") return I18N.t("tk.depois");
  return I18N.t("tk.quadrante", {
    quadrante: rotuloQuadrante(leitura.quadrante),
    campo: I18N.nomeAcampamentoReal(leitura.proximo?.nome || leitura.anterior?.nome || ""),
  });
}

function atualizarPainelTracking(tempoMs, forcar = false) {
  const painel = $("#tracking-painel");
  if (!inimigoAtual || !rotaInimigo?.passos?.length) {
    painel.hidden = true;
    return;
  }

  const chave = [
    inimigoAtual.id,
    ladoSelecionado,
    Math.floor(tempoMs / 1000),
    rotaInimigo.fonte,
  ].join("|");
  if (!forcar && chave === chavePainelTracking) return;
  chavePainelTracking = chave;
  painel.hidden = false;

  const ladoInimigo = Tracking.ladoOposto(ladoSelecionado);
  const leituraAtual = Tracking.leituraPosicao(rotaInimigo.passos, ladoInimigo, tempoMs);
  $("#tracking-agora-rotulo").textContent = I18N.t("tk.agora", {
    tempo: formatarTempoMs(tempoMs),
  });
  $("#tracking-agora").textContent = textoLeituraTracking(leituraAtual);

  const estados = Tracking.estadoCampos(rotaInimigo.passos, tempoMs);
  $("#tracking-campos").innerHTML = estados.map((campo) => {
    const rotuloEstado = campo.estado === "morto"
      ? I18N.t("tk.campoMorto")
      : campo.estado === "vivo"
        ? I18N.t("tk.campoVivo")
        : I18N.t("tk.campoSemLeitura");
    const respawn = campo.estado === "morto" && campo.respawnEmMs
      ? ` · ${I18N.t("tk.respawn", { tempo: formatarTempoMs(campo.respawnEmMs) })}`
      : "";
    return `
      <span class="tracking-campo tracking-campo--${campo.estado}">
        <strong>${escapar(I18N.nomeAcampamentoReal(campo.nome))}</strong>
        <small>${escapar(rotuloEstado + respawn)}</small>
      </span>`;
  }).join("");

  const janela = Tracking.janelaPunicao(leituraAtual);
  $("#tracking-janela").textContent = I18N.t(
    janela.tipo === "pressionar-bot"
      ? "tk.janelaBot"
      : janela.tipo === "pressionar-top"
        ? "tk.janelaTop"
        : "tk.janelaCentro",
  );
}

function desenharPainelTracking() {
  const painel = $("#tracking-painel");
  if (!inimigoAtual || !rotaInimigo?.passos?.length) {
    painel.hidden = true;
    $("#tracking-status").textContent = "";
    return;
  }

  const ladoInimigo = Tracking.ladoOposto(ladoSelecionado);
  const rotuloLado = I18N.t(ladoInimigo === "blue" ? "rj.ladoAzul" : "rj.ladoVermelho");
  $("#tracking-titulo").textContent = `${inimigoAtual.nome} · ${rotuloLado}`;
  $("#tracking-fonte").textContent = rotaInimigo.fonte === "real"
    ? I18N.t("tk.fonteReal", {
        nome: inimigoAtual.nome,
        lado: rotuloLado,
        n: rotaInimigo.amostras,
        freq: I18N.num(rotaInimigo.rota.frequencia),
        win: I18N.num(rotaInimigo.rota.win),
      })
    : I18N.t("tk.fontePadrao", {
        nome: inimigoAtual.nome,
        lado: rotuloLado,
        n: rotaInimigo.amostras,
      });
  $("#tracking-rota").textContent = rotaInimigo.passos
    .map((passo) => `${I18N.nomeAcampamentoReal(passo.nome)} ${passo.tempo}`)
    .join(" → ");
  $("#tracking-330").textContent = textoLeituraTracking(
    Tracking.leituraPosicao(rotaInimigo.passos, ladoInimigo, 210000),
  );
  $("#tracking-500").textContent = textoLeituraTracking(
    Tracking.leituraPosicao(rotaInimigo.passos, ladoInimigo, 300000),
  );
  $("#tracking-status").textContent = I18N.t("tk.ativo", { nome: inimigoAtual.nome });
  chavePainelTracking = "";
  atualizarPainelTracking(animacaoTempoMs, true);
}

function popularSeletorInimigo() {
  const seletor = $("#tracking-inimigo");
  if (!seletor) return;
  const ordenados = [...campeoes].sort((a, b) =>
    a.nome.localeCompare(b.nome, "pt-BR"),
  );
  seletor.innerHTML = [
    `<option value="">${escapar(I18N.t("tk.nenhum"))}</option>`,
    ...ordenados.map((campeao) => `
      <option value="${escapar(campeao.id)}" ${campeao.id === campeaoAtual?.id ? "disabled" : ""}>
        ${escapar(campeao.nome)}
      </option>`),
  ].join("");
  seletor.value = inimigoId;
}

function limparInimigo({ manterSelecao = false } = {}) {
  requisicaoInimigo += 1;
  if (!manterSelecao) inimigoId = "";
  inimigoAtual = null;
  rotaInimigo = null;
  pontosInimigo = [];
  chavePainelTracking = "";
  const seletor = $("#tracking-inimigo");
  if (seletor) seletor.value = inimigoId;
  desenharMapaInimigo();
  $("#tracking-painel").hidden = true;
  $("#tracking-status").textContent = "";
}

async function selecionarInimigo(id) {
  inimigoId = id || "";
  const requisicao = ++requisicaoInimigo;
  if (!inimigoId) {
    limparInimigo();
    if (campeaoAtual) desenharRotaAtual();
    return;
  }

  $("#tracking-status").textContent = I18N.t("tk.carregando");
  try {
    const campeao = await obterDadosCampeao(inimigoId);
    if (requisicao !== requisicaoInimigo) return;
    const ladoInimigo = Tracking.ladoOposto(ladoSelecionado);
    const rota = obterRotaSelecionada(campeao, ladoInimigo);
    if (!rota.passos.length) {
      limparInimigo();
      if (campeaoAtual) desenharRotaAtual();
      $("#tracking-status").textContent = I18N.t("tk.semRota");
      return;
    }
    inimigoAtual = campeao;
    rotaInimigo = rota;
    if (campeaoAtual) {
      desenharRotaAtual();
    } else {
      desenharMapaInimigo();
      desenharPainelTracking();
    }
  } catch (erro) {
    if (requisicao !== requisicaoInimigo) return;
    console.error("Não foi possível carregar o tracking do inimigo:", erro);
    limparInimigo();
    if (campeaoAtual) desenharRotaAtual();
    $("#tracking-status").textContent = I18N.t("tk.falha");
  }
}

function desenharRotaAtual() {
  if (!campeaoAtual) return;
  if (inimigoAtual?.id === campeaoAtual.id) limparInimigo();
  rotaAtual = obterRotaSelecionada(campeaoAtual);
  passosAtuais = rotaAtual.passos;
  if (inimigoAtual) {
    rotaInimigo = obterRotaSelecionada(
      inimigoAtual,
      Tracking.ladoOposto(ladoSelecionado),
    );
  }
  desenharMapa(passosAtuais);
  desenharMapaInimigo();
  desenharPassos(passosAtuais);
  popularSeletorInimigo();
  desenharPainelTracking();

  const ehReal = rotaAtual.fonte === "real";
  $("#rota-fonte").textContent = ehReal
    ? I18N.t("rj.pathingReal", {
        n: rotaAtual.amostras,
        freq: I18N.num(rotaAtual.rota.frequencia),
        win: I18N.num(rotaAtual.rota.win),
      })
    : I18N.t("rj.pathingPadrao", { n: rotaAtual.amostras });
  $("#rota-sequencia-titulo").textContent = I18N.t(
    ehReal ? "rt.ordemObservada" : "rt.ordemSugerida",
  );
  $("#rota-sequencia-tempos").textContent = I18N.t(
    ehReal ? "rt.temposMedianos" : "rt.acampTempo",
  );
  $("#rota-aviso").textContent = I18N.t(ehReal ? "rj.avisoReal" : "rt.aviso");
  reiniciarAnimacao(passosAtuais, rotaInimigo?.passos || []);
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
          ${obterPassosPopulares(campeao).map((passo, indice) => `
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

  rotasPopulares = rotas.filter((campeao) =>
    campeao?.clear?.length ||
    ["100", "200"].some((lado) =>
      campeao?.pathing_real?.[lado]?.utilizavel &&
      campeao.pathing_real[lado].rota_principal?.passos?.length >= 3
    )
  );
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
    const temPathingReal = ["100", "200"].some((lado) =>
      campeao.pathing_real?.[lado]?.utilizavel &&
      campeao.pathing_real[lado].rota_principal?.passos?.length >= 3
    );
    if (!passos.length && !temPathingReal) {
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

    campeaoAtual = campeao;
    $("#rota-icone").src = campeao.icone;
    $("#rota-icone").alt = I18N.t("rj.iconeDe", { nome: campeao.nome });
    $("#rota-campeao-marcador-img").src = campeao.icone;
    $("#rota-nome").textContent = campeao.nome;
    $("#rota-nome").dataset.id = campeao.id;
    const classes = campeao.classes.map((classe) => I18N.classe(classe)).join(" · ");
    const resumoAmostra = campeao.jogos >= 30
      ? I18N.t("rj.resumoAmostra", { n: campeao.jogos, win: campeao.win == null ? "--" : I18N.num(campeao.win) + "%" })
      : I18N.t("rj.amostraBaixa", { n: campeao.jogos });
    $("#rota-resumo").textContent = `${classes} · ${resumoAmostra}`;
    $("#rota-guia").href = `campeao.html?id=${encodeURIComponent(campeao.id)}`;

    const url = new URL(location.href);
    url.searchParams.set("id", campeao.id);
    history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
    desenharRotaAtual();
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
  pararAnimacao();
  campeaoAtual = null;
  rotaAtual = null;
  passosAtuais = [];
  pontosAtuais = [];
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
    desenharRotaAtual();
    desenharRotasPopulares();
  });
});
$("#tracking-inimigo").addEventListener("change", (evento) => {
  void selecionarInimigo(evento.target.value);
});
$("#rota-play").addEventListener("click", alternarAnimacao);
$("#rota-tempo").addEventListener("input", (evento) => {
  pararAnimacao();
  atualizarAnimacao(Number(evento.target.value));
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
    popularSeletorInimigo();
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
