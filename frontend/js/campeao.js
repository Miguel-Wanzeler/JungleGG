const $ = (s) => document.querySelector(s);
const { escapar: esc, urlImagemSegura, numeroSeguro } = window.JungleSeguranca;

const params = new URLSearchParams(location.search);

const id = params.get("id");
const rota = params.get("rota") === "suporte" ? "suporte" : "selva";
const ehSuporte = rota === "suporte";
let dadosMapa = null;
let camadaMapa = "movimentacao";

function pct(v){
  return v == null ? "--" : I18N.num(v) + "%";
}

function numero(v, casas = 1){
  return v == null ? "--" : I18N.num(v, casas, casas);
}

function tier(win){

  if(win >= 54) return "S+";
  if(win >= 52) return "S";
  if(win >= 50) return "A";
  if(win >= 48) return "B";

  return "C";
}

// O backend devolve o selo de confiança do confronto em pt-BR
// ("Amostra forte" / "Amostra moderada" / "Amostra baixa"); traduz
// aqui pra não vazar português na página em inglês. Se vier um valor
// desconhecido, sai como veio.
const CONFIANCA = {
  "Amostra forte": "cj.confiancaForte",
  "Amostra moderada": "cj.confiancaModerada",
  "Amostra baixa": "cj.confiancaBaixa",
};

function seloConfianca(matchup){
  const chave = CONFIANCA[matchup.confianca];
  return chave ? I18N.t(chave) : matchup.confianca;
}

async function carregar(){

  try{
    if(!id){
      document.querySelector("main").innerHTML = `
        <section class="erro">
          <h1>${I18N.t("cj.selecione")}</h1>
          <p>${I18N.t("cj.selecioneDesc")}</p>
          <a class="botao-secundario" href="campeoes.html${ehSuporte ? "?rota=suporte" : ""}">${I18N.t("cj.verCampeoes")}</a>
        </section>`;
      return;
    }

    const r =
      await fetch(`/api/campeao/${encodeURIComponent(id)}?rota=${rota}`);

    if(r.status === 404){
      document.querySelector("main").innerHTML = `
        <section class="erro">
          <h1>${I18N.t("cj.naoEncontrado")}</h1>
          <p>${I18N.t("cj.naoEncontradoDesc")}</p>
          <a class="botao-secundario" href="campeoes.html">${I18N.t("cj.verCampeoes")}</a>
        </section>`;
      return;
    }
    if(!r.ok)
      throw Error(`HTTP ${r.status}`);

    const c =
      await r.json();

    $("#nome").textContent =
      c.nome;

    $("#titulo").textContent =
      c.titulo;

    $("#hero-icon").src = urlImagemSegura(c.icone);

    $("#hero-splash").src = urlImagemSegura(c.splash);

    $("#classes").innerHTML =
      c.classes
       .map(i =>
         `<span class="tag">${esc(I18N.classe(i))}</span>`
       )
       .join("");

    $("#win").textContent =
      pct(c.win);

    $("#pick").textContent =
      pct(c.pick);

    $("#ban").textContent =
      pct(c.ban);

    $("#kda").textContent =
      c.kda == null ? "--" : numero(c.kda, 2);

    $("#kda-detalhe").textContent =
      c.kills == null
        ? I18N.t("cj.semDados")
        : I18N.t("cj.kdaDetalhe", { k: numero(c.kills), d: numero(c.deaths), a: numero(c.assists) });

    $("#tier").textContent =
      tier(c.win);

    // Resumo em 30 segundos: o essencial sem rolar a pagina
    const rotaResumo = ehSuporte ? "" : (c.clear || [])
      .map((camp) => I18N.nomeAcampamento(camp.nome)).join(" → ");
    const buildTopo = (c.builds?.[0]?.itens || c.build || [])
      .map((item) => item.nome).join(", ");
    const runaTopo = c.paginas_runas?.[0]?.runas?.[0]?.nome;
    const partesResumo = [];
    if (c.win != null) partesResumo.push(I18N.t("cj.resumoWin", { win: pct(c.win), n: c.jogos }));
    if (rotaResumo) partesResumo.push(I18N.t("cj.resumoClear", { rota: rotaResumo }));
    if (ehSuporte && c.metricas_suporte?.visao_por_minuto != null)
      partesResumo.push(I18N.t("cj.resumoVisao", { v: numero(c.metricas_suporte.visao_por_minuto) }));
    if (buildTopo) partesResumo.push(I18N.t("cj.resumoBuild", { itens: buildTopo }));
    if (runaTopo) partesResumo.push(I18N.t("cj.resumoRuna", { runa: runaTopo }));
    $("#resumo-30s").innerHTML = partesResumo.length
      ? `<strong>${I18N.t("cj.resumoTitulo")}</strong> ${partesResumo.map(esc).join(" · ")}.${c.jogos < 30 ? I18N.t("cj.resumoAmostra") : ""}`
      : `<strong>${I18N.t("cj.resumoTitulo")}</strong> ${I18N.t("cj.resumoSemDados")}`;

    // Visão suporte: sem clear/patch da jungle; entram métricas e sinergias
    if (ehSuporte) {
      $("#card-clear").hidden = true;
      $("#suporte-secao").hidden = false;
      $("#prep-desc").textContent = I18N.t("ch.prepDescSuporte");
      $("#adv-label").textContent = I18N.t("ch.suporteInimigo");
      $("#situacao-adversario").setAttribute("aria-label", I18N.t("ch.advAriaSuporte"));
      $("#vantagem-etiqueta").textContent = I18N.t("ch.vantagemSuporte");
      $("#mapa-titulo").textContent = I18N.t("ch.mapaTituloSuporte");
      $("#mapa-desc").textContent = I18N.t("ch.mapaDescSuporte");
      const rotulosSuporte = [
        ["visao_por_minuto", "cj.metricaVisao"],
        ["visao_total", "cj.metricaVisaoTotal"],
        ["wards_colocadas", "cj.metricaWardsColocadas"],
        ["wards_destruidas", "cj.metricaWardsDestruidas"],
        ["wards_controle_colocadas", "cj.metricaWardsControleColocadas"],
        ["wards_controle_compradas", "cj.metricaWardsControleCompradas"],
        ["cura_aliados", "cj.metricaCuraAliados"],
        ["escudo_aliados", "cj.metricaEscudoAliados"],
        ["tempo_cc_outros", "cj.metricaTempoCC"],
        ["participacao_abates", "cj.metricaAbates"],
      ];
      const metricasSuporte = c.metricas_suporte || {};
      const cartoes = rotulosSuporte
        .filter(([chave]) => metricasSuporte[chave] != null)
        .map(([chave, rotulo]) => `
          <div class="situacao-metrica">
            <span>${I18N.t(rotulo)}</span>
            <strong>${numero(metricasSuporte[chave])}${chave === "participacao_abates" ? "%" : ""}</strong>
          </div>`).join("");
      $("#metricas-suporte").innerHTML = cartoes
        || `<span class="dado-vazio">${I18N.t("cj.semMetricas")}</span>`;
      $("#fonte-metricas-suporte").textContent = c.jogos
        ? I18N.t("cj.fonteMetricasSuporte", { n: c.jogos })
          + (c.jogos < 30 ? " " + I18N.t("cj.amostraPequenaSuporte") : "")
        : I18N.t("cj.semAmostra");
      const sinergias = (c.sinergias || []).filter((s) => s.jogos >= 5);
      $("#sinergias").innerHTML = sinergias.length
        ? sinergias.map((s) => `
          <div class="matchup">
            <img src="${esc(urlImagemSegura(s.icone))}" alt="${esc(s.nome)}">
            <div class="matchup__conteudo">
              <strong>${esc(s.nome)}</strong>
              <small>${pct(s.win)} ${esc(I18N.t("cj.emPartidas", { n: s.jogos }))}</small>
              ${s.jogos < 10 ? `<span class="matchup__amostra">${esc(I18N.t("cj.amostraBaixa2"))}</span>` : ""}
            </div>
          </div>`).join("")
        : `<span class="dado-vazio">${I18N.t("cj.semSinergia")}</span>`;
    }

    const patchs = c.itens_10_min || [];
    $("#clear-build").innerHTML = patchs.length
      ? `
        <div class="clear-build__etiqueta">${I18N.t("cj.ate10")}</div>
        <div class="clear-build__itens">
          ${patchs.map(patch => `
            <div class="clear-build__item ${patch === patchs[0] ? "clear-build__item--mais-usado" : ""}" title="${esc(patch.itens[0].nome)}">
              <img src="${esc(urlImagemSegura(patch.itens[0].icone))}" alt="${esc(patch.itens[0].nome)}" width="42" height="42">
              <span>${esc(patch.itens[0].nome)}</span>
              <small>${patch.percentual == null ? patch.jogos : I18N.num(patch.percentual) + "%"} · ${patch.jogos === 1 ? I18N.t("cj.partida", { n: patch.jogos }) : I18N.t("cj.partidas", { n: patch.jogos })}</small>
            </div>`).join("")}
        </div>`
      : `<span class="dado-vazio">${I18N.t("cj.patchSemAmostra")}</span>`;

    const builds = c.builds || (c.build?.length
      ? [{itens: c.build, jogos: 0}]
      : []);
    $("#build").innerHTML = builds.length
      ? builds.map((build, indice) => `
          <article class="build-variacao">
            <div class="build-variacao__titulo">
              <strong>${indice === 0 ? I18N.t("cj.maisFreq") : I18N.t("cj.alternativa", { n: indice })}</strong>
              <small>${esc(build.jogos === 1 ? I18N.t("cj.partida", { n: build.jogos }) : I18N.t("cj.partidas", { n: build.jogos }))}</small>
              ${build.jogos < 10 ? `<span class="amostra-baixa">${I18N.t("cj.amostraBaixa")}</span>` : ""}
            </div>
            <div class="build-grid">
              ${build.itens.map(item => `
                <div class="build-item" title="${esc(item.nome)}">
                  <img src="${esc(urlImagemSegura(item.icone))}" alt="${esc(item.nome)}">
                  <span>${esc(item.nome)}</span>
                </div>
              `).join("")}
            </div>
          </article>
        `).join("")
      : `<span class="dado-vazio">${I18N.t("cj.semBuilds")}</span>`;
    $("#fonte-build").textContent = c.amostra_build
      ? I18N.t("cj.fonteBuild", { n: c.amostra_build })
      : I18N.t("cj.semAmostra");

    const paginasRunas = c.paginas_runas || [];
    $("#runas").innerHTML = paginasRunas.length
      ? paginasRunas.map((pagina, indice) => `
          <article class="pagina-runa">
            <div class="build-variacao__titulo">
              <strong>${indice === 0 ? I18N.t("cj.maisFreq") : I18N.t("cj.alternativa", { n: indice })}</strong>
              <small>${esc(pagina.jogos === 1 ? I18N.t("cj.partida", { n: pagina.jogos }) : I18N.t("cj.partidas", { n: pagina.jogos }))}</small>
            </div>
            ${["Principal", "Secundária"].map(grupo => {
              // O grupo vem da API sempre em pt ("Principal"/"Secundária"):
              // só o rótulo exibido é traduzido, o filtro continua em pt.
              const runasGrupo = pagina.runas.filter(r => r.grupo === grupo);
              const rotuloGrupo = grupo === "Principal" ? I18N.t("cj.grupoPrincipal") : I18N.t("cj.grupoSecundaria");
              return `
                <div class="runa-grupo">
                  <h3>${rotuloGrupo}</h3>
                  <div class="runa-lista">
                    ${runasGrupo.map(r => `
                      <div class="runa runa--selecionada" aria-label="${esc(r.nome)}, selecionada">
                        <img src="${esc(urlImagemSegura(r.icone))}" alt="">
                        <span>${esc(r.nome)}</span>
                        <span class="runa__check" aria-hidden="true">✓</span>
                      </div>
                    `).join("")}
                  </div>
                </div>
              `;
            }).join("")}
          </article>
        `).join("")
      : `<span class="dado-vazio">${I18N.t("cj.semRunas")}</span>`;
    $("#fonte-runas").textContent = c.amostra_runas
      ? I18N.t("cj.fonteRunas", { n: c.amostra_runas })
      : I18N.t("cj.semAmostra");

    const situacoesLado = c.situacoes_lado || {};
    const situacoesConfrontos = c.situacoes_confrontos || [];
    const seletorLado = $("#situacao-lado");
    const seletorAdversario = $("#situacao-adversario");
    // Recria as opções do zero (com a opção padrão traduzida): sem isso,
    // recarregar os dados duplicaria os adversários na lista.
    seletorAdversario.innerHTML =
      `<option value="">${I18N.t("ch.todosConfrontos")}</option>` +
      situacoesConfrontos.map(adversario => `
      <option value="${esc(adversario.id)}">${esc(adversario.nome)}</option>
    `).join("");

    // As chaves abaixo apontam pro dicionário (i18n.js); o texto é resolvido
    // na hora de desenhar, já no idioma atual.
    const nomesMetricas = {
      farm_por_minuto: ["cj.metricaFarm", "cj.unidTropas"],
      ouro_por_minuto: ["cj.metricaOuro", "cj.unidOuro"],
      participacao_abates: ["cj.metricaAbates", "cj.unidPct"],
      visao_por_minuto: ["cj.metricaVisao", "cj.unidVisao"],
      wards_controle: ["cj.metricaWardsControle", ""],
      wards_destruidas: ["cj.metricaWardsDestruidas", ""],
      acampamentos_inimigos: ["cj.metricaAcampInimigos", ""],
      caranguejos: ["cj.metricaCaranguejos", ""],
      dano_campeoes_por_minuto: ["cj.metricaDano", ""],
      wards_colocadas: ["cj.metricaWardsColocadas", ""],
      visao_total: ["cj.metricaVisaoTotal", ""],
      wards_controle_colocadas: ["cj.metricaWardsControleColocadas", ""],
      wards_controle_compradas: ["cj.metricaWardsControleCompradas", ""],
      cura_aliados: ["cj.metricaCuraAliados", ""],
      escudo_aliados: ["cj.metricaEscudoAliados", ""],
      tempo_cc_outros: ["cj.metricaTempoCC", ""],
    };
    const nomesObjetivos = {
      dragoes: "cj.objDragoes",
      baroes: "cj.objBaroes",
      arautos: "cj.objArautos",
      void_grubs: "cj.objVoidGrubs",
      torres: "cj.objTorres",
    };

    const renderSituacao = () => {
      const lado = seletorLado.value;
      const labelLado = lado === "100" ? I18N.t("ch.ladoAzul") : I18N.t("ch.ladoVermelho");
      const baseLado = situacoesLado[lado];
      const idAdversario = seletorAdversario.value;
      const adversarioSelecionado = situacoesConfrontos.find(
        item => String(item.id) === idAdversario,
      );
      const situacaoConfronto = adversarioSelecionado?.por_lado?.[lado];
      const situacao = situacaoConfronto || baseLado;
      const usandoFallback = Boolean(idAdversario && !situacaoConfronto);
      const nomeAdversario = adversarioSelecionado?.nome;
      const fonteBuild = situacaoConfronto?.jogos >= 3
        && situacaoConfronto.builds?.some(build => build.jogos >= 3)
        ? situacaoConfronto
        : baseLado;
      const fonteRunas = situacaoConfronto?.jogos >= 3
        && situacaoConfronto.paginas_runas?.some(pagina => pagina.jogos >= 3)
        ? situacaoConfronto
        : baseLado;
      const fallbackBuild = Boolean(idAdversario && fonteBuild !== situacaoConfronto);
      const fallbackRunas = Boolean(idAdversario && fonteRunas !== situacaoConfronto);

      if (!situacao?.jogos) {
        $("#situacao-resumo").innerHTML =
          `<span class="dado-vazio">${I18N.t("cj.semAmostraLado", { lado: labelLado })}</span>`;
        $("#situacao-detalhes").innerHTML = "";
        return;
      }

      let leitura = I18N.t("cj.semTendencia");
      let classeLeitura = "situacao-status--neutro";
      if (situacaoConfronto?.jogos >= 5 && situacaoConfronto.win >= 55) {
        leitura = I18N.t("cj.tendFav");
        classeLeitura = "situacao-status--bom";
      } else if (situacaoConfronto?.jogos >= 5 && situacaoConfronto.win <= 45) {
        leitura = I18N.t("cj.tendDesfav");
        classeLeitura = "situacao-status--ruim";
      } else if (situacaoConfronto && situacaoConfronto.jogos < 5) {
        leitura = I18N.t("cj.amostraBaixa2");
      }

      const detalheFonte = usandoFallback
        ? I18N.t("cj.fallbackConfronto", { adv: nomeAdversario, lado: labelLado })
        : situacaoConfronto
          ? I18N.t("cj.obsConfronto" + (situacaoConfronto.jogos < 5 ? "Baixa" : ""), { adv: nomeAdversario, lado: labelLado })
          : I18N.t("cj.dadosLado", { lado: labelLado });
      $("#situacao-resumo").innerHTML = `
        <div class="situacao-status ${classeLeitura}">
          <strong>${idAdversario ? leitura : I18N.t("cj.visaoLado")}</strong>
          <span>${esc(I18N.t("cj.winPartidas", { win: situacao.win == null ? "--" : pct(situacao.win), n: situacao.jogos }))}</span>
        </div>
        <p>${esc(detalheFonte)}</p>
      `;

      const metricas = Object.entries(situacao.metricas || {})
        .filter(([chave]) => nomesMetricas[chave])
        .map(([chave, valor]) => `
          <div class="situacao-metrica">
            <span>${I18N.t(nomesMetricas[chave][0])}</span>
            <strong>${numero(valor)}${nomesMetricas[chave][1] ? I18N.t(nomesMetricas[chave][1]) : ""}</strong>
          </div>
        `).join("");
      const objetivos = Object.entries(situacao.objetivos_por_partida || {})
        .filter(([chave]) => nomesObjetivos[chave])
        .map(([chave, valor]) => `
          <div class="situacao-metrica">
            <span>${I18N.t(nomesObjetivos[chave])} ${I18N.t("cj.porPartida")}</span>
            <strong>${numero(valor, 2)}</strong>
          </div>
        `).join("");
      const buildsSituacionais = fonteBuild?.builds || [];
      const paginasSituacionais = fonteRunas?.paginas_runas || [];
      $("#situacao-detalhes").innerHTML = `
        <div class="situacao-coluna">
          <h3>${I18N.t("cj.metricas")}</h3>
          <div class="situacao-metricas">
            ${metricas || `<span class="dado-vazio">${I18N.t("cj.semMetricas")}</span>`}
            ${objetivos}
          </div>
        </div>
        <div class="situacao-coluna">
          <h3>${I18N.t("cj.buildsObs2")}</h3>
          ${fallbackBuild
            ? `<small class="situacao-fallback">${I18N.t("cj.fallbackBuild")}</small>`
            : ""}
          <div class="build-variacoes">
            ${buildsSituacionais.length
              ? buildsSituacionais.map((build, indice) => `
                <article class="build-variacao">
                  <div class="build-variacao__titulo">
                    <strong>${indice === 0 ? I18N.t("cj.maisFreq") : I18N.t("cj.alternativa", { n: indice })}</strong>
                    <small>${esc(I18N.t("cj.partidas", { n: build.jogos }))}</small>
                  </div>
                  <div class="build-grid">
                    ${build.itens.map(item => `
                      <div class="build-item" title="${esc(item.nome)}">
                        <img src="${esc(urlImagemSegura(item.icone))}" alt="${esc(item.nome)}">
                        <span>${esc(item.nome)}</span>
                      </div>
                    `).join("")}
                  </div>
                </article>
              `).join("")
              : `<span class="dado-vazio">${I18N.t("cj.semBuildCtx")}</span>`}
          </div>
        </div>
        <div class="situacao-coluna">
          <h3>${I18N.t("cj.runasObs2")}</h3>
          ${fallbackRunas
            ? `<small class="situacao-fallback">${I18N.t("cj.fallbackRunas")}</small>`
            : ""}
          ${paginasSituacionais.length
            ? paginasSituacionais.map(pagina => `
              <article class="pagina-runa">
                <strong>${esc(pagina.jogos === 1 ? I18N.t("cj.partida", { n: pagina.jogos }) : I18N.t("cj.partidas", { n: pagina.jogos }))}</strong>
                ${["Principal", "Secundária"].map(grupo => {
                  // O grupo vem da API sempre em pt: só o rótulo é traduzido.
                  const runasGrupo = pagina.runas.filter(runa => runa.grupo === grupo);
                  const rotuloGrupo = grupo === "Principal" ? I18N.t("cj.grupoPrincipal") : I18N.t("cj.grupoSecundaria");
                  return `
                    <div class="runa-grupo">
                      <h4>${rotuloGrupo}</h4>
                      <div class="runa-lista">
                        ${runasGrupo.map(runa => `
                          <div class="runa">
                            <img src="${esc(urlImagemSegura(runa.icone))}" alt="">
                            <span>${esc(runa.nome)}</span>
                          </div>
                        `).join("")}
                      </div>
                    </div>
                  `;
                }).join("")}
              </article>
            `).join("")
            : `<span class="dado-vazio">${I18N.t("cj.semRunaCtx")}</span>`}
        </div>
      `;
    };
    seletorLado.addEventListener("change", renderSituacao);
    seletorAdversario.addEventListener("change", renderSituacao);
    renderSituacao();

    if(c.skills){
      const ordem = c.ordem_habilidades || [];
      const partidasCompletas = c.partidas_habilidades || 0;
      $("#skills").innerHTML = `
        <div class="skills-layout">
          <div class="skill-lista" aria-label="Habilidades do campeão">
            ${c.skills.map(s => `
              <div class="skill-info">
                <img src="${esc(urlImagemSegura(s.icone))}" alt="${esc(s.nome)}">
                <div class="skill-info__texto">
                  <strong>${esc(s.tecla)} · ${esc(s.nome)}</strong>
                </div>
              </div>
            `).join("")}
          </div>
          <section class="skill-order-panel" aria-label="Ordem mais comum de evolução">
            <div class="skill-order-panel__cabecalho">
              <div>
                <h3>${I18N.t("cj.ordemComum")}</h3>
                <p>${ordem.length ? I18N.t("cj.seqNiveisAte", { n: ordem.length }) : I18N.t("cj.seqNiveis")}</p>
              </div>
              ${ordem.length > 0
                ? `<span class="skill-order-panel__amostra">
                    ${c.amostra_habilidades === 1 ? I18N.t("cj.partida", { n: c.amostra_habilidades }) : I18N.t("cj.partidas", { n: c.amostra_habilidades })}
                  </span>`
                : ""}
            </div>
            ${ordem.length > 0
              ? `<div class="skill-ordem-scroll">
                  <ol class="skill-ordem">
                    ${ordem.map((tecla, indice) => `
                      <li class="skill-nivel ${indice === 0 ? "ativo" : ""} ${tecla === "R" ? "skill-nivel--ultimate" : ""}">
                        <span>${I18N.t("cj.nivel", { n: indice + 1 })}</span>
                        <strong>${esc(tecla)}</strong>
                      </li>
                    `).join("")}
                  </ol>
                </div>`
              : `<p class="skill-sem-dados">
                  ${I18N.t("cj.semSequencias")}
                </p>`}
          </section>
        </div>
      `;
    }
    $("#fonte-habilidades").textContent = c.partidas_habilidades
      ? I18N.t("cj.fonteHab", { n: c.partidas_habilidades })
      : I18N.t("cj.fonteHabSem");

    if(c.clear){
      $("#clear").innerHTML =
        c.clear.map((camp, indice) =>
          `
          <div class="clear-step">
            <span class="clear-step__numero">${indice + 1}</span>
            <img class="clear-step__imagem" src="${esc(urlImagemSegura(camp.imagem))}" alt="">
            <div>
              <strong>${esc(I18N.nomeAcampamento(camp.nome))}</strong>
              <small>${esc(camp.tempo)}</small>
            </div>
          </div>
          `
        ).join("");
    }

    const renderMatchups = (elemento, lista) => {
      $(elemento).innerHTML = lista && lista.length
        ? lista.map(matchup =>
            `<div class="matchup">
              <img src="${esc(urlImagemSegura(matchup.icone))}" alt="${esc(matchup.nome)}">
              <div class="matchup__conteudo">
                <strong>${esc(matchup.nome)}</strong>
                <small>
                  ${pct(matchup.win)} ${esc(I18N.t("cj.emPartidas", { n: matchup.jogos }))}
                  <span title="Parcela dos confrontos registrados deste campeão">· ${numero(matchup.presenca)}${I18N.t("cj.dosConfrontos")}</span>
                </small>
                <span class="matchup__amostra">${esc(seloConfianca(matchup))}</span>
              </div>
            </div>`
          ).join("")
        : `<span class="dado-vazio">${I18N.t("cj.semConfrontos")}</span>`;
    };

    renderMatchups("#forte", c.forte);
    renderMatchups("#fraco", c.fraco);
    const textoFonte = c.fonte_matchups === "dados"
      ? I18N.t("cj.fonteMatchups")
      : I18N.t("cj.semMatchups");
    $("#fonte-forte").textContent = textoFonte;
    $("#fonte-fraco").textContent = textoFonte;
    carregarMapa();

  }

  catch(error){

    document.querySelector("main").innerHTML = `
      <div class="erro">
        ${I18N.t("cj.falha")}
      </div>
    `;
  }
}

async function carregarMapa(){
  const estado = $("#mapa-status");
  try{
    const r = await fetch(`/api/campeao/${encodeURIComponent(id || "")}/mapa?rota=${rota}`);
    if(!r.ok) throw new Error(`status ${r.status}`);
    dadosMapa = await r.json();
    $("#mapa-imagem").src = urlImagemSegura(dadosMapa.imagem);

    const botoes = [...document.querySelectorAll(".mapa-abas button")];
    botoes.forEach(botao => {
      botao.disabled = !dadosMapa[botao.dataset.camada]?.length;
    });

    if(!dadosMapa[camadaMapa]?.length){
      if(dadosMapa.movimentacao.length) camadaMapa = "movimentacao";
      else if(dadosMapa.abates.length) camadaMapa = "abates";
    }
    atualizarMapa();

    if(!dadosMapa.partidas){
      estado.textContent =
        I18N.t("cj.semTimelines");
    }else{
      estado.textContent =
        I18N.t("cj.mapaEstado", {
          n: dadosMapa.partidas,
          m: dadosMapa.amostras.toLocaleString(I18N.locale),
          k: dadosMapa.total_abates,
        });
    }
  }catch(error){
    console.error("Mapa de presença:", error);
    estado.textContent = I18N.t("cj.mapaFalha");
  }
}

function atualizarMapa(){
  if(!dadosMapa) return;
  document.querySelectorAll(".mapa-abas button").forEach(botao => {
    botao.setAttribute("aria-pressed", botao.dataset.camada === camadaMapa);
  });

  const pontos = dadosMapa[camadaMapa] || [];
  const maximo = Math.max(...pontos.map(ponto => numeroSeguro(ponto.peso, 0, Number.MAX_SAFE_INTEGER)), 1);
  $("#mapa-pontos").innerHTML = pontos.map(ponto => {
    const peso = numeroSeguro(ponto.peso, 0, Number.MAX_SAFE_INTEGER);
    const intensidade = Math.max(0.18, Math.min(1, peso / maximo));
    return `<span class="mapa-ponto ${camadaMapa === "abates" ? "mapa-ponto--abate" : ""}"
      style="left:${numeroSeguro(ponto.x)}%;top:${numeroSeguro(ponto.y)}%;--intensidade:${intensidade}"
      title="${esc(peso)} ${esc(I18N.t("cj.ocorrencias"))}"></span>`;
  }).join("");
}

document.querySelectorAll(".mapa-abas button").forEach(botao => {
  botao.addEventListener("click", () => {
    if(botao.disabled) return;
    camadaMapa = botao.dataset.camada;
    atualizarMapa();
  });
});

// Troca de idioma nesta página: recarrega (leve). A página do campeão liga
// ouvintes aos seletores de lado/adversário dentro de carregar() e recria
// as opções do seletor — redesenhar tudo sem recarregar duplicaria esses
// ouvintes. O ?lang= já está na URL, então o reload volta no novo idioma.
document.addEventListener("junglegg:lang", () => location.reload());

// Toggle Jungle | Suporte: recarrega o mesmo campeão na outra rota
document.querySelectorAll(".rota-seletor button").forEach((b) => {
  b.setAttribute("aria-pressed", b.dataset.rota === rota);
  b.addEventListener("click", () => {
    if (b.dataset.rota === rota || !id) return;
    const url = new URL(location.href);
    if (b.dataset.rota === "suporte") url.searchParams.set("rota", "suporte");
    else url.searchParams.delete("rota");
    location.href = url.toString();
  });
});

carregar();
