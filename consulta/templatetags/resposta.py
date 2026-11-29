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

_ITEM = re.compile(r"^\s*(?:(\*|-|•)|(\d{1,6})[.)])\s+(.+)$")
_CONTINUACAO = re.compile(r"^(?: {2,}|\t)\S")
_NEGRITO_ITALICO = re.compile(r"\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*")
_NEGRITO = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_ITALICO = re.compile(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])")
# O "(?<![&\w])" evita casar o "#39" de entidades como &#39;.
_CONTA = re.compile(r"(?<![&\w])#(\d+)\b")


def _em_linha(texto, ids_citaveis):
    texto = _NEGRITO_ITALICO.sub(r"<strong><em>\1</em></strong>", texto)
    texto = _NEGRITO.sub(r"<strong>\1</strong>", texto)
    texto = _ITALICO.sub(r"<em>\1</em>", texto)

    def link(achado):
        numero = int(achado.group(1))
        if numero not in ids_citaveis:
            return achado.group(0)
        url = reverse("conta_detalhe", args=[numero])
        return f'<a href="{url}" target="_blank" rel="noopener noreferrer">#{numero}</a>'

    return _CONTA.sub(link, texto)


def _tag_do_item(item):
    return "ol" if item.group(2) else "ul"


def _proximo_item_e_da_lista(linhas, tag):
    """Se a próxima linha não vazia é item do mesmo tipo, a lista continua depois de linhas em branco."""
    for linha in linhas:
        if linha.strip():
            item = _ITEM.match(linha)
            return bool(item) and _tag_do_item(item) == tag
    return False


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
            tag, itens, inicio = lista
            abertura = f'<ol start="{inicio}">' if tag == "ol" and inicio != 1 else f"<{tag}>"
            html.append(abertura + "".join(f"<li>{item}</li>" for item in itens) + f"</{tag}>")
            lista = None

    linhas = escape(texto or "").split("\n")
    for posicao, linha in enumerate(linhas):
        if not linha.strip():
            fechar_paragrafo()
            # O Gemini costuma separar os itens por linha em branco: a numeração não pode reiniciar.
            if lista and not _proximo_item_e_da_lista(linhas[posicao + 1:], lista[0]):
                fechar_lista()
            continue
        item = _ITEM.match(linha)
        if item:
            fechar_paragrafo()
            tag = _tag_do_item(item)
            if lista and lista[0] != tag:
                fechar_lista()
            lista = lista or (tag, [], int(item.group(2) or 0))
            lista[1].append(_em_linha(item.group(3), ids_citaveis))
        elif lista and _CONTINUACAO.match(linha):
            # Linha recuada logo após um item continua o mesmo item.
            lista[1][-1] += "<br>" + _em_linha(linha.strip(), ids_citaveis)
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
