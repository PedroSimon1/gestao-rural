# Auditoria completa — 29/11/2026

> Referência: branch `docs/auditoria`, HEAD `73e461e` (merge do PR #76, que contém `c492512`). Auditoria **somente leitura**: nenhum código, dependência, banco ou configuração foi alterado. `.env` e `README.txt` não foram lidos. Nenhum banco remoto foi acessado. Esta é a sucessora da [auditoria de 24/11/2026](Auditoria-2026-11-24.md) e cobre a N3 (consulta com RAG).

## 1. Resumo

| Item | Resultado |
| --- | --- |
| Suíte (`manage.py test --noinput`) | **1.486 testes, OK** (≈ 34 s, PostgreSQL local de `DB_TEST_*`) |
| `manage.py check` | sem problemas |
| `makemigrations --check --dry-run` (host fictício) | `No changes detected` |
| `ruff check .` (versão instalada fora do projeto) | `All checks passed!` |
| `pip-audit -r requirements.txt` | `No known vulnerabilities found` |
| `pip check` | sem conflitos |
| `check --deploy` (`DEBUG=False`) | 4 avisos esperados: `config.W001` (TLS `require`), `W004` (HSTS), `W008` (redirecionamento HTTPS) e `W020` (`ALLOWED_HOSTS` vazio no ambiente da auditoria) |
| Segredos em arquivos rastreados | nenhum encontrado (varredura por padrões de chave, chave privada e URL de conexão); só `.env.example` está versionado |
| `git diff --check` | limpo |

**Conclusão:** sem falha crítica e sem vulnerabilidade explorável confirmada. O que impede publicar a N3 com segurança é **operacional**: não há roteiro de migrations de produção e a documentação não diz que elas precisam vir antes do deploy (A-01). O restante são melhorias e correções de documentação.

## 2. Método

Quatro revisões independentes em paralelo (leitura de código, sem execução contra bancos remotos), mais as verificações automáticas da seção 1. Os achados marcados **[confirmado]** foram reproduzidos ou conferidos no código pelo auditor principal.

| Fatia | Escopo |
| --- | --- |
| SEG | segurança: `consulta/`, `agents/rag`, `gemini_client`, `config/`, `usuarios/`, uploads, XSS, CSRF, vazamento da chave, custo/DoS |
| COR | correção funcional e qualidade dos testes: serviço, índice, recuperação, JS, formatador, itens da nota, carga de demonstração |
| OPE | migrations, `build.sh`/`start.sh`, CI, `.env.example` x `settings.py`, estáticos, scripts de produção |
| DOC | documentação x código, links relativos, referências aos arquivos removidos |

## 3. Achados por severidade

Severidade: **A** = tratar antes de publicar/entregar; **M** = importante; **B** = melhoria; **I** = informativo.

### A — antes de publicar

| ID | Achado | Evidência | Ação recomendada |
| --- | --- | --- | --- |
| **A-01** (OPE-01, OPE-02, OPE-05) **[confirmado]** | **Sem roteiro de migrations de produção da N3, e a documentação não exige aplicá-las antes do deploy.** O `migrar_producao.sh` (não versionado) só aceita `financeiro.0006` e aborta com qualquer outra pendência; `carregar_demonstracao_producao.sh` aborta com migration pendente. Se a `main` for publicada antes de `financeiro` 0007/0008 e `consulta` 0001/0002, o **detalhe da conta falha** (`financeiro/manual.py:319`, `prefetch_related("itens")`), **toda confirmação de nota falha e é revertida** (`documentos/lancamento_nota.py:138`) e a tela Consultar falha | `migrar_producao.sh:13,82-88,97`; `docs/documentacao/10` §3 e §6 | Definir e versionar o roteiro (ou generalizar o script para o conjunto exato de pendências da N3) e **documentar que as migrations entram em produção antes do merge/deploy da `main`**. As migrations só acrescentam (tabelas novas e colunas nulas), então o código antigo continua funcionando com o esquema novo. Depois apagar o `migrar_producao.sh` |

### M — importante

| ID | Achado | Evidência | Ação recomendada |
| --- | --- | --- | --- |
| **M-01** (COR-01, COR-02, SEG-4) **[confirmado]** | **O navegador desiste antes do servidor e mostra a mensagem errada; "Atualizar índice" não tem exclusão mútua.** O `fetch` usa `AbortSignal.timeout(300000)`; o pior caso do servidor (60 s × 3 tentativas por chamada, duas chamadas na busca semântica, orçamento de 120 s conferido só *entre* lotes) passa de 300 s. Ao estourar, a tela diz "Verifique a conexão", mas o servidor segue gravando; um novo clique abre outra atualização em paralelo e gasta a cota em dobro | `consulta/static/consulta/consulta.js:124,135`; `consulta/servico.py:266-273`; `consulta/indexacao.py:116-142` | Descontar o pior caso de um lote do orçamento antes de começar o próximo; mensagem própria para `TimeoutError`; trava por advisory lock ou linha de controle ("atualização já em andamento") |
| M-02 (DOC-01) | **Validade da análise: a documentação se contradiz.** O código renova 30 min a cada salvamento de correções, até 3 h após a criação (D2); README, `04` §5.3, `05` §4 e `09` dizem "sem renovação" / "até 30 min". Em privacidade, o tempo de retenção informado é menor que o real | `documentos/analises.py:57-59,284` | Alinhar os quatro documentos com a D2 |
| M-03 (DOC-02) | Risco "1 worker síncrono" desatualizado (o `start.sh` usa `gthread` com 4 threads): `09`, `12` e RNF-08 se contradizem com `02` §7, `10` §6 e M-04 | `start.sh` | Rebaixar o risco para "4 threads esgotam com 4 PDFs simultâneos" |
| M-04 (DOC-03) | `docs/operacao/GuiaOperacaoN2.md` apresentado como guia atual, mas trata `aaa80cc` (27/10/2026) e manda aplicar só `financeiro` 0001–0004; não cita `consulta`, índice nem a carga de demonstração | `GuiaOperacaoN2.md:3,35` | Atualizar a lista de migrations e os passos da N3, ou marcar como histórico e apontar para `10` §4 e §6 |
| M-05 (SEG-1) | TLS do banco com `DB_SSLMODE=require` (padrão) criptografa, mas não valida o certificado do servidor | `config/settings.py:124-135`; `config.W001` | `verify-full` com `DB_SSLROOTCERT` em produção (ação humana; já era B-05/M-02 da auditoria anterior) |
| M-06 (SEG-2, SEG-3) | Já conhecidos e documentados: logout e troca de senha não revogam cookies assinados (até 8 h); o limite global de 30 falhas pode bloquear logins legítimos por 15 min | `usuarios/demo.py:61,82-84`; `usuarios/limite.py:26-65` | Aceitar como risco da demonstração compartilhada, ou sessões revogáveis no servidor |
| M-07 (COR-04) **[confirmado]** | Com o formulário **inválido**, a chave continua em `form.cleaned_data` e o `form` vai ao contexto do template (não é renderizada no HTML). A docstring de `_retirar_chave` promete o contrário e os testes só olham envios válidos | `consulta/views.py:21,75` | `cleaned_data.pop` incondicional após `is_valid()` e teste do caso inválido |

### B — melhorias

| ID | Achado | Ação |
| --- | --- | --- |
| B-01 (COR-03) **[confirmado]** | Listas numeradas separadas por linha em branco saem como `1. 1. 1.` (cada item vira um `<ol>`); `***x***` aninha tags erradas (sem risco de segurança) | `<ol start="N">` ou manter a lista aberta; testes |
| B-02 (COR-05) | Todo 400 do Gemini aparece como "chave recusada" e 404/configuração como "tente mais tarde" | Mapear pelo motivo (`API_KEY_INVALID`); 404 e erro de configuração como `configuracao` |
| B-03 (COR-06) | Com o índice vazio, a busca semântica gasta uma requisição de embedding antes de avisar | Checar `exists()` antes de chamar o Gemini |
| B-04 (COR-07) | Custo cresce com o total de contas: 3,4 MB de vetores por pergunta (200 notas) e varreduras repetidas a cada lote (≈ N²/lote) | `atualizar_indice` devolver a situação já calculada; contagem barata no aviso; pgvector se a escala crescer |
| B-05 (COR-08, COR-09) | Acessibilidade: a troca do bloco do índice remove a região `aria-live` e o foco; durante um envio, o outro botão parece ativo e ignora o clique | Substituir só o conteúdo interno; desabilitar os dois botões |
| B-06 (COR lacunas) | `consulta.js` sem teste automatizado; sem teste de atualização concorrente, do orçamento de 120 s com relógio simulado, de `RAG_TOP_K` alto; `print` em `documentos/test_demonstracao.py:134` | Acrescentar os testes; remover o `print` |
| B-07 (OPE-03) | A recusa da homologação em `carregar_demonstracao_producao.sh` compara texto (`DB_HOST`, porta, banco e usuário): o mesmo banco por outro caminho (pooler 6543, host direto) passa | Comparar uma identidade do lado do banco ou normalizar; ajustar o texto do doc 10 |
| B-08 (OPE-04) | `config/test_fumaca_producao.py` não inclui `consulta` e `consulta_indice` (verificado à mão com `collectstatic`: ok) | Acrescentar as duas URLs |
| B-09 (DOC-04 a DOC-14) | Documentação com pontos desatualizados: categorias do Classificador (13 e 03), `MENSAGENS` em `mensagens_conferencia.py` (não em `views_confirmacao.py`), `lancar_nota` em `documentos/`, seta `cadastros → agents` no diagrama de 02, `GEMINI_MODEL` exigido também em Consultar e índice (10), confirmação sem os itens (04, 05, 13), itens já resolvidos em 12 e 13, ordem do menu (08), inventário de testes (11), carga de demonstração e tela Consultar (Limpar histórico, Enter, estados do índice) sem documentação, "dois Agents" (README, 01, 02) | Corrigir pontualmente |
| B-10 (DOC-15, DOC-16) | `docs/INDICE.md` ainda aponta o plano de organização e o `LEIA-ME-integracao` como regra vigente (eles mandam usar o `ContextoProjeto.md`, removido); `config/settings.py:56` cita "ver 34.7"; base `71297a0` da documentação desatualizada | Apontar para `documentacao/README.md` ("Manutenção"); corrigir o comentário |

### I — informativos

- **COR-10:** a legenda diz que a similaridade vai de 0 a 1, mas o cosseno pode ser negativo (o `<meter>` corta). **COR-11:** ao trocar `GEMINI_MODELO_EMBEDDING`, os vetores antigos ficam no banco para sempre.
- **OPE-06:** o doc 10 §3 omite o `config.W001` no resultado do `check --deploy`. **OPE-07:** `ruff` e `pip-audit` do CI sem versão fixa. **OPE-08:** desfazer `financeiro/0007` ou `consulta/0001` apaga dados (os itens não podem ser reconstruídos). **OPE-09:** janela de milissegundos sem RLS entre criar a tabela e ligar o RLS.
- **DOC-17:** números de linha e tamanho imprecisos em 08 e 09 (`documentos.css` tem 544 linhas; a tabela diz "sem `\|safe`" mas existe `mark_safe` no formatador, com escape prévio).
- Python local 3.14.10 x `.python-version` 3.14.7 (o CI usa o arquivo). `main` está **46 commits atrás** da `develop`: a N3 ainda não foi para a `main`.
- **[hipótese]** a busca simples depende de `lower()` + `TRANSLATE` no PostgreSQL; se o `lc_ctype` do Supabase não converter "Ç/Ã" em minúsculas, "RAÇÃO" não casaria "racao". O teste local passa; o banco remoto não foi consultado.

## 4. Pontos fortes verificados

- **XSS:** o formatador escapa antes de montar tags e só linka `#id` das fontes; o JS monta avisos com `textContent` e só injeta fragmentos renderizados pelo servidor.
- **CSRF e autenticação:** as duas rotas da consulta exigem login; `fetch` envia o token do formulário; redirecionamento ao login não é inserido como fragmento; respostas dinâmicas com `no-store`.
- **Chave Gemini:** nunca em sessão, cookie, log, banco nem storage do navegador; retirada de `form.data`; `__repr__` do cliente sem a chave (ressalva em M-07).
- **RAG:** contexto sem CPF/CNPJ; dados delimitados em `<dados>` e tratados como não confiáveis; limites de 500 caracteres (pergunta), 256 (chave) e 100 (lote).
- **Migrations:** sem ciclos de dependência; `RunSQL` com reverso; RLS coberto por `financeiro/test_rls.py`; nenhum passo de build/start aplica migrations (`config/test_producao.py` garante).
- **Configuração e CI:** padrões seguros (`DEBUG` desligado, TLS obrigatório, login recusado sem credenciais); variáveis do código existem em `.env.example`; CI com PostgreSQL descartável, `pip check`, `ruff`, `pip-audit`, `check`, `makemigrations --check` e testes.
- **Itens da nota e carga de demonstração:** idempotentes, com limites iguais às constraints; o script de produção lê a senha sem eco, não grava credenciais e exige digitar `PRODUCAO`.
- **Links:** nenhum link relativo quebrado em `README.md` e `docs/**/*.md`.

## 5. Ações recomendadas (ordem)

1. **A-01:** roteiro de migrations de produção (0006 se faltar, 0007, 0008, `consulta` 0001 e 0002), com a regra "migrations antes do merge/deploy"; só depois a carga das 200 notas e o `PR develop → main`.
2. **M-01:** ajustar o orçamento e o prazo do navegador e travar a atualização simultânea do índice (ou, no mínimo, mensagem própria de timeout e aviso na documentação).
3. **M-07 e B-01:** corrigir `_retirar_chave` e o formatador de listas, com testes.
4. **M-02 a M-04, B-09, B-10:** corrigir a documentação (validade da análise, risco de workers, Guia de Operação, referências restantes).
5. **Humano:** teste do RAG com chave Gemini real (qualidade e cota do plano gratuito); `DB_SSLMODE=verify-full`; agendar `expirar_analises`; aprovação formal dos ADR-002 e ADR-003.

## 6. O que não foi verificado

- Estado real das migrations e do RLS na homologação e na produção, URL pública, HTTPS/HSTS, Render e proteção de branches (nenhum acesso remoto).
- Qualidade das respostas e dos embeddings com o **Gemini real**; limites do `embed_content` no plano gratuito.
- JavaScript em navegador real (leitores de tela, bfcache, conexões lentas): só conferido à mão em WebKit headless com o Gemini simulado.
- Retenção e tratamento dos dados pela conta/plano Gemini.
- Cobertura de testes (não há medição no repositório).

## 7. Git

Auditoria sem alteração de código. Este documento e a entrada no `docs/INDICE.md` são as únicas mudanças; commit, push e PR são do usuário.

## 8. Correções posteriores (29/11/2026)

O relatório acima descreve o estado de `73e461e` e não foi reescrito. As ações 2, 3 e 4 da seção 5 foram feitas na branch `fix/auditoria-correcoes` (três branches de tarefa mescladas); a ação 1 (A-01) e as ações humanas seguem abertas.

| Achado | Situação | Onde |
| --- | --- | --- |
| M-01 | **Corrigido no código.** O prazo do `fetch` vem do servidor (`GEMINI_TIMEOUT_SEGUNDOS` × `GEMINI_MAX_TENTATIVAS`: consulta ≈ 2 chamadas + folga; índice = orçamento de 120 s + 1 lote + folga), com mensagem própria ao estourar. "Atualizar índice" toma uma trava consultiva de sessão do PostgreSQL; a segunda tentativa recebe `indice_ocupado` sem chamar o Gemini | `consulta/servico.py`, `consulta/indexacao.py`, `consulta/static/consulta/consulta.js` |
| M-07 | **Corrigido.** `_retirar_chave` tira a chave de `cleaned_data` também com formulário inválido | `consulta/views.py` |
| B-01 | **Corrigido.** Listas numeradas separadas por linha em branco mantêm a numeração; `<ol start>`, linhas recuadas e `***` | `consulta/templatetags/resposta.py` |
| M-02, M-03, M-04, B-09, B-10 | **Corrigidos** na documentação (validade da análise, risco de threads, Guia de Operação, referências, comentário de `config/settings.py`) | `README.md`, `docs/**`, `config/settings.py` |

Limites que ficam:

- A trava depende de conexão de sessão (Session Pooler do Supabase). Num Transaction Pooler ela não seria confiável; isso está em `docs/documentacao/10-configuracao-e-operacao.md`. Não foi testada contra o Supabase, só contra o PostgreSQL local de teste, com uma segunda conexão.
- O prazo do navegador é uma estimativa (espera entre tentativas de 5 s); com os padrões, ≈ 410 s na consulta e ≈ 340 s na atualização do índice. Não foi conferido em navegador real com o Gemini.
- **Não corrigidos:** A-01 (roteiro de migrations de produção; o Guia de Operação passou a dizer "migrations antes do deploy da `main`" e que o roteiro ainda precisa ser definido), M-05, M-06, B-02 a B-08 e os informativos.

Verificação depois das correções: `manage.py check` e `makemigrations --check` limpos, `git diff --check` limpo e **1.503 testes OK** (eram 1.486; 17 novos: trava, prazos, `indice_ocupado` no serviço e na tela, chave com formulário inválido e formatador).

## 9. A-01: roteiro de migrations de produção (29/11/2026)

Criado `migrar_producao.sh` (raiz, versionado). Ele roda **antes** do deploy da `main` e aplica só as cinco migrations aditivas da N3 (`financeiro` 0006 a 0008, `consulta` 0001 e 0002): recusa o destino igual ao `.env`, aborta com pendência fora da lista aprovada ou migration local não versionada, mostra o plano, exige `PRODUCAO` e confere ao final `migrate --check` e o RLS das tabelas novas. Detalhes em `docs/documentacao/10-configuracao-e-operacao.md`, seção 4.

Verificação: executado contra um banco PostgreSQL local descartável, no estado `financeiro` 0005: cancelar (nada alterado), aplicar (5 migrations, RLS ligado), repetir (sem pendências), pendência fora da lista (`financeiro.0005` desfeita: abortou), migration local não versionada (abortou) e destino igual ao `.env` (abortou). O banco descartável foi removido. **Não foi executado contra a homologação nem a produção**; a execução em produção, o backup/recuperação e a decisão de publicar continuam humanos.

A-01 passa de aberto a **resolvido no repositório, pendente de execução em produção**.
