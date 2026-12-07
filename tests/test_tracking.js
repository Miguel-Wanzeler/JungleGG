const assert = require("node:assert/strict");
const test = require("node:test");

const Tracking = require("../frontend/js/tracking.js");

const passo = (nome, tempo, tempoMs) => ({ nome, tempo, tempo_ms: tempoMs });
const clearPadrao = [
  passo("Red", "0:38", 38000),
  passo("Krugs", "1:22", 82000),
  passo("Raptores", "2:08", 128000),
  passo("Lobos", "2:50", 170000),
  passo("Blue", "3:32", 212000),
  passo("Gromp", "4:10", 250000),
];

test("seleciona pathing real utilizável no lado inimigo", () => {
  const rotaReal = {
    passos: [passo("Blue", "0:40", 40000), passo("Gromp", "1:20", 80000), passo("Lobos", "2:00", 120000)],
    frequencia: 42.5,
    win: 55.1,
    jogos: 17,
  };
  const campeao = {
    clear: clearPadrao,
    pathing_real: {
      100: { amostras: 3, utilizavel: false, rota_principal: null },
      200: { amostras: 40, utilizavel: true, rota_principal: rotaReal },
    },
  };

  const selecionada = Tracking.selecionarRota(campeao, "red");
  assert.equal(selecionada.fonte, "real");
  assert.equal(selecionada.amostras, 40);
  assert.deepEqual(selecionada.passos.map((item) => item.nome), ["Blue", "Gromp", "Lobos"]);
});

test("usa fallback rotulado e inverte a ordem ao trocar para o lado vermelho", () => {
  const campeao = {
    clear: clearPadrao,
    pathing_real: {
      200: { amostras: 2, utilizavel: false, rota_principal: null },
    },
  };

  const selecionada = Tracking.selecionarRota(campeao, "red");
  assert.equal(selecionada.fonte, "padrao");
  assert.equal(selecionada.amostras, 2);
  assert.deepEqual(
    selecionada.passos.map((item) => item.nome),
    ["Blue", "Gromp", "Lobos", "Raptores", "Red", "Krugs"],
  );
  assert.deepEqual(
    selecionada.passos.map((item) => item.tempo),
    ["0:38", "1:22", "2:08", "2:50", "3:32", "4:10"],
  );
});

test("lado inimigo é sempre o oposto do lado do usuário", () => {
  assert.equal(Tracking.ladoOposto("blue"), "red");
  assert.equal(Tracking.ladoOposto("red"), "blue");
  assert.equal(Tracking.chaveLado(Tracking.ladoOposto("blue")), "200");
  assert.equal(Tracking.chaveLado(Tracking.ladoOposto("red")), "100");
});

test("leitura de posição cobre antes, durante, transição e depois dos passos", () => {
  const antes = Tracking.leituraPosicao(clearPadrao, "blue", 10000);
  assert.equal(antes.estado, "antes");
  assert.equal(antes.tendencia, "bot");
  assert.equal(antes.proximo.nome, "Red");

  const durante = Tracking.leituraPosicao(clearPadrao, "blue", 60000);
  assert.equal(durante.estado, "quadrante");
  assert.equal(durante.tendencia, "bot");
  assert.equal(durante.anterior.nome, "Red");
  assert.equal(durante.proximo.nome, "Krugs");

  const transicao = Tracking.leituraPosicao(clearPadrao, "blue", 150000);
  assert.equal(transicao.estado, "transicao");
  assert.equal(transicao.tendencia, "centro");
  assert.equal(transicao.de, "bot");
  assert.equal(transicao.para, "top");

  const depois = Tracking.leituraPosicao(clearPadrao, "blue", 300000);
  assert.equal(depois.estado, "depois");
  assert.equal(depois.tendencia, "centro");
  assert.equal(depois.anterior.nome, "Gromp");
});

test("quadrantes mudam conforme o lado do jungler", () => {
  assert.equal(Tracking.quadranteAcampamento("Blue", "blue"), "top");
  assert.equal(Tracking.quadranteAcampamento("Blue", "red"), "bot");
  assert.equal(Tracking.quadranteAcampamento("Red", "blue"), "bot");
  assert.equal(Tracking.quadranteAcampamento("Red", "red"), "top");
});

test("estado dos campos respeita respawn de campo pequeno e buff", () => {
  const aos330 = Object.fromEntries(
    Tracking.estadoCampos(clearPadrao, 210000).map((campo) => [campo.nome, campo]),
  );
  assert.equal(aos330.Red.estado, "morto"); // buff feito aos 0:38, volta aos 5:38
  assert.equal(aos330.Red.respawnEmMs, 338000);
  assert.equal(aos330.Krugs.estado, "morto"); // feito aos 1:22, volta aos 3:37
  assert.equal(aos330.Krugs.respawnEmMs, 217000);
  assert.equal(aos330.Gromp.estado, "vivo"); // ainda não foi feito

  const aos500 = Object.fromEntries(
    Tracking.estadoCampos(clearPadrao, 300000).map((campo) => [campo.nome, campo]),
  );
  assert.equal(aos500.Krugs.estado, "vivo");
  assert.equal(aos500.Red.estado, "morto");
  assert.equal(aos500.Blue.estado, "morto");
});

test("campo fora de uma rota parcial fica sem leitura, sem inventar estado", () => {
  const parcial = [passo("Blue", "0:40", 40000), passo("Gromp", "1:20", 80000), passo("Lobos", "2:00", 120000)];
  const estados = Object.fromEntries(
    Tracking.estadoCampos(parcial, 210000).map((campo) => [campo.nome, campo.estado]),
  );
  assert.equal(estados.Red, "sem-leitura");
  assert.equal(estados.Krugs, "sem-leitura");
  assert.equal(estados.Blue, "morto");
});

test("janela de punição aponta para o lado oposto ou pede cautela no centro", () => {
  assert.deepEqual(Tracking.janelaPunicao("top"), { lado: "bot", tipo: "pressionar-bot" });
  assert.deepEqual(Tracking.janelaPunicao("bot"), { lado: "top", tipo: "pressionar-top" });
  assert.deepEqual(Tracking.janelaPunicao("centro"), { lado: "centro", tipo: "cautela" });
});

test("posição interpolada acompanha o mesmo relógio da animação", () => {
  const pontos = [
    { x: 0, y: 100, tempoMs: 0 },
    { x: 50, y: 50, tempoMs: 100000 },
    { x: 100, y: 0, tempoMs: 200000 },
  ];
  assert.deepEqual(Tracking.posicaoInterpolada(pontos, -1000), { x: 0, y: 100 });
  assert.deepEqual(Tracking.posicaoInterpolada(pontos, 50000), { x: 25, y: 75 });
  assert.deepEqual(Tracking.posicaoInterpolada(pontos, 250000), { x: 100, y: 0 });
});

test("com inimigo selecionado, o slider alcança a leitura dos 5:00", () => {
  assert.equal(Tracking.duracaoAnimacao(clearPadrao, []), 265000);
  assert.equal(Tracking.duracaoAnimacao(clearPadrao, clearPadrao), 300000);
});
