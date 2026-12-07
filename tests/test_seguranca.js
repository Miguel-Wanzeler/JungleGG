const assert = require("node:assert/strict");
const test = require("node:test");

const Seguranca = require("../frontend/js/seguranca.js");

test("escapa HTML e aspas", () => {
  assert.equal(
    Seguranca.escapar(`<img src=x onerror="alert('x')">`),
    "&lt;img src=x onerror=&quot;alert(&#39;x&#39;)&quot;&gt;",
  );
});

test("aceita apenas imagens relativas ou de hosts permitidos", () => {
  assert.equal(
    Seguranca.urlImagemSegura("https://ddragon.leagueoflegends.com/cdn/img/item/1.png"),
    "https://ddragon.leagueoflegends.com/cdn/img/item/1.png",
  );
  assert.equal(Seguranca.urlImagemSegura("assets/logo.svg?v=2"), "assets/logo.svg?v=2");
  assert.equal(Seguranca.urlImagemSegura("javascript:alert(1)"), "assets/logo.svg?v=2");
  assert.equal(Seguranca.urlImagemSegura("//evil.example/x.png"), "assets/logo.svg?v=2");
  assert.equal(Seguranca.urlImagemSegura("https://evil.example/x.png"), "assets/logo.svg?v=2");
});

test("número seguro limita valores inválidos e fora da faixa", () => {
  assert.equal(Seguranca.numeroSeguro("50"), 50);
  assert.equal(Seguranca.numeroSeguro("invalido"), 0);
  assert.equal(Seguranca.numeroSeguro(999), 100);
  assert.equal(Seguranca.numeroSeguro(-5), 0);
});
