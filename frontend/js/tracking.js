(function (raiz, fabrica) {
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  }
  raiz.JungleTracking = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const ACAMPAMENTOS = ["Gromp", "Blue", "Lobos", "Raptores", "Red", "Krugs"];
  const ORDEM_LADO_AZUL = ["Red", "Krugs", "Raptores", "Lobos", "Blue", "Gromp"];
  const ORDEM_LADO_VERMELHO = ["Blue", "Gromp", "Lobos", "Raptores", "Red", "Krugs"];
  const RESPAWN_PADRAO_MS = 135000; // 2:15 nos campos pequenos
  const RESPAWN_BUFF_MS = 300000; // 5:00 nos buffs
  const TEMPO_LEITURA_FINAL_MS = 300000; // painel lê até 5:00

  function ladoOposto(lado) {
    return lado === "red" ? "blue" : "red";
  }

  function chaveLado(lado) {
    return lado === "red" ? "200" : "100";
  }

  function tempoPassoMs(passo) {
    if (Number.isFinite(passo?.tempo_ms)) return passo.tempo_ms;
    const partes = String(passo?.tempo || "0:00").split(":").map(Number);
    if (partes.length !== 2 || partes.some((parte) => !Number.isFinite(parte))) return 0;
    return (partes[0] * 60 + partes[1]) * 1000;
  }

  function ordenarFallback(passos, lado) {
    const lista = Array.isArray(passos) ? passos : [];
    if (lado !== "red" || !lista.length) return [...lista];

    // Mantém o comportamento já usado na página: no lado vermelho, quem
    // começava no Red passa a começar no Blue (e vice-versa), preservando
    // os tempos estimados por posição na sequência.
    const ordem = lista[0]?.nome === "Blue" ? ORDEM_LADO_AZUL : ORDEM_LADO_VERMELHO;
    const tempos = lista.map((passo) => passo.tempo);
    const temposMs = lista.map((passo) => passo.tempo_ms);
    return [...lista]
      .sort((a, b) => ordem.indexOf(a.nome) - ordem.indexOf(b.nome))
      .map((passo, indice) => ({
        ...passo,
        tempo: tempos[indice],
        ...(Number.isFinite(temposMs[indice]) ? { tempo_ms: temposMs[indice] } : {}),
      }));
  }

  function selecionarRota(campeao, lado) {
    const ladoSeguro = lado === "red" ? "red" : "blue";
    const real = campeao?.pathing_real?.[chaveLado(ladoSeguro)];
    const rota = real?.rota_principal;
    if (real?.utilizavel && rota?.passos?.length >= 3) {
      return {
        passos: rota.passos,
        fonte: "real",
        amostras: real.amostras || 0,
        rota,
        lado: ladoSeguro,
      };
    }
    return {
      passos: ordenarFallback(campeao?.clear || [], ladoSeguro),
      fonte: "padrao",
      amostras: real?.amostras || 0,
      rota: null,
      lado: ladoSeguro,
    };
  }

  function quadranteAcampamento(nome, lado) {
    const quadranteAzulTop = ["Gromp", "Blue", "Lobos"].includes(nome);
    if (lado === "red") return quadranteAzulTop ? "bot" : "top";
    return quadranteAzulTop ? "top" : "bot";
  }

  function leituraPosicao(passos, lado, tempoMs) {
    const lista = Array.isArray(passos) ? passos : [];
    if (!lista.length) {
      return {
        estado: "sem-dados",
        tendencia: "centro",
        quadrante: "centro",
        anterior: null,
        proximo: null,
        de: null,
        para: null,
      };
    }

    const tempo = Math.max(Number(tempoMs) || 0, 0);
    const primeiro = lista[0];
    const ultimo = lista[lista.length - 1];

    if (tempo < tempoPassoMs(primeiro)) {
      const quadrante = quadranteAcampamento(primeiro.nome, lado);
      return {
        estado: "antes",
        tendencia: quadrante,
        quadrante,
        anterior: null,
        proximo: primeiro,
        de: null,
        para: quadrante,
      };
    }

    if (tempo > tempoPassoMs(ultimo)) {
      return {
        estado: "depois",
        tendencia: "centro",
        quadrante: "centro",
        anterior: ultimo,
        proximo: null,
        de: quadranteAcampamento(ultimo.nome, lado),
        para: null,
      };
    }

    let anterior = null;
    let proximo = null;
    for (const passo of lista) {
      if (tempoPassoMs(passo) <= tempo) anterior = passo;
      if (!proximo && tempoPassoMs(passo) > tempo) proximo = passo;
    }

    if (anterior && tempo === tempoPassoMs(anterior)) {
      const quadrante = quadranteAcampamento(anterior.nome, lado);
      return {
        estado: "no-campo",
        tendencia: quadrante,
        quadrante,
        anterior,
        proximo,
        de: quadrante,
        para: proximo ? quadranteAcampamento(proximo.nome, lado) : quadrante,
      };
    }

    const de = anterior ? quadranteAcampamento(anterior.nome, lado) : "centro";
    const para = proximo ? quadranteAcampamento(proximo.nome, lado) : de;
    if (de !== para) {
      return {
        estado: "transicao",
        tendencia: "centro",
        quadrante: "centro",
        anterior,
        proximo,
        de,
        para,
      };
    }

    return {
      estado: "quadrante",
      tendencia: de,
      quadrante: de,
      anterior,
      proximo,
      de,
      para,
    };
  }

  function respawnMs(nome) {
    return nome === "Red" || nome === "Blue" ? RESPAWN_BUFF_MS : RESPAWN_PADRAO_MS;
  }

  function estadoCampos(passos, tempoMs) {
    const lista = Array.isArray(passos) ? passos : [];
    const tempo = Math.max(Number(tempoMs) || 0, 0);
    return ACAMPAMENTOS.map((nome) => {
      const ocorrencias = lista
        .filter((passo) => passo.nome === nome)
        .map((passo) => tempoPassoMs(passo))
        .sort((a, b) => a - b);
      if (!ocorrencias.length) {
        return { nome, estado: "sem-leitura", tempoMs: null, respawnEmMs: null };
      }

      const ultimaFeita = [...ocorrencias].reverse().find((tempoCampo) => tempoCampo <= tempo);
      if (ultimaFeita === undefined) {
        return { nome, estado: "vivo", tempoMs: ocorrencias[0], respawnEmMs: null };
      }

      const respawnEmMs = ultimaFeita + respawnMs(nome);
      return {
        nome,
        estado: tempo < respawnEmMs ? "morto" : "vivo",
        tempoMs: ultimaFeita,
        respawnEmMs,
      };
    });
  }

  function janelaPunicao(leituraOuTendencia) {
    const tendencia = typeof leituraOuTendencia === "string"
      ? leituraOuTendencia
      : leituraOuTendencia?.tendencia;
    if (tendencia === "top") return { lado: "bot", tipo: "pressionar-bot" };
    if (tendencia === "bot") return { lado: "top", tipo: "pressionar-top" };
    return { lado: "centro", tipo: "cautela" };
  }

  function posicaoInterpolada(pontos, tempoMs) {
    const lista = Array.isArray(pontos) ? pontos : [];
    if (!lista.length) return { x: 50, y: 50 };
    const tempo = Math.max(Number(tempoMs) || 0, 0);
    if (tempo <= lista[0].tempoMs) return { x: lista[0].x, y: lista[0].y };

    for (let indice = 1; indice < lista.length; indice += 1) {
      const anterior = lista[indice - 1];
      const atual = lista[indice];
      if (tempo <= atual.tempoMs) {
        const duracao = Math.max(atual.tempoMs - anterior.tempoMs, 1);
        const proporcao = Math.min(Math.max((tempo - anterior.tempoMs) / duracao, 0), 1);
        return {
          x: anterior.x + (atual.x - anterior.x) * proporcao,
          y: anterior.y + (atual.y - anterior.y) * proporcao,
        };
      }
    }

    const ultimo = lista[lista.length - 1];
    return { x: ultimo.x, y: ultimo.y };
  }

  function ultimoTempoMs(passos) {
    const lista = Array.isArray(passos) ? passos : [];
    return lista.length ? Math.max(...lista.map((passo) => tempoPassoMs(passo))) : 0;
  }

  function duracaoAnimacao(passosUsuario, passosInimigo) {
    const duracaoUsuario = Math.max(ultimoTempoMs(passosUsuario) + 15000, 60000);
    if (!passosInimigo?.length) return duracaoUsuario;
    return Math.max(
      duracaoUsuario,
      ultimoTempoMs(passosInimigo) + 15000,
      TEMPO_LEITURA_FINAL_MS,
    );
  }

  return {
    ACAMPAMENTOS,
    RESPAWN_PADRAO_MS,
    RESPAWN_BUFF_MS,
    TEMPO_LEITURA_FINAL_MS,
    ladoOposto,
    chaveLado,
    tempoPassoMs,
    ordenarFallback,
    selecionarRota,
    quadranteAcampamento,
    leituraPosicao,
    respawnMs,
    estadoCampos,
    janelaPunicao,
    posicaoInterpolada,
    ultimoTempoMs,
    duracaoAnimacao,
  };
});
