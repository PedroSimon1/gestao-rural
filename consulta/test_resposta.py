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
