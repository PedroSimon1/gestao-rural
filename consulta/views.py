from django.shortcuts import render
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods

from usuarios.demo import demo_login_required

from .forms import ConsultaForm, IndiceForm
from .servico import (
    MODO_SIMPLES, MODOS, ConsultaError, atualizar_indice_com_chave, consultar, descrever_atualizacao,
    prazo_da_atualizacao, prazo_da_consulta, situacao_do_indice,
)

# Com este cabeçalho, o script da tela (consulta.js) recebe só um pedaço de HTML, sem recarregar a página;
# o cabeçalho de volta diz qual pedaço veio: "turno", "erro" ou "indice". Sem ele, a página inteira.
PEDIDO_DE_FRAGMENTO = "X-Consulta-Fragmento"
TIPO_DO_FRAGMENTO = "X-Consulta-Resultado"


def _retirar_chave(form):
    """O formulário vai ao template: a chave sai dele antes, mesmo com erros de validação."""
    valido = form.is_valid()
    # Com outro campo inválido, a chave (se válida) continua em cleaned_data: sai de lá também.
    chave = form.cleaned_data.pop("gemini_api_key", None)
    form.data = form.data.copy()
    form.data.pop("gemini_api_key", None)
    return chave if valido else None


def _mensagens(form):
    return " ".join(mensagem for erros in form.errors.values() for mensagem in erros)


def _quer_fragmento(request):
    return request.headers.get(PEDIDO_DE_FRAGMENTO) == "1"


def _fragmento(request, template, contexto, tipo):
    resposta = render(request, template, contexto)
    resposta[TIPO_DO_FRAGMENTO] = tipo
    return resposta


def _pagina(request, contexto):
    contexto.setdefault("form", ConsultaForm())
    contexto.setdefault("indice", situacao_do_indice())
    # Prazos (s) do fetch do consulta.js, calculados a partir dos timeouts do Gemini.
    contexto.setdefault("prazos", {"consulta": prazo_da_consulta(), "indice": prazo_da_atualizacao()})
    return render(request, "consulta/consulta.html", contexto)


@sensitive_post_parameters("gemini_api_key")
@demo_login_required
@require_http_methods(["GET", "POST"])
@sensitive_variables("form", "dados", "chave")
def consulta(request):
    """Pergunta em linguagem natural; a chave vale só nesta requisição e nunca vai ao contexto."""
    contexto = {"resposta": None, "erro": None}
    if request.method == "POST":
        form = ConsultaForm(request.POST)
        chave = _retirar_chave(form)
        if form.is_valid():
            dados = form.cleaned_data
            try:
                contexto["resposta"] = consultar(dados["pergunta"], dados["modo"], chave)
            except ConsultaError as exc:
                contexto["erro"] = exc.mensagem
            else:
                contexto["modo_rotulo"] = MODOS[contexto["resposta"].modo].rotulo
        if _quer_fragmento(request):
            if contexto["resposta"] is not None:
                return _fragmento(request, "consulta/_turno.html", {
                    "resposta": contexto["resposta"], "modo_rotulo": contexto["modo_rotulo"],
                }, "turno")
            if contexto["erro"]:
                erro = {"titulo": "A consulta não foi concluída", "texto": contexto["erro"]}
            else:
                erro = {"titulo": "Confira os campos", "texto": _mensagens(form)}
            return _fragmento(request, "consulta/_erro.html", erro, "erro")
        contexto["form"] = form
    return _pagina(request, contexto)


@sensitive_post_parameters("gemini_api_key")
@demo_login_required
@require_http_methods(["POST"])
@sensitive_variables("form", "chave")
def consulta_indice(request):
    """Indexa os movimentos fora do índice, lote a lote; a chave vale só nesta requisição e nunca vai ao contexto."""
    contexto = {"resposta": None, "erro": None, "indice_mensagem": None, "indice_erro": None}
    form = IndiceForm(request.POST)
    chave = _retirar_chave(form)
    if form.is_valid():
        antes = situacao_do_indice()
        try:
            depois = atualizar_indice_com_chave(chave)
        except ConsultaError as exc:
            contexto["indice_erro"] = exc.mensagem
            # Os lotes anteriores à falha já foram gravados: mostra o que entrou.
            atual = situacao_do_indice()
            if antes and atual and atual.indexados > antes.indexados:
                contexto["indice"] = atual
                contexto["indice_mensagem"] = descrever_atualizacao(antes, atual)
        else:
            contexto["indice"] = depois
            contexto["indice_mensagem"] = descrever_atualizacao(antes, depois)
    else:
        contexto["indice_erro"] = _mensagens(form)
    if _quer_fragmento(request):
        contexto.setdefault("indice", situacao_do_indice())
        return _fragmento(request, "consulta/_indice.html", contexto, "indice")
    # O botão "Atualizar índice" envia o mesmo formulário da pergunta: devolve o que o usuário já tinha digitado.
    modo = request.POST.get("modo")
    contexto["form"] = ConsultaForm(initial={
        "pergunta": request.POST.get("pergunta", ""),
        "modo": modo if modo in MODOS else MODO_SIMPLES,
    })
    return _pagina(request, contexto)
