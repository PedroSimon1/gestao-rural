# 11 — Testes

Framework: `unittest` do Django (`SimpleTestCase`, `TestCase`, `TransactionTestCase`). **Sem pytest e sem medição de cobertura** no repositório; o CI (`.github/workflows/ci.yml`) roda a suíte em PR e push para `develop` e `main`.

## 1. Números de referência

Em 29/11/2026, com a N3 (RAG) e o chat da tela Consultar: **1.486 testes, todos aprovados** com `manage.py test --noinput` no PostgreSQL local de `DB_TEST_*` (≈ 33 s). O total não comprova deploy, migrations remotas nem a qualidade das respostas do Gemini real (o Gemini é sempre simulado nos testes). Rode a suíte antes de afirmar qualquer coisa.

Auditoria de 24/11/2026: **1.153 testes, todos aprovados** (≈ 24 s). Isso é **referência histórica**:

| App | Funções `def test…` (contagem por leitura do código) |
| --- | ---: |
| `documentos` | 344 |
| `financeiro` | 342 |
| `cadastros` | 205 |
| `agents` | 159 |
| `config` | 52 |
| `usuarios` | 51 |
| **Total** | **1.153** |

Tamanho aproximado (auditoria): ~7,4 mil linhas de código de aplicação e ~14,9 mil de testes.

## 2. Executor de testes (`config/banco_de_teste.py`)

Os testes com banco **nunca** usam `DB_*` (que podem apontar para o Supabase). O `ExecutorDeTestes`:

- exige `DB_TEST_HOST`, `DB_TEST_NAME` e `DB_TEST_USER`;
- aceita **somente host local** (`localhost`, `127.0.0.1`, `::1` ou o diretório do socket Unix; vírgula e espaço recusados);
- exige que o nome comece com **`test_`** e seja **diferente de `DB_NAME`**;
- recusa variáveis do libpq que redirecionariam a conexão (`PGHOSTADDR`, `PGSERVICE`, `PGSERVICEFILE`);
- troca a conexão **antes** de qualquer chamada de preparação de banco, inclusive quando `setup_databases()` é chamado sem aliases (cenário que já criou um banco de teste no servidor de `DB_*` num script auxiliar);
- usa `sslmode=prefer` no loopback; o banco descartável é **criado e apagado** a cada execução;
- **não há SQLite nem banco substituto**: sem configuração válida, a execução para antes de abrir qualquer conexão.

O papel PostgreSQL local precisa de `LOGIN` e `CREATEDB` (sem superusuário).

## 3. Como rodar

```bash
DJANGO_DEBUG=True python manage.py test                          # tudo
DJANGO_DEBUG=True python manage.py test financeiro               # um app
DJANGO_DEBUG=True python manage.py test financeiro.test_manual   # um módulo
python manage.py check
DB_HOST=db-teste.invalid python manage.py makemigrations --check --dry-run
git diff --check
```

> **`DJANGO_DEBUG=True` é necessário** para a suíte. Com `DEBUG=False` o `settings.py` usa o storage de estáticos com manifesto, e as telas falham
> com "Missing staticfiles manifest entry" (já ocorreu como falso alarme numa auditoria, por um `DJANGO_DEBUG=False` esquecido no *shell*).

Rode os testes dos componentes alterados; rode a **suíte completa** quando a mudança afetar integração ou contratos compartilhados
(serviços financeiros, análises, Agents, modelos).

## 4. Organização

Os testes ficam **ao lado do código**, em `test_*.py` (e `usuarios/tests.py`).

| Área | Arquivos principais | O que cobrem |
| --- | --- | --- |
| Agents | `agents/test_gemini_client.py`, `extrator/test_*.py`, `classificador/test_*.py` | Cliente (chave, timeout, erros), schemas v1/v2, CPF/CNPJ/DV, prompts, erros seguros. **SDK simulado** |
| Consulta RAG | `consulta/test_*.py`, `agents/rag/test_agent.py` | Texto/contexto, recuperação simples e vetorial, modelos, indexação (inclusive a repetição de lotes), serviço, interface, chat por fragmentos (`X-Consulta-Fragmento`), contador e normalização de quebras de linha, formatação segura da resposta (`test_resposta.py`) e prompt do RAG; cliente Gemini simulado. O JavaScript (`consulta.js`) não tem teste automatizado: foi conferido à mão num navegador |
| Processamento e contratos | `documentos/test_processamento.py`, `test_contrato_agents.py`, `test_fiscal_v2.py`, `test_integracao_final.py` | `processar_pdf`, `montar_resultado`, composição Extrator + Classificador, inconclusiva |
| Análises | `documentos/test_analises.py`, `test_correcoes.py`, `test_privacidade.py`, `test_validade_da_analise.py` | Ciclo de vida, dono por sessão, expiração/renovação e teto, correções, versão otimista, apagamento de dados |
| Conferência/confirmação | `documentos/test_conferencia.py`, `test_interface_conferencia.py`, `test_fluxo_conferencia.py`, `test_classificacao_na_conferencia.py`, `test_classificacao_pendente.py`, `test_campos_fiscais.py`, `test_duplicidade_confirmacao.py` | F-3, telas, FLU-07, campos fiscais, duplicidade na confirmação |
| Lançamento (F-5) e categorias | `documentos/test_lancamento_nota.py`, `test_lancamento_fiscal.py`, `test_categorias.py`; `agents/classificador/test_categorias.py` | Lançamento atômico, concorrência, categorias do cadastro no Classificador |
| Dependências entre apps | `config/test_arquitetura.py` | `financeiro` e `cadastros` não importam `documentos` nem `agents`; `financeiro`, `cadastros` e `documentos` não importam `consulta` |
| Telas de documentos | `documentos/test_interface.py`, `test_versao_publicada.py`, `test_navegacao.py`, `test_resumo_nota.py` | Upload, mensagens, SHA no rodapé, menu e resumos |
| Cadastros | `cadastros/test_models.py`, `test_classificacao.py`, `test_consultas.py`, `test_resolucao.py`, `test_pendentes.py`, `test_interface_pessoas.py`, `test_interface_classificacoes.py` | Constraints, imutabilidade, consultas, F-4, F-6, telas |
| Financeiro | `financeiro/test_models.py`, `test_servicos.py`, `test_parcelas.py`, `test_identidade_fiscal.py`, `test_manual.py`, `test_interface_manuais.py`, `test_interface_consultas.py`, `test_itens_nota.py`, `test_pagamentos.py`, `test_duplicidade.py`, `test_rls.py` | Movimento, parcelas, gatilho no COMMIT, identidade fiscal, contas manuais, concorrência, itens, baixa, duplicidade e RLS |
| Login | `usuarios/tests.py`, `usuarios/test_limite.py` | Credenciais, sessão, `demo_login_required`, ciclo das análises e limite de tentativas |
| Configuração | `config/test_producao.py`, `test_sem_banco.py`, `test_saude.py`, `test_checks.py`, `test_logs.py`, `test_banco.py`, `test_fumaca_producao.py` | Produção em subprocessos com ambiente controlado, saúde, avisos, logs, configuração do banco e fumaça de produção; garantias estruturais (sem persistir PDF/chave; testes isolados de `DB_*`; migrations versionadas) |
| Demonstração | `documentos/test_demonstracao.py` | Carga fictícia e idempotente de notas |

Apoios: `documentos/testing.py` (`nova_sessao`, `resultado_da_nota` — dados **fictícios** com DV calculado) e `usuarios/testing.py` (`autenticar_demo`, credenciais de teste usadas só com `override_settings`).

Observação: `config/test_sem_banco.py` mantém o nome da Etapa 1, mas hoje testa garantias estruturais **com** banco.

## 5. Convenções para novos testes

- Dados **fictícios**; CPF/CNPJ com DV calculado (`documentos/testing.py` tem exemplos). Nunca dados reais.
- Gemini **sempre simulado**: injete `extrator`/`classificador` em `processar_pdf`, ou simule o SDK. Nenhum teste chama a API real.
- Deterministas e isolados: sem dependência de ordem, relógio real ou rede. Para prazos, passe `agora` explícito quando a função aceitar.
- Teste **comportamento observável** (resultado, erro com `code`, estado no banco), não "fiação".
- Regra nova ⇒ teste que **quebra** se a regra for removida. Inclua os casos de borda (zero, teto, duplicidade, concorrência, repetição, estado inativo).
- Concorrência/transação: use `TransactionTestCase` quando precisar de commits reais (ex.: gatilho diferido no COMMIT, bloqueios de linha).
- Mudou um contrato (mensagem, código, formato)? Atualize os testes **de contrato**; nunca enfraqueça ou apague um teste só para "passar".
- Resultado de teste que você **não** rodou não é resultado: relate o que executou, o que falhou e o que não executou.

## 6. Limites da suíte

- **Não comprova** a precisão da extração/classificação com **PDFs reais** (SDK simulado).
- **Não comprova** deploy, URL pública, HTTPS, migrations remotas nem o estado do Supabase/Render.
- **Sem teste em navegador** (JavaScript de parcelas e travamento de botão não são exercitados por navegador).
- **CI** (`.github/workflows/ci.yml`): `pip check`, **lint** (`ruff check .`, só as regras `F` do pyflakes: import sem uso e nome indefinido; configuração em `ruff.toml`), **`pip-audit`** nas dependências de `requirements.txt`, `check`, `makemigrations --check` e `test` com PostgreSQL do próprio job. `ruff` e `pip-audit` são instalados só no CI, não em `requirements.txt`. Localmente: `pip install ruff pip-audit` (de preferência fora do `.venv` do projeto) e `ruff check .`.
- **Sem cobertura medida.** Um `pip-audit` que passa a falhar costuma ser CVE novo numa dependência: atualize a versão (como foi feito com `certifi` e `pyasn1` em 27/11/2026) e rode a suíte.
