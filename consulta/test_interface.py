"""Tela /consulta/: formulário, resposta com fontes, erros, sigilo da chave e acesso."""

import logging
import re
from unittest import mock

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from agents.gemini_client import GeminiAPIError
from usuarios.testing import CREDENCIAIS_TESTE, autenticar_demo

from .test_servico import ClienteFalso
from .test_texto import DadosConsulta

CHAVE = "chave-sentinela-tela-consulta-9f3a"
PERGUNTA = "Quanto gastei com sal mineral?"


def _dados(**alteracoes):
    return {"pergunta": PERGUNTA, "modo": "simples", "gemini_api_key": CHAVE, **alteracoes}


@override_settings(**CREDENCIAIS_TESTE)
class TelaConsultaTests(DadosConsulta, TestCase):
    def setUp(self):
        super().setUp()
        autenticar_demo(self.client)
        self.url = reverse("consulta")

    def post(self, cliente=None, **alteracoes):
        cliente = cliente or ClienteFalso("Gastou R$ 1.250,40 (#1).")
        with mock.patch("consulta.servico.GeminiClient", return_value=cliente) as fabrica:
            resposta = self.client.post(self.url, _dados(**alteracoes))
        self.fabrica = fabrica
        return resposta

    def test_rota(self):
        self.assertEqual(self.url, "/consulta/")

    def test_get_mostra_formulario_e_trava_de_envio(self):
        resposta = self.client.get(self.url)
        html = resposta.content.decode()
        self.assertEqual(resposta.status_code, 200)
        self.assertRegex(html, r'<form\b[^>]*method="post"[^>]*data-submit-lock')
        self.assertContains(resposta, "<textarea", status_code=200)
        self.assertRegex(html, r'<input type="password"[^>]*name="gemini_api_key"|name="gemini_api_key"[^>]*type="password"')
        self.assertRegex(html, r'<input[^>]*name="gemini_api_key"[^>]*autocomplete="off"')
        self.assertNotRegex(html, r'name="gemini_api_key"[^>]*\bvalue=')
        self.assertContains(resposta, 'name="modo"')
        self.assertNotContains(resposta, "Fontes consultadas")

    def test_get_reune_pergunta_forma_de_busca_e_chave_no_mesmo_bloco(self):
        html = self.client.get(self.url).content.decode()
        inicio = html.index('aria-label="Fazer uma pergunta"')
        bloco = html[inicio:html.index("</section>", inicio)]
        for trecho in ("<textarea", 'name="modo"', 'name="gemini_api_key"', ">Consultar</button>", "cartao--destaque"):
            self.assertIn(trecho, html[inicio - 60:inicio + len(bloco)])
        self.assertEqual(html.count(">Consultar</button>"), 1)
        self.assertEqual(html.count('name="gemini_api_key"'), 1)
        self.assertRegex(bloco, r'<textarea[^>]*placeholder="Escreva sua pergunta aqui…')
        self.assertNotIn("Como funciona", html)
        # Cada forma de busca traz o seu texto, ligado ao rádio por aria-describedby.
        for codigo in ("simples", "semantico"):
            self.assertRegex(html, rf'<input type="radio" name="modo" value="{codigo}"[^>]*aria-describedby="id_modo_\d_descricao"')
        self.assertIn("Procura as palavras da sua pergunta", html)
        self.assertIn("Procura pelo sentido da pergunta", html)
        # O índice vem depois, sempre aberto e sem repetir o botão de consulta.
        self.assertLess(html.index("Fazer uma pergunta"), html.index("Índice semântico"))
        self.assertIn("Não responde perguntas", html)

    def test_post_valido_mostra_resposta_escapada_com_quebras_e_fontes_com_link(self):
        racao = self.criar_nota(descricao="Sal mineral")
        cliente = ClienteFalso("Total <b>R$ 1.250,40</b>\nsegunda linha (#%d)" % racao.pk)

        resposta = self.post(cliente)

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Total &lt;b&gt;R$ 1.250,40&lt;/b&gt;<br>segunda linha")
        self.assertNotContains(resposta, "<b>R$ 1.250,40</b>")
        self.assertContains(resposta, "Fontes consultadas")
        self.assertContains(resposta, f'<a href="{reverse("conta_detalhe", args=[racao.pk])}" target="_blank" rel="noopener noreferrer">')
        for trecho in (f"Conta a pagar #{racao.pk}</a>", "Fornecedor Teste", "R$ 1.250,40"):
            self.assertContains(resposta, trecho)
        self.assertContains(resposta, "sal (itens)")
        self.assertContains(resposta, "pontuação 4")
        self.assertContains(resposta, "Busca simples")
        self.fabrica.assert_called_once_with(api_key=CHAVE)

    def test_resposta_e_fontes_ficam_no_mesmo_bloco_abaixo_da_pergunta(self):
        racao = self.criar_nota(descricao="Sal mineral")
        resposta = self.post(ClienteFalso("Gastou R$ 1.250,40 (#%d)." % racao.pk))
        html = resposta.content.decode()
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("Resposta do Gemini", html)
        self.assertIn("1 conta consultada", html)
        self.assertIn('<span class="etiqueta">Busca simples', html)
        self.assertIn('<ol class="fontes">', html)
        self.assertNotIn("<meter", html)
        self.assertIn("Pontuação é quantos termos da pergunta", html)
        inicio = html.index('<details class="turno"')
        bloco = html[inicio:html.index("</details>", inicio)]
        self.assertIn('Fontes consultadas <span class="contador">1</span>', bloco)
        self.assertLess(html.index("Fazer uma pergunta"), inicio)
        self.assertLess(inicio, html.index("Índice semântico"))

    def test_pergunta_permanece_no_campo_e_chave_nao(self):
        self.criar_nota()
        resposta = self.post()
        self.assertRegex(resposta.content.decode(), r"<textarea[^>]*>\s*" + re.escape(PERGUNTA) + r"\s*</textarea>")
        self.assertNotContains(resposta, CHAVE)

    def test_contador_de_caracteres_mostra_o_limite_e_o_tamanho_da_pergunta(self):
        html = self.client.get(self.url).content.decode()
        self.assertRegex(html, r'<p class="contagem" data-contagem data-limite="500"><strong data-contagem-atual>0</strong> / 500 caracteres</p>')
        self.assertRegex(html, r'<textarea[^>]*maxlength="500"')
        self.criar_nota()
        html = self.post(pergunta="a" * 37).content.decode()
        self.assertIn("<strong data-contagem-atual>37</strong> / 500 caracteres", html)

    def test_quebras_de_linha_contam_uma_vez_como_no_contador_da_tela(self):
        self.criar_nota()
        # 499 caracteres para o navegador; com \r\n no envio seriam 549 e passariam do limite.
        pergunta = "a" * 200 + "\r\n" * 50 + "b" * 249
        resposta = self.post(pergunta=pergunta)
        self.assertNotContains(resposta, "no máximo 500 caracteres")
        self.fabrica.assert_called_once()

    def test_campos_obrigatorios_e_limites_nao_chamam_o_servico(self):
        self.criar_nota()
        casos = (
            ({"pergunta": ""}, "Digite a pergunta."),
            ({"pergunta": "   "}, "Digite a pergunta."),
            ({"gemini_api_key": ""}, "Informe a Gemini API Key."),
            ({"gemini_api_key": "x" * 257}, "no máximo 256 caracteres"),
            ({"pergunta": "a" * 501}, "no máximo 500 caracteres"),
            ({"modo": "inexistente"}, "forma de busca válida"),
            ({"modo": ""}, "Escolha uma forma de busca."),
        )
        for alteracao, mensagem in casos:
            with self.subTest(alteracao={k: v[:10] for k, v in alteracao.items()}):
                resposta = self.post(**alteracao)
                self.assertEqual(resposta.status_code, 200)
                self.assertContains(resposta, mensagem)
                self.assertNotContains(resposta, "Fontes consultadas")
                self.fabrica.assert_not_called()

    def test_erro_do_servico_aparece_como_alerta_sem_detalhes_e_mantem_a_pergunta(self):
        self.criar_nota()
        cliente = ClienteFalso(erro=GeminiAPIError("detalhe-interno-tela", status_code=429))
        with self.assertLogs("consulta.servico", "WARNING"):
            resposta = self.post(cliente)
        self.assertContains(resposta, 'role="alert"')
        self.assertContains(resposta, "limite de uso da Gemini API Key")
        self.assertNotContains(resposta, "detalhe-interno-tela")
        self.assertContains(resposta, PERGUNTA)
        self.assertNotContains(resposta, "Fontes consultadas")

    def test_sem_dados_mostra_mensagem_sem_chamar_o_gemini(self):
        resposta = self.post()
        self.assertContains(resposta, "Ainda não há contas cadastradas")
        self.fabrica.assert_not_called()

    def test_chave_ausente_do_html_do_contexto_da_sessao_e_dos_logs(self):
        self.criar_nota()
        registros = []
        captura = logging.Handler(level=logging.DEBUG)
        captura.emit = lambda registro: registros.append(registro.getMessage())
        raiz = logging.getLogger()
        nivel_anterior = raiz.level
        raiz.addHandler(captura)
        raiz.setLevel(logging.DEBUG)
        self.addCleanup(raiz.setLevel, nivel_anterior)
        self.addCleanup(raiz.removeHandler, captura)

        cenarios = (
            ClienteFalso("Resposta qualquer"),
            ClienteFalso(erro=GeminiAPIError("falha", status_code=401)),
        )
        for cliente in cenarios:
            with self.subTest(erro=repr(cliente.erro)):
                resposta = self.post(cliente)
                self.assertNotContains(resposta, CHAVE)
                self.assertNotIn(CHAVE, repr(dict(self.client.session)))
                formulario = resposta.context["form"]
                self.assertNotIn(CHAVE, repr(formulario.data))
                self.assertNotIn("gemini_api_key", formulario.cleaned_data)
                for contexto in resposta.context:
                    self.assertNotIn(CHAVE, repr(contexto.flatten()))
                self.assertNotIn(CHAVE, repr(dict(resposta.headers)))
                self.assertNotIn(CHAVE, repr(dict(resposta.cookies)))
        self.assertTrue(registros)
        self.assertNotIn(CHAVE, "\n".join(registros))
        self.assertNotIn(PERGUNTA, "\n".join(registros))

    def test_chave_invalida_na_validacao_tambem_nao_volta_no_html(self):
        resposta = self.post(pergunta="", gemini_api_key=CHAVE)
        self.assertContains(resposta, "Digite a pergunta.")
        self.assertNotContains(resposta, CHAVE)

    def test_formulario_invalido_nao_leva_a_chave_ao_contexto(self):
        for dados in ({"pergunta": ""}, {"modo": "inexistente"}):
            with self.subTest(dados=dados):
                resposta = self.post(gemini_api_key=CHAVE, **dados)
                formulario = resposta.context["form"]
                self.assertFalse(formulario.is_valid())
                self.assertNotIn("gemini_api_key", formulario.cleaned_data)
                self.assertNotIn(CHAVE, repr(formulario.data))
                for contexto in resposta.context:
                    self.assertNotIn(CHAVE, repr(contexto.flatten()))

    def test_sem_login_redireciona_ao_login_sem_chamar_o_servico(self):
        anonimo = Client()
        with mock.patch("consulta.servico.GeminiClient") as fabrica:
            for metodo in (anonimo.get, anonimo.post):
                with self.subTest(metodo=metodo.__name__):
                    resposta = metodo(self.url)
                    self.assertRedirects(resposta, reverse("login"), fetch_redirect_response=False)
        fabrica.assert_not_called()

    def test_metodos_fora_de_get_e_post_sao_recusados(self):
        for metodo in ("put", "patch", "delete"):
            with self.subTest(metodo=metodo):
                self.assertEqual(getattr(self.client, metodo)(self.url).status_code, 405)

    def test_menu_marca_consultar_como_pagina_atual(self):
        html = self.client.get(self.url).content.decode()
        self.assertEqual(re.findall(r'<a href="[^"]+" aria-current="page">([^<]+)</a>', html), ["Consultar"])
        self.assertIn(f'<a href="{self.url}" aria-current="page">Consultar</a>', html)
        outra = self.client.get(reverse("contas")).content.decode()
        self.assertIn(f'<a href="{self.url}">Consultar</a>', outra)


@override_settings(**CREDENCIAIS_TESTE)
class ChatSemRecarregarTests(DadosConsulta, TestCase):
    """Respostas em fragmento para o consulta.js: um turno, um erro ou o índice, nunca a página inteira."""

    def setUp(self):
        super().setUp()
        autenticar_demo(self.client)
        self.url = reverse("consulta")

    def post(self, cliente=None, **alteracoes):
        cliente = cliente or ClienteFalso("Gastou R$ 1.250,40 (#1).")
        with mock.patch("consulta.servico.GeminiClient", return_value=cliente) as fabrica:
            resposta = self.client.post(self.url, _dados(**alteracoes), headers={"X-Consulta-Fragmento": "1"})
        self.fabrica = fabrica
        return resposta

    def test_pagina_carrega_o_script_e_os_pontos_de_encaixe_do_historico(self):
        html = self.client.get(self.url).content.decode()
        self.assertIn("consulta/consulta.js", html)
        for ponto in ('id="turnos"', 'id="consulta-erro"', "data-limpar-historico", "data-consultar", 'id="historico"'):
            self.assertIn(ponto, html)
        self.assertRegex(html, r'<section class="historico" id="historico"[^>]* hidden')

    def test_pergunta_vira_um_turno_sem_a_pagina_inteira_e_sem_a_chave(self):
        racao = self.criar_nota(descricao="Sal mineral")
        resposta = self.post(ClienteFalso("Gastou R$ 1.250,40 (#%d)." % racao.pk))
        html = resposta.content.decode()
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta["X-Consulta-Resultado"], "turno")
        self.assertTrue(html.lstrip().startswith('<details class="turno" data-turno open'))
        self.assertNotIn("<html", html)
        self.assertNotIn("Índice semântico", html)
        self.assertNotIn(CHAVE, html)
        self.assertIn(f"Você perguntou</span><span class=\"turno__texto\">{PERGUNTA}</span>", html)
        self.assertIn("Resposta do Gemini", html)
        self.assertIn(f'href="{reverse("conta_detalhe", args=[racao.pk])}" target="_blank"', html)
        self.fabrica.assert_called_once_with(api_key=CHAVE)

    def test_pergunta_do_usuario_e_escapada_no_turno(self):
        self.criar_nota(descricao="Sal mineral")
        html = self.post(pergunta="<img src=x onerror=alert(1)> sal").content.decode()
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt; sal", html)

    def test_erro_do_gemini_vira_aviso_sem_detalhes_internos(self):
        self.criar_nota()
        cliente = ClienteFalso(erro=GeminiAPIError("detalhe-interno-tela", status_code=429))
        with self.assertLogs("consulta.servico", "WARNING"):
            resposta = self.post(cliente)
        html = resposta.content.decode()
        self.assertEqual(resposta["X-Consulta-Resultado"], "erro")
        self.assertIn('role="alert"', html)
        self.assertIn("A consulta não foi concluída", html)
        self.assertIn("limite de uso da Gemini API Key", html)
        self.assertNotIn("detalhe-interno-tela", html)
        self.assertNotIn('<details class="turno"', html)

    def test_campo_invalido_vira_aviso_e_nao_chama_o_gemini(self):
        self.criar_nota()
        resposta = self.post(pergunta="")
        html = resposta.content.decode()
        self.assertEqual(resposta["X-Consulta-Resultado"], "erro")
        self.assertIn("Confira os campos", html)
        self.assertIn("Digite a pergunta.", html)
        self.fabrica.assert_not_called()

    def test_sem_o_cabecalho_a_resposta_continua_sendo_a_pagina_inteira(self):
        self.criar_nota()
        with mock.patch("consulta.servico.GeminiClient", return_value=ClienteFalso("Resposta (#1).")):
            resposta = self.client.post(self.url, _dados())
        self.assertNotIn("X-Consulta-Resultado", resposta)
        self.assertContains(resposta, "<html")
        self.assertContains(resposta, '<details class="turno"')

    def test_sem_login_o_pedido_de_fragmento_redireciona_ao_login(self):
        anonimo = Client()
        with mock.patch("consulta.servico.GeminiClient") as fabrica:
            resposta = anonimo.post(self.url, _dados(), headers={"X-Consulta-Fragmento": "1"})
        self.assertRedirects(resposta, reverse("login"), fetch_redirect_response=False)
        self.assertNotIn("X-Consulta-Resultado", resposta)
        fabrica.assert_not_called()
