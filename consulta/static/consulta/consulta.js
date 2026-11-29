/*
 * Consultar: várias perguntas em sequência sem recarregar a página.
 *
 * O formulário continua sendo um POST normal (sem este script tudo funciona, só que recarregando). Com ele,
 * o envio vai por fetch e o servidor devolve só um pedaço de HTML (cabeçalho X-Consulta-Resultado):
 *   turno  -> uma pergunta com a resposta e as fontes, que entra no topo do histórico;
 *   erro   -> um aviso, mostrado acima do histórico;
 *   indice -> o bloco "Índice semântico" atualizado, que troca o anterior.
 *
 * A chave do Gemini e o histórico vivem só no DOM desta página: nada vai para localStorage, sessionStorage,
 * cookie ou servidor. Fechar, recarregar ou sair da página apaga os dois (inclusive ao entrar no cache de
 * navegação, por isso o pagehide).
 */
(function () {
  "use strict";

  var form = document.getElementById("form-consulta");
  var turnos = document.getElementById("turnos");
  var historico = document.getElementById("historico");
  var erros = document.getElementById("consulta-erro");
  if (!form || !turnos || !historico || !erros || !window.fetch || !window.FormData || !form.requestSubmit) {
    return;
  }

  var pergunta = form.querySelector("textarea");
  var chave = form.querySelector('input[name="gemini_api_key"]');
  var estado = form.querySelector("[data-estado]");
  var consultar = form.querySelector("[data-consultar]");
  var limpar = historico.querySelector("[data-limpar-historico]");
  var notaDaChave = form.querySelector("[data-nota-chave]");
  var ocupado = false;
  // Prazos do fetch (segundos), calculados pelo servidor a partir dos timeouts do Gemini.
  var prazoConsulta = Number(form.getAttribute("data-prazo-consulta")) || 410;
  var prazoIndice = Number(form.getAttribute("data-prazo-indice")) || 340;

  if (notaDaChave) {
    notaDaChave.hidden = false;
  }
  if (turnos.children.length) {
    limpar.hidden = false;
  }

  function elemento(html) {
    var modelo = document.createElement("template");
    modelo.innerHTML = html.trim();
    return modelo.content.firstElementChild;
  }

  // Aviso montado só com textContent: nada do que vem da rede entra aqui como HTML.
  function aviso(titulo, texto) {
    var caixa = document.createElement("div");
    caixa.className = "aviso aviso--erro";
    caixa.setAttribute("role", "alert");
    var forte = document.createElement("strong");
    forte.textContent = titulo;
    var corpo = document.createElement("p");
    corpo.textContent = texto;
    caixa.append(forte, corpo);
    return caixa;
  }

  function mostrarErro(no) {
    erros.replaceChildren(no);
    no.scrollIntoView({ block: "nearest" });
  }

  function travar(botao) {
    botao.setAttribute("data-texto-original", botao.textContent);
    botao.textContent = botao.getAttribute("data-submit-texto") || form.getAttribute("data-submit-texto");
    botao.disabled = true;
    botao.setAttribute("aria-busy", "true");
    if (estado) {
      estado.hidden = false;
    }
  }

  function destravar(botao) {
    botao.textContent = botao.getAttribute("data-texto-original");
    botao.removeAttribute("data-texto-original");
    botao.disabled = false;
    botao.removeAttribute("aria-busy");
    if (estado) {
      estado.hidden = true;
    }
  }

  function tratar(tipo, html) {
    var no = elemento(html);
    if (!no) {
      throw new Error("resposta");
    }
    if (tipo === "turno") {
      erros.replaceChildren();
      // Os turnos anteriores (e as fontes de cada um) se recolhem; só o mais recente chega aberto.
      Array.prototype.forEach.call(turnos.querySelectorAll("details"), function (detalhe) {
        detalhe.open = false;
      });
      turnos.prepend(no);
      historico.hidden = false;
      limpar.hidden = false;
      pergunta.value = "";
      pergunta.dispatchEvent(new Event("input"));
      pergunta.focus();
      no.scrollIntoView({ block: "nearest" });
    } else if (tipo === "indice") {
      erros.replaceChildren();
      var atual = document.getElementById("indice");
      if (atual) {
        atual.replaceWith(no);
      }
      no.scrollIntoView({ block: "nearest" });
    } else {
      mostrarErro(no);
    }
  }

  async function enviar(botao) {
    ocupado = true;
    travar(botao);
    var acao = botao.getAttribute("formaction") || form.getAttribute("action");
    var prazo = botao.getAttribute("formaction") ? prazoIndice : prazoConsulta;
    try {
      var resposta = await fetch(acao, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Consulta-Fragmento": "1" },
        credentials: "same-origin",
        signal: window.AbortSignal && AbortSignal.timeout ? AbortSignal.timeout(prazo * 1000) : undefined,
      });
      var tipo = resposta.headers.get("X-Consulta-Resultado");
      if (!resposta.ok || !tipo) {
        // Sem o cabeçalho, quem respondeu foi outra página (em geral o login, com a sessão vencida).
        throw new Error(resposta.redirected ? "sessao" : "resposta");
      }
      tratar(tipo, await resposta.text());
    } catch (falha) {
      if (falha && falha.message === "sessao") {
        mostrarErro(aviso("Sua sessão expirou", "Recarregue a página e entre de novo. O histórico e a chave desta página serão apagados."));
      } else if (falha && falha.name === "TimeoutError") {
        mostrarErro(aviso("A resposta demorou demais", "O servidor passou do prazo desta tela e pode ainda estar processando. Espere um pouco antes de tentar de novo (recarregar a página apaga o histórico e a chave)."));
      } else {
        mostrarErro(aviso("Não foi possível concluir", "Verifique a conexão e tente de novo. Se continuar, recarregue a página (o histórico e a chave serão apagados)."));
      }
    } finally {
      destravar(botao);
      ocupado = false;
    }
  }

  // Captura no document: roda antes do bloqueio de clique duplo de documentos.js, que não deve agir aqui.
  document.addEventListener("submit", function (evento) {
    if (evento.target !== form) {
      return;
    }
    evento.preventDefault();
    evento.stopPropagation();
    if (ocupado) {
      return;
    }
    var botao = evento.submitter && evento.submitter.tagName === "BUTTON" ? evento.submitter : consultar;
    enviar(botao);
  }, true);

  // Enter envia; Shift+Enter quebra a linha.
  pergunta.addEventListener("keydown", function (evento) {
    if (evento.key === "Enter" && !evento.shiftKey && !evento.isComposing) {
      evento.preventDefault();
      if (!ocupado) {
        form.requestSubmit(consultar);
      }
    }
  });

  limpar.addEventListener("click", function () {
    turnos.replaceChildren();
    historico.hidden = true;
    limpar.hidden = true;
    pergunta.focus();
  });

  window.addEventListener("pagehide", function () {
    turnos.replaceChildren();
    historico.hidden = true;
    limpar.hidden = true;
    chave.value = "";
  });
})();

// Contador de caracteres da pergunta, em tempo real (não depende do envio por fetch).
(function () {
  "use strict";

  var campo = document.querySelector("#form-consulta textarea");
  var contagem = document.querySelector("[data-contagem]");
  if (!campo || !contagem) {
    return;
  }
  var atual = contagem.querySelector("[data-contagem-atual]");
  var limite = Number(contagem.getAttribute("data-limite"));

  function atualizar() {
    var tamanho = campo.value.length;
    atual.textContent = String(tamanho);
    contagem.classList.toggle("contagem--alerta", tamanho >= limite * 0.9 && tamanho < limite);
    contagem.classList.toggle("contagem--limite", tamanho >= limite);
  }

  campo.addEventListener("input", atualizar);
  atualizar();
})();
