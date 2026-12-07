(function (global) {
  "use strict";

  const HOSTS_IMAGEM = new Set([
    "ddragon.leagueoflegends.com",
    "wiki.leagueoflegends.com",
  ]);

  function escapar(valor) {
    return String(valor ?? "").replace(/[&<>\"']/g, (caractere) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[caractere]));
  }

  function urlImagemSegura(valor, fallback = "assets/logo.svg?v=2") {
    if (typeof valor !== "string") return fallback;
    const url = valor.trim();
    if (!url || /[\u0000-\u0020\\]/.test(url)) return fallback;
    // Caminhos relativos da própria origem são aceitos; protocol-relative
    // (//host) não, porque herdaria um host externo sem passar pela lista.
    if (!/^[a-z][a-z0-9+.-]*:/i.test(url)) {
      return url.startsWith("//") ? fallback : url;
    }
    try {
      const analisada = new URL(url);
      if (analisada.protocol !== "https:" || !HOSTS_IMAGEM.has(analisada.hostname)) {
        return fallback;
      }
      return analisada.href;
    } catch {
      return fallback;
    }
  }

  function numeroSeguro(valor, minimo = 0, maximo = 100) {
    const numero = Number(valor);
    if (!Number.isFinite(numero)) return minimo;
    return Math.min(maximo, Math.max(minimo, numero));
  }

  const api = { escapar, urlImagemSegura, numeroSeguro };
  global.JungleSeguranca = api;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof window !== "undefined" ? window : globalThis);
