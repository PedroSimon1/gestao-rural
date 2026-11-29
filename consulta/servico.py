"""Consulta em linguagem natural: recupera movimentos, monta o contexto e pede a resposta ao Gemini.

A consulta não grava nada; só "Atualizar índice" grava (vetores). A pergunta, o contexto
e a chave existem só durante a chamada e nunca vão para logs; os registros daqui trazem
apenas o código do erro.
"""

import logging
import time
from dataclasses import dataclass
from typing import Callable

from django.conf import settings
from django.views.decorators.debug import sensitive_variables

from agents.gemini_client import (
    GeminiAPIError, GeminiClient, GeminiConfiguracaoError, GeminiError,
    GeminiRespostaInvalidaError, GeminiTimeoutError,
)
from agents.rag.agent import AgenteRag
from financeiro.models import MovimentoConta, TipoMovimento
from financeiro.templatetags.moeda import moeda

from . import indexacao, recuperacao_simples, recuperacao_vetorial
from .fontes import Fonte
from .indexacao import ConfiguracaoDoIndiceError, SituacaoIndice
from .texto import carregar_movimentos, montar_contexto

logger = logging.getLogger(__name__)

MODO_SIMPLES = "simples"
MODO_SEMANTICO = "semantico"

# Teto de tempo de um clique em "Atualizar índice": a repetição dos lotes para entre um lote e
# outro ao passar disso (o worker é síncrono e único); o que sobrar entra no clique seguinte.
ORCAMENTO_ATUALIZACAO_SEGUNDOS = 120

# Só dimensionam o prazo do navegador (ver prazo_da_consulta e prazo_da_atualizacao).
FOLGA_DO_PRAZO_SEGUNDOS = 30
ESPERA_ENTRE_TENTATIVAS_SEGUNDOS = 5

_STATUS_CHAVE_RECUSADA = frozenset({400, 401, 403})
_STATUS_LIMITE = 429

MENSAGENS = {
    "modo_invalido": "Escolha uma forma de busca válida.",
    "pergunta_vazia": "Digite a pergunta.",
    "configuracao": "A consulta está indisponível por um problema de configuração. Avise a equipe.",
    "sem_dados": "Ainda não há contas cadastradas para consultar.",
    "indice_vazio": (
        "O índice semântico ainda está vazio. Use \"Atualizar índice\" (na seção Índice semântico, "
        "abaixo) e tente de novo, ou consulte pela busca simples."
    ),
    "chave_invalida": "A Gemini API Key foi recusada. Confira se ela está correta e tem permissão de uso.",
    "limite_excedido": "O limite de uso da Gemini API Key foi atingido. Aguarde um pouco e tente novamente.",
    "tempo_esgotado": "O Gemini demorou demais para responder. Tente novamente.",
    "servico_indisponivel": "Não foi possível falar com o Gemini agora. Tente novamente mais tarde.",
    "resposta_invalida": "O Gemini devolveu uma resposta inutilizável. Tente novamente.",
    "indice_ocupado": "Já existe uma atualização do índice em andamento. Aguarde terminar e tente de novo.",
}


class ConsultaError(Exception):
    """Falha da consulta. `mensagem` é segura para exibir na tela."""

    def __init__(self, codigo, mensagem=None):
        mensagem = mensagem or MENSAGENS[codigo]
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem


@dataclass(frozen=True)
class FonteExibida:
    movimento_id: int
    titulo: str
    contraparte: str
    valor: str
    pontuacao: float | None
    motivo: str


@dataclass(frozen=True)
class RespostaConsulta:
    modo: str
    pergunta: str
    resposta: str
    fontes: tuple[FonteExibida, ...]
    aviso: str | None


@dataclass(frozen=True)
class Modo:
    rotulo: str
    # (pergunta, limite, cliente) -> fontes; o cliente só serve às buscas que chamam o Gemini.
    recuperar: Callable[[str, int, GeminiClient], list[Fonte]]
    # (fontes) -> aviso a exibir junto da resposta, ou None. Pode consultar o banco.
    aviso: Callable[[list[Fonte]], str | None]
    # Texto curto e simples que a tela mostra ao lado da opção.
    descricao: str = ""


def _recuperar_simples(pergunta, limite, cliente):
    return recuperacao_simples.recuperar(pergunta, limite)


def _aviso_simples(fontes):
    if fontes and all(fonte.pontuacao == 0 for fonte in fontes):
        return (
            "Nenhuma conta citou os termos da pergunta; a resposta usa as contas mais "
            "recentes e pode não cobrir o que você procura."
        )
    return None


def _recuperar_semantico(pergunta, limite, cliente):
    fontes = recuperacao_vetorial.recuperar(pergunta, cliente, limite)
    if not fontes:
        # Índice vazio: não adianta pedir resposta ao Gemini sem contexto.
        raise _falha("indice_vazio")
    return fontes


def _aviso_semantico(fontes):
    situacao = indexacao.situacao_indice()
    fora = situacao.pendentes + situacao.desatualizados
    if fora == 0:
        return None
    return (
        f"Movimentos ainda fora do índice (novos ou alterados): {fora}. Eles podem ficar de fora "
        "da busca; use \"Atualizar índice\" para incluí-los."
    )


MODOS = {
    MODO_SIMPLES: Modo(
        "Busca simples", _recuperar_simples, _aviso_simples,
        "Procura as palavras da sua pergunta nos fornecedores, itens, categorias e número da nota. "
        "Boa quando você sabe o termo exato (ex.: vacina).",
    ),
    MODO_SEMANTICO: Modo(
        "Busca semântica", _recuperar_semantico, _aviso_semantico,
        "Procura pelo sentido da pergunta, não só pelas palavras (ex.: “alimentação do gado” "
        "encontra ração e sal mineral). Só vê as contas que já estão no índice, mais abaixo.",
    ),
}


def _falha(codigo):
    logger.warning("Consulta falhou (%s).", codigo)
    return ConsultaError(codigo)


def _limite_de_fontes():
    try:
        limite = int(str(settings.RAG_TOP_K).strip())
    except (AttributeError, TypeError, ValueError):
        limite = 0
    if limite < 1:
        raise _falha("configuracao")
    return limite


def _codigo_do_erro_gemini(exc):
    if isinstance(exc, GeminiTimeoutError):
        return "tempo_esgotado"
    if isinstance(exc, GeminiRespostaInvalidaError):
        return "resposta_invalida"
    if isinstance(exc, GeminiAPIError):
        if exc.status_code in _STATUS_CHAVE_RECUSADA:
            return "chave_invalida"
        if exc.status_code == _STATUS_LIMITE:
            return "limite_excedido"
    # Inclui GeminiConfiguracaoError (modelo não configurado) e falhas de rede.
    return "servico_indisponivel"


def _erro_do_gemini(exc):
    # Só o tipo e o status; nunca a mensagem nem a causa, que podem trazer detalhes da API.
    logger.warning(
        "Consulta indisponível (%s, status=%s).",
        type(exc).__name__, getattr(exc, "status_code", None),
    )
    return ConsultaError(_codigo_do_erro_gemini(exc))


def _lote_de_indexacao():
    try:
        lote = int(str(settings.RAG_LOTE_INDEXACAO).strip())
    except (AttributeError, TypeError, ValueError):
        lote = 0
    if lote < 1:
        raise _falha("configuracao")
    return lote


def _inteiro_positivo_ou(valor, padrao):
    try:
        numero = int(str(valor).strip())
    except (TypeError, ValueError):
        return padrao
    return numero if numero >= 1 else padrao


def _pior_chamada_ao_gemini():
    """Segundos da pior chamada: todas as tentativas até o timeout, mais as esperas entre elas.

    Usa os mesmos padrões do GeminiClient (60 s e 3 tentativas); valor inválido cai no padrão, porque
    quem recusa a configuração é o cliente.
    """
    timeout = _inteiro_positivo_ou(getattr(settings, "GEMINI_TIMEOUT_SEGUNDOS", None), 60)
    tentativas = _inteiro_positivo_ou(getattr(settings, "GEMINI_MAX_TENTATIVAS", None), 3)
    return timeout * tentativas + ESPERA_ENTRE_TENTATIVAS_SEGUNDOS * (tentativas - 1)


def prazo_da_consulta() -> int:
    """Prazo (s) do navegador para uma pergunta: duas chamadas ao Gemini (embedding e resposta) no pior caso."""
    return 2 * _pior_chamada_ao_gemini() + FOLGA_DO_PRAZO_SEGUNDOS


def prazo_da_atualizacao() -> int:
    """Prazo (s) do navegador para "Atualizar índice": o orçamento mais um lote que comece no último instante."""
    return ORCAMENTO_ATUALIZACAO_SEGUNDOS + _pior_chamada_ao_gemini() + FOLGA_DO_PRAZO_SEGUNDOS


def _descricao_da_fonte(movimento):
    tipo = "Conta a pagar" if movimento.tipo == TipoMovimento.APAGAR else "Conta a receber"
    return f"{tipo} #{movimento.pk}", movimento.contraparte.razao_social, moeda(movimento.valor_total)


@sensitive_variables("api_key")
def _criar_cliente(api_key):
    try:
        return GeminiClient(api_key=api_key)
    except GeminiConfiguracaoError:
        # A mensagem da exceção nunca contém a chave, mas não é repassada.
        raise _falha("servico_indisponivel") from None


@sensitive_variables("api_key")
def consultar(pergunta: str, modo: str, api_key: str) -> RespostaConsulta:
    """Responde à pergunta com base nos movimentos recuperados pelo `modo` escolhido."""
    estrategia = MODOS.get(modo)
    if estrategia is None:
        raise _falha("modo_invalido")
    pergunta = (pergunta or "").strip()
    if not pergunta:
        raise _falha("pergunta_vazia")
    limite = _limite_de_fontes()
    if not MovimentoConta.objects.exists():
        # Sem dados, não há o que perguntar ao Gemini (nem chave a gastar).
        raise _falha("sem_dados")

    try:
        cliente = _criar_cliente(api_key)
        fontes = estrategia.recuperar(pergunta, limite, cliente)
        movimentos = carregar_movimentos([fonte.movimento_id for fonte in fontes])
        if not movimentos:
            raise _falha("sem_dados")
        texto = AgenteRag(cliente).responder(pergunta, montar_contexto(movimentos))
    except ConsultaError:
        raise
    except ConfiguracaoDoIndiceError:
        raise _falha("configuracao") from None
    except GeminiError as exc:
        raise _erro_do_gemini(exc) from None

    descricoes = {movimento.pk: _descricao_da_fonte(movimento) for movimento in movimentos}
    exibidas = tuple(
        FonteExibida(fonte.movimento_id, *descricoes[fonte.movimento_id], fonte.pontuacao, fonte.motivo)
        for fonte in fontes if fonte.movimento_id in descricoes
    )
    return RespostaConsulta(
        modo=modo, pergunta=pergunta, resposta=texto, fontes=exibidas,
        aviso=estrategia.aviso(fontes),
    )


def situacao_do_indice() -> SituacaoIndice | None:
    """Estado do índice para a tela; None se a configuração do índice for inválida."""
    try:
        return indexacao.situacao_indice()
    except ConfiguracaoDoIndiceError:
        return None


@sensitive_variables("api_key")
def atualizar_indice_com_chave(api_key: str) -> SituacaoIndice:
    """Indexa lote a lote (`RAG_LOTE_INDEXACAO`) o que está fora do índice, até zerar.

    Só uma atualização por vez (trava consultiva do PostgreSQL): a segunda recebe `indice_ocupado`, sem
    chamar o Gemini, em vez de gastar a cota em dobro com os mesmos pendentes.
    Cada lote é gravado por si só: se o Gemini falhar no meio, os lotes já feitos ficam.
    Para sem erro se acabar o tempo (`ORCAMENTO_ATUALIZACAO_SEGUNDOS`) ou se um lote não
    reduzir o que falta; a situação devolvida mostra o que restou.
    """
    lote = _lote_de_indexacao()
    try:
        with indexacao.trava_de_atualizacao() as obtida:
            if not obtida:
                raise _falha("indice_ocupado")
            cliente = _criar_cliente(api_key)
            inicio = time.monotonic()
            faltavam = None
            while True:
                situacao = indexacao.atualizar_indice(cliente, lote)
                faltam = situacao.pendentes + situacao.desatualizados
                if faltam == 0 or (faltavam is not None and faltam >= faltavam):
                    return situacao
                if time.monotonic() - inicio >= ORCAMENTO_ATUALIZACAO_SEGUNDOS:
                    return situacao
                faltavam = faltam
    except ConsultaError:
        raise
    except ConfiguracaoDoIndiceError:
        raise _falha("configuracao") from None
    except GeminiError as exc:
        raise _erro_do_gemini(exc) from None


def descrever_atualizacao(antes: SituacaoIndice | None, depois: SituacaoIndice) -> str:
    """Mensagem do resultado da atualização; `antes` é o estado anterior (None se não era conhecido)."""
    indexados = max(depois.indexados - antes.indexados, 0) if antes else 0
    faltam = depois.pendentes + depois.desatualizados
    mensagem = (
        f"Indexados agora: {indexados}. Total no índice: {depois.indexados} de {depois.total}; "
        f"faltam {faltam}."
    )
    if faltam:
        return mensagem + ' Clique em "Atualizar índice" novamente para continuar.'
    return mensagem + " O índice está completo."
