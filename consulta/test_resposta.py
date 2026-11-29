"""Formatação do texto do Gemini: Markdown básico, links para as contas citadas e nenhum HTML vindo do modelo."""

from django.test import SimpleTestCase

from .templatetags.resposta import formatar_resposta


class FormatarRespostaTests(SimpleTestCase):
    def test_nunca_deixa_passar_html_do_modelo(self):
        html = formatar_resposta('<script>alert(1)</script> <b>x</b> <a href="javascript:0">y</a>')
        self.assertNotIn("<script", html)
        self.assertNotIn("<b>", html)
        self.assertNotIn("<a href=\"javascript", html)
        self.assertIn("&lt;script&gt;", html)

    def test_lista_com_asteriscos_e_negrito_como_na_resposta_real(self):
        texto = (
            "Com base nos dados:\n\n"
            "* **Movimento #189**: R$ 1.432,00\n"
            "* **Movimento #171**: R$ 1.432,00\n\n"
            "O total é de **R$ 7.160,00**."
        )
        html = formatar_resposta(texto, {189})
        self.assertEqual(html.count("<li>"), 2)
        self.assertIn("<ul>", html)
        self.assertIn("<strong>Movimento ", html)
        self.assertIn("<strong>R$ 7.160,00</strong>", html)
        self.assertNotIn("**", html)
        self.assertNotIn("<li>* ", html)

    def test_lista_numerada_e_quebra_de_linha_simples(self):
        html = formatar_resposta("1. primeiro\n2. segundo\n\nlinha um\nlinha dois")
        self.assertIn("<ol><li>primeiro</li><li>segundo</li></ol>", html)
        self.assertIn("<p>linha um<br>linha dois</p>", html)

    def test_lista_numerada_separada_por_linhas_em_branco_nao_reinicia_a_numeracao(self):
        html = formatar_resposta("1. primeiro\n\n2. segundo\n\n3. terceiro\n\nFim.")
        self.assertEqual(html, "<ol><li>primeiro</li><li>segundo</li><li>terceiro</li></ol><p>Fim.</p>")

    def test_lista_com_marcadores_separada_por_linha_em_branco_continua_uma_so(self):
        html = formatar_resposta("* a\n\n* b")
        self.assertEqual(html, "<ul><li>a</li><li>b</li></ul>")

    def test_linha_em_branco_antes_de_paragrafo_ou_de_outro_tipo_de_lista_fecha_a_lista(self):
        self.assertEqual(
            formatar_resposta("1. a\n\ntexto\n\n2. b"),
            '<ol><li>a</li></ol><p>texto</p><ol start="2"><li>b</li></ol>',
        )
        self.assertEqual(formatar_resposta("1. a\n\n* b"), "<ol><li>a</li></ol><ul><li>b</li></ul>")

    def test_lista_numerada_que_nao_comeca_em_um_usa_start(self):
        self.assertEqual(formatar_resposta("3. c\n4. d"), '<ol start="3"><li>c</li><li>d</li></ol>')

    def test_linha_recuada_continua_o_item(self):
        html = formatar_resposta("1. **Ração**\n   R$ 10,00 em 01/11\n2. Sal")
        self.assertEqual(
            html,
            "<ol><li><strong>Ração</strong><br>R$ 10,00 em 01/11</li><li>Sal</li></ol>",
        )

    def test_negrito_com_italico(self):
        self.assertEqual(formatar_resposta("***Atenção*** agora"), "<p><strong><em>Atenção</em></strong> agora</p>")

    def test_so_vira_link_o_numero_de_conta_que_e_fonte(self):
        html = formatar_resposta("Veja #189 e #5.", {189})
        self.assertIn('<a href="/financeiro/contas/189/" target="_blank" rel="noopener noreferrer">#189</a>', html)
        self.assertIn("e #5.", html)
        self.assertNotIn('href="/financeiro/contas/5/"', html)

    def test_entidade_de_apostrofo_nao_vira_link(self):
        html = formatar_resposta("d'água #39 e it's", {39})
        self.assertEqual(html.count("<a "), 1)
        self.assertIn("d&#x27;água", html)

    def test_asterisco_solto_nao_vira_italico(self):
        html = formatar_resposta("2 * 3 * 4 = 24 e *ênfase*")
        self.assertIn("2 * 3 * 4 = 24", html)
        self.assertIn("<em>ênfase</em>", html)

    def test_texto_vazio(self):
        self.assertEqual(formatar_resposta(""), "")
        self.assertEqual(formatar_resposta(None), "")
