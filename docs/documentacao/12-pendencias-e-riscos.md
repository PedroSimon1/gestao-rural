# 12 — Pendências, decisões em aberto e riscos

Consolida o que **falta**, o que **ainda precisa ser decidido** e o que é **risco conhecido**, com base no código integrado, na matriz de requisitos
e nas auditorias (GR-16, de 27/10/2026, e de 24/11/2026 — [`docs/auditoria/Auditoria-2026-11-24.md`](../auditoria/Auditoria-2026-11-24.md)).
**Não decida por conta própria** as dúvidas de escopo listadas na seção 2: elas pertencem à equipe ou ao professor.

## 1. Funcionalidades incompletas

| Item | Situação | Detalhe |
| --- | --- | --- |
| **F-6 — "Salvar cadastro pendente"** | Serviço existe; **botão não ligado** | `cadastros/pendentes.salvar_cadastro_pendente()` **não é idempotente**: duas chamadas iguais criam duas pessoas incompletas. Falta uma operação oficial com chave de idempotência, vínculo a sessão/análise/versão e erros estáveis — [proposta, **não aprovada**](../contratos/F6-idempotencia-alinhamento.md). Não deduplicar por nome nem criar persistência paralela na tela. FLU-05/06 permanecem **parciais** |
| **GR-39 / GR-49 — manutenção financeira** | Parcial | **Baixa de parcela** (paga/recebida, com desfazer) existe desde 27/11/2026 (D1). Seguem sem existir: editar, **cancelar** movimento ou parcela e histórico das baixas; `StatusMovimento.CANCELADO` e `StatusParcela.CANCELADA` existem no modelo, mas **não há operação que os use**. RN-02/RN-03 e UI-06/08/09 continuam **parciais** para o domínio financeiro. A GR-49 consta "Feito" no Jira, mas é **parcial** no código (divergência registrada) |
| Mais de uma classificação por nota | Só no fluxo **manual** | O fluxo da nota grava uma única classificação, principal (Q-06) |
| Contas a receber a partir de documento | Fora do fluxo automático | Os Agents só tratam notas de despesa (Q-10); não há carga inicial de classificações de RECEITA (Q-05) |
| Notas fora de NF-e 55 / NFC-e 65, ou com emitente CPF | Bloqueadas no fluxo fiscal | Decisão T-06 / DQ-17 até nova decisão |
| Ordenação por coluna em Contas | Não | UI-04 parcial |
| Ingestão por e-mail, amortização, quitação fracionada, saldo, painel, alertas, conciliação, autenticação real | Fora do escopo atual | Planejado pelo cliente (RF-17) |
| Itens de notas anteriores ao RAG | Sem recuperação retroativa | Itens são persistidos nos novos lançamentos; o PDF antigo não é guardado, portanto não há fonte para recompor os itens |

## 2. Decisões e dúvidas em aberto

| ID | Dúvida | Quem decide | Situação |
| --- | --- | --- | --- |
| Q-01 | As telas CRUD completas de **todas** as funcionalidades "Manter/Registrar" são obrigatórias? | Professor / interpretação da equipe | Equipe priorizou o fluxo da nota e implementou os cadastros; **sem resposta do professor** |
| Q-05 | Quais categorias de negócio valem? O cliente usa Insumos/Operacionais (DESPESA) e Venda produção (RECEITA); a carga inicial traz 2 categorias de DESPESA | Equipe | Lista de negócio **não aprovada**; tecnicamente o Classificador recebe as categorias de DESPESA ativas do banco, sem exigir alteração de Enum para novos códigos |
| Q-06 | O Classificador deve devolver mais de uma classificação por nota? | Equipe | Sem decisão |
| Q-07 / Q-08 | Canal e chave de LLM do `Readme.txt` de entrega | Equipe/professor | Humano |
| Q-09 | O "código da última atualização" é o hash completo, curto, tag? | Equipe/professor | Hoje: SHA completo de `RENDER_GIT_COMMIT` |
| Q-10 | Contas a receber entram no fluxo automático? | Equipe | Não, hoje |
| PT-05 | DEV/QA compartilhado ou DEV local obrigatório? | Equipe | O ADR admite compartilhado coordenado; não alterar silenciosamente |
| — | Uso de pessoa **incompleta** em movimentos financeiros (DQ-05) | Equipe | Hoje: **bloqueado** até regularizar |
| — | Retenção/LGPD: CPF/CNPJ em texto simples, envio do PDF e do contexto RAG ao Gemini | Equipe | ADR-002 segue como proposta; a tela Consultar **não tem aviso de privacidade** (retirado a pedido, por não ser exigido pela atividade) |
| — | Cancelamento de movimento e estorno com histórico | Equipe | Sem contrato aprovado (a baixa simples de parcela foi aprovada e feita: D1) |
| ADR-003 | Decisões de RAG simples/semântico, índice e itens | Equipe (Gustavo Lopes) | Implementação existe; [ADR-003](../arquitetura/ADR-003-rag-consulta.md) ainda **sem aprovação formal** |

## 3. Achados da auditoria de 24/11/2026

Severidade: **A** = tratar antes de publicar/entregar; **M** = importante; **B** = melhoria. As referências "39.x" e "seção 44" abaixo apontam para o `ContextoProjeto.md`, **removido em 29/11/2026** (histórico: `git show cba8512^:ContextoProjeto.md`).

| ID | Sev. | Achado | Ação recomendada | Estado |
| --- | --- | --- | --- | --- |
| A-01 | A | `Django==6.1.1` sem as correções de segurança 6.1.2 e 6.1.3 | Atualizar para 6.1.3, rodar a suíte, publicar | **`requirements.txt` já está em 6.1.3** e a suíte passou localmente; **falta publicar** (`develop` → `main`) e confirmar a versão instalada no Render |
| M-01 | M | Login sem limite de tentativas; sessão de 14 dias; login compartilhado | Definir `SESSION_COOKIE_AGE` (ex.: 8 h) e limitar tentativas por IP/janela; exigir senha longa | **Corrigido no código** (registro 39.2): sessão de 8 h, limite por origem/global, aviso de senha curta; falta publicar e conferir o IP real no Render |
| M-02 | M | HSTS e redirecionamento HTTPS não estão no código | Verificar na URL publicada e registrar a evidência | Aberto (humano) |
| M-03 | M | `cadastros/views*.py` só tratam `ValidationError`/`IntegrityError`; sem `404.html`/`500.html` | Decorador equivalente ao `_erros_de_banco` do financeiro + templates de erro em português | **Corrigido no código** (registro 39.1); falta publicar |
| M-04 | M | Um worker síncrono com chamadas de minutos | `WEB_CONCURRENCY` ≥ 2 no Render ou workers com threads; documentar o limite | **Mitigado no código** (`start.sh` com `gthread` e 4 threads, registro da seção 44); falta publicar e validar sob carga |
| M-05 | M | F-6 e GR-39/49 abertas | Fechar com o responsável pelos serviços; agendar `expirar_analises` | Aberto |
| M-06 | M | Sem RLS nas migrations; depende de a Data API do Supabase estar desativada | Conferir QA/PROD e registrar evidência; por precaução, habilitar RLS sem políticas | **Migration criada** (`financeiro/0005_habilitar_rls`, 39.6) e **aplicada na homologação** (39.7); falta produção e conferir a Data API (ação humana) |
| B-01 | B | Documentação defasada (ver seção 5) | Corrigir | Parcial |
| B-02 | B | Sem CI e sem cobertura | Workflow com PostgreSQL, verificações, testes e lint | **Workflow criado** (39.3) e **passou no GitHub** (39.3.1, confirmado pelo usuário); hoje inclui `ruff check .` e `pip-audit`; sem cobertura medida |
| B-03 | B | Dados pessoais e envio a terceiro sem aviso/registro | ADR ou README com a decisão de privacidade | **Rascunho** em [ADR-002](../arquitetura/ADR-002-privacidade-dados-pessoais.md) (proposta; decisões abertas para a equipe) |
| B-04 | B | Limpeza das análises sem agendamento | Executar `expirar_analises` periodicamente (proposta: a cada 5 min) | Aberto (GR-50): o comando já existe; falta agendar no Render (humano) |
| B-05 | B | `requirements.txt` sem hashes; sem `LOGGING`; sem CSP; `media/` e `uploads/` locais vazios; comentário obsoleto em `settings.py` ("MVP da N2 - Etapa 1 sem banco…") | Limpeza e endurecimento | **Parcial** (39.4): `LOGGING`, comentário e quebra de linha final corrigidos; faltam hashes e CSP |

## 4. Pendências de entrega e operação (humanas)

Nenhuma destas foi verificada pelas auditorias:

- Estado das migrations em QA/PROD, incluindo `financeiro/0007` e `0008`, `consulta/0001` e `0002` (aplicação manual por ambiente, PT-06).
- SHA publicado × rodapé; URL pública e HTTPS.
- Teste em navegador; teste com **Gemini real** e PDFs reais.
- Canal restrito do `Readme.txt` e envio ao Classroom.
- Configuração de proteção das branches `main` e `develop` no GitHub.
- **N3:** carga das 200 notas fictícias em produção (`carregar_demonstracao_producao.sh`), "Atualizar índice" no ambiente da apresentação e teste do RAG com **chave Gemini real** (qualidade das respostas, nomes de modelo e cota, sobretudo em plano gratuito). A tela foi exercitada só com o Gemini simulado. O roteiro de migrations de produção existe (`migrar_producao.sh`), mas ainda precisa ser executado pelo responsável, antes do deploy da `main`.

> **Implementado, integrado, validado localmente, homologado e publicado continuam sendo estados distintos.**

## 5. Documentação defasada (a corrigir na fonte, não aqui)

| Onde | Problema |
| --- | --- |
| `ContextoProjeto.md` | **Removido em 29/11/2026.** Ele marcava RF-08 a RF-14 e RN-01 a RN-07 como "não implementado", trazia o JSON v1 antigo (2 validações; o v1 atual tem 3 e o v2 tem `documento_fiscal`, ver [07](07-agents-e-contratos.md)) e dizia que classificação inconclusiva "vira erro na tela" (hoje preserva a extração). A situação atual está em [03](03-requisitos.md), [04](04-regras-de-negocio.md) e [07](07-agents-e-contratos.md) |
| `docs/arquitetura/ADR-001-supabase.md` | Contexto e implementação ainda falam em `DATABASES = {}` e em GR-33 "não integrada" |
| `docs/requisitos/matriz-n2-etapa2.md` | Nota de 25/10 "não integrada" e referências a `f7786e8`/`aaa80cc` |
| GR-16 | Referências a `aaa80cc` e `f7786e8` são históricas; o README identifica o prazo de 27/10/2026 como encerrado |
| `config/test_sem_banco.py` | Nome da Etapa 1; hoje testa garantias estruturais com banco |
| `VERSAO_SCHEMA` (Agents) | Constantes sem uso; não confundir com os contratos vigentes descritos em [07](07-agents-e-contratos.md) |

## 6. Riscos técnicos para quem implementa

| Risco | Por quê | Como evitar |
| --- | --- | --- |
| Quebrar a idempotência | `analise_origem_id` e `chave_idempotencia` são únicos; a comparação do "mesmo lançamento" inclui valores, classificações e parcelas | Não altere `_mesmo_lancamento` nem os campos únicos sem teste de reenvio e de concorrência |
| Gravar financeiro fora de `registrar_movimento` | Perde bloqueios, validações e o gatilho de soma | Use sempre o serviço; nunca `MovimentoConta.objects.create` direto |
| Alterar campo imutável | `AlteracaoNaoPermitida` | Cancelamento/edição exigem **operação própria** com contrato aprovado, não um `update()` |
| Mexer em `CONFIRMADO` | Não é "ativo" nem "quitado" | "Quitado" é derivado de `pago_em` nas parcelas ATIVAS; cancelamento continua sem operação: defina o contrato antes e atualize filtros "TODOS" |
| Misturar versões de JSON | v1 e v2 coexistem; reconhecimento pelo conjunto exato de chaves | Não converta análises existentes; adicione versão nova com decisão |
| Confiar na tela | A tela pode ser adulterada | Revalide no serviço (como `conferir_nota` e `registrar_movimento` fazem) |
| Vazar dado sensível em erro/log | Mensagens com valores/documentos | Código estável + mensagem fixa |
| Banco compartilhado | QA é compartilhado e coordenado | Nunca rode testes destrutivos, migrations ou SQL contra QA/PROD sem autorização |
| Esgotamento das threads | O padrão é 1 worker `gthread` com 4 threads; um PDF longo ocupa uma, mas 4 PDFs simultâneos fazem o restante esperar | Dimensionar concorrência e conexões antes de adicionar trabalho síncrono pesado |
| Agregações com top-k | Só até `RAG_TOP_K` movimentos entram no contexto; totais por mês/ano podem ficar imprecisos | Não tratar a resposta como relatório exaustivo nem como total contábil do banco |
| Escala do índice JSON | Cosseno em Python percorre os vetores; escolha adequada apenas até poucos milhares, sem benchmark de capacidade aqui | Revisitar a decisão se passar de alguns milhares de vetores ou ~1 s por consulta (ADR-003) |
| Índice parcial/desatualizado | Atualização é explícita; contas sem vetor ficam fora da busca semântica | Acompanhar a tela: lotes param ao zerar, atingir o orçamento de 120 s ou não reduzir pendências; um lote em curso pode ultrapassar o orçamento. Se restar trabalho, atualizar novamente |
| Cota do Gemini | Consulta gera resposta; modo semântico também gera embedding da pergunta, e indexação envia lotes | Planejar a demonstração e a atualização do índice considerando a cota; erros de limite não significam consulta concluída |
| Chave e histórico só no navegador | A chave e o histórico da tela Consultar vivem no DOM da página; o histórico não é salvo | Não prometa histórico persistente; recarregar apaga tudo (ADR-003 D-2, ainda proposta) |
| Pergunta é conteúdo não confiável | O texto digitado entra no prompt (fora do bloco `<dados>`) e o contexto vem de PDFs e do banco | Mantenha a instrução de sistema e a delimitação; não ligue ferramentas ou ações ao resultado do RAG |
| Duas atualizações simultâneas do índice | **Mitigado no código**: trava consultiva de sessão do PostgreSQL durante a atualização; a segunda recebe `indice_ocupado`, sem chamar o Gemini (M-01 da auditoria de 29/11/2026) | Manter conexão de sessão (Session Pooler, não Transaction Pooler); aguardar terminar antes de tentar novamente |
