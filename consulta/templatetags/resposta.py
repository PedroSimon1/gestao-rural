"""Formata o texto escrito pelo Gemini para a tela.

O texto é escapado primeiro; só depois entram tags fixas (parágrafos, listas, negrito, itálico)
e links para as contas citadas. O Gemini nunca injeta HTML.
"""

import re

from django.template import Library
from django.urls import reverse
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = Library()

_ITEM = re.compile(r"^\s*(\*|-|•|\d+[.)])\s+(.+)$")
_NEGRITO = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_ITALICO = re.compile(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])")
# O "(?<![&\w])" evita casar o "#39" de entidades como &#39;.
_CONTA = re.compile(r"(?<![&\w])#(\d+)\b")


def _em_linha(texto, ids_citaveis):
    texto = _NEGRITO.sub(r"<strong>\1</strong>", texto)
    texto = _ITALICO.sub(r"<em>\1</em>", texto)

    def link(achado):
        numero = int(achado.group(1))
        if numero not in ids_citaveis:
            return achado.group(0)
        url = reverse("conta_detalhe", args=[numero])
        return f'<a href="{url}" target="_blank" rel="noopener noreferrer">#{numero}</a>'

    return _CONTA.sub(link, texto)


def formatar_resposta(texto, ids_citaveis=frozenset()):
    """Markdown básico → HTML seguro. `#id` vira link só se o id estiver em `ids_citaveis`."""
    html, paragrafo, lista = [], [], None

    def fechar_paragrafo():
        if paragrafo:
            html.append("<p>" + "<br>".join(paragrafo) + "</p>")
            paragrafo.clear()

    def fechar_lista():
        nonlocal lista
        if lista:
            tag, itens = lista
            html.append(f"<{tag}>" + "".join(f"<li>{item}</li>" for item in itens) + f"</{tag}>")
            lista = None

    for linha in escape(texto or "").split("\n"):
        if not linha.strip():
            fechar_paragrafo()
            fechar_lista()
            continue
        item = _ITEM.match(linha)
        if item:
            fechar_paragrafo()
            tag = "ol" if item.group(1)[0].isdigit() else "ul"
            if lista and lista[0] != tag:
                fechar_lista()
            lista = lista or (tag, [])
            lista[1].append(_em_linha(item.group(2), ids_citaveis))
        else:
            fechar_lista()
            paragrafo.append(_em_linha(linha.strip(), ids_citaveis))
    fechar_paragrafo()
    fechar_lista()
    return "".join(html)


@register.simple_tag
def resposta_formatada(texto, fontes):
    # Seguro: formatar_resposta escapa o texto antes de montar qualquer tag.
    return mark_safe(formatar_resposta(texto, {fonte.movimento_id for fonte in fontes}))
