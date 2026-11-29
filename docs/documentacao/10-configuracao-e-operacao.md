# 10 — Configuração e operação

Complementa o [`README.md`](../../README.md) (instalação) e o [Guia de Operação](../operacao/GuiaOperacaoN2.md).
**Nunca** registre valores de variáveis aqui: só nomes.

## 1. Variáveis de ambiente

O `config/settings.py` lê o `.env` com `python-dotenv` **sem sobrescrever** variáveis já presentes no ambiente. Modelo: `.env.example`.

| Variável | Obrigatória | Padrão / formato | Uso |
| --- | --- | --- | --- |
| `DJANGO_SECRET_KEY` | **Sim** | valor longo e aleatório | Assinatura de sessão e CSRF |
| `DJANGO_DEBUG` | Não | `False`; `true` (sem diferenciar maiúsculas) liga o *debug* | Em produção, `False`; local em HTTP, `True` |
| `DJANGO_ALLOWED_HOSTS` | Em produção | lista separada por vírgula | Hosts aceitos |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Se houver domínio próprio | lista de origens `https://…` | Origens extras de CSRF |
| `RENDER_EXTERNAL_HOSTNAME` | (Render define) | hostname | Entra sozinho em hosts e CSRF |
| `RENDER_GIT_COMMIT` | (Render define) | SHA de 40 caracteres hexadecimais | Mostrado no rodapé; outro formato é ignorado |
| `DEMO_LOGIN`, `DEMO_PASSWORD` | Para entrar | texto | Login de demonstração; vazios, o login recusa tudo |
| `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | **Sim** | — | Banco da aplicação; sem elas o Django **não inicia** |
| `DB_PORT` | Não | `5432` | Porta do Session Pooler |
| `DJANGO_PROXIES_CONFIAVEIS` | Não | `1` | Proxies da plataforma que acrescentam o cliente a `X-Forwarded-For`; define a origem do limite de login (`0` ignora o cabeçalho) |
| `DB_SSLMODE` | Não | `require`; aceita `require`, `verify-ca`, `verify-full` | TLS obrigatório; outros valores são recusados. Em produção use `verify-full`: `check --deploy` avisa (`config.W001`) com `require` |
| `DB_SSLROOTCERT` | Para `verify-*` | caminho do certificado da CA | |
| `DB_CONNECT_TIMEOUT` | Não | `10` (segundos, inteiro ≥ 1) | |
| `DB_TEST_HOST`, `DB_TEST_NAME`, `DB_TEST_USER` | Para rodar testes com banco | host **local**; nome começa com `test_` e ≠ `DB_NAME` | PostgreSQL **local** descartável |
| `DB_TEST_PORT`, `DB_TEST_PASSWORD`, `DB_TEST_CONNECT_TIMEOUT` | Não | `5432`, vazia (peer), `10` | |
| `GEMINI_MODEL` | **Sim**, para processar PDFs, consultar e atualizar o índice | nome do modelo | Validada quando o `GeminiClient` é criado |
| `GEMINI_TIMEOUT_SEGUNDOS` | Não | `60` | Por tentativa |
| `GEMINI_MAX_TENTATIVAS` | Não | `3` | |
| `GEMINI_MODELO_EMBEDDING` | Não | `gemini-embedding-001` | Modelo do índice; `gemini-embedding-2` é recusado pelo cliente |
| `GEMINI_DIMENSAO_EMBEDDING` | Não | `768` (inteiro positivo) | Dimensão dos vetores; mudar exige reindexar |
| `RAG_TOP_K` | Não | `5` (inteiro positivo) | Máximo de movimentos recuperados para o contexto |
| `RAG_LOTE_INDEXACAO` | Não | `20` (inteiro positivo) | Movimentos por **lote** de indexação (máximo efetivo de 100). Um clique em "Atualizar índice" repete os lotes até zerar ou até 120 s (`ORCAMENTO_ATUALIZACAO_SEGUNDOS`); lote maior = menos chamadas, mesmos tokens |
| `MAX_PDF_UPLOAD_SIZE_MB` | Não | `10` (inteiro; inválido impede a inicialização) | Limite do PDF |
| `GUNICORN_TIMEOUT` | Não | `420` | `start.sh` |
| `WEB_CONCURRENCY` | Não | `1` | Número de workers (`start.sh`) |
| `WEB_THREADS` | Não | `4` | Threads por worker (`start.sh`, Gunicorn `gthread`) |
| `PORT` | (Render define) | `8000` se ausente | Porta do Gunicorn |

A **Gemini API Key não é uma variável de ambiente**: é digitada na tela a cada processamento, consulta ou atualização do índice. As quatro configurações de embeddings/RAG são lidas como texto e validadas no ponto de uso, sem impedir a inicialização do Django.

## 2. Executar localmente

Pré-requisitos: Python da versão de `.python-version` (3.14.7), PostgreSQL e um banco da aplicação **autorizado**.
Não copie credenciais de outro integrante.

```bash
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env          # só se ainda não existir; preencha localmente
python manage.py check
python manage.py migrate --plan  # confira o destino ANTES de aplicar
python manage.py runserver 127.0.0.1:8000
```

- A conexão normal **exige TLS**. O PostgreSQL local usado em TEST **não** é automaticamente um DEV com TLS: para DEV local, prepare um banco próprio com TLS compatível; para DEV/QA compartilhado, siga o ADR e a coordenação da equipe.
- **Nunca** use o banco descartável dos testes como banco da aplicação.
- `migrate` só em banco local próprio e autorizado; em QA/PROD, só pelo responsável (ver seção 4).

## 3. Comandos do dia a dia

| Objetivo | Comando | Observações |
| --- | --- | --- |
| Verificar a configuração | `python manage.py check` | |
| Rodar todos os testes | `DJANGO_DEBUG=True python manage.py test` | Exige `DB_TEST_*`; com `DJANGO_DEBUG=False` há erros de manifesto de estáticos (ver [11](11-testes.md)) |
| Rodar testes de um módulo | `DJANGO_DEBUG=True python manage.py test financeiro.test_manual` | |
| Detectar migrations faltando, sem tocar bancos remotos | `DB_HOST=db-teste.invalid python manage.py makemigrations --check --dry-run` | Esperado: aviso de conexão ao host fictício e `No changes detected` |
| Checagem de produção | `DJANGO_DEBUG=False python manage.py check --deploy` | Hoje aponta W004 (HSTS) e W008 (redirecionamento HTTPS), delegados ao Render |
| Espaços em branco | `git diff --check` | |
| Expirar análises vencidas | `python manage.py expirar_analises` | Idempotente; no ambiente explicitamente autorizado |
| Carregar demonstração fictícia | `python manage.py carregar_demonstracao --simular` | Catálogo padrão de 200 notas; confira o destino antes de confirmar (procedimento abaixo) |
| Coletar estáticos (produção) | `python manage.py collectstatic --noinput` | Já está no `build.sh` |

`makemigrations --check` pode consultar o histórico do banco padrão; por isso o host fictício acima.
Não use `--keepdb` ou `--noinput` para reutilizar ou excluir um banco de teste sem conferir o destino.

`carregar_demonstracao` recusa a carga sem `--confirmar`; em host remoto exige **também** `--permitir-remoto`. Essa opção não substitui autorização humana: confira o destino e use só o ambiente de demonstração autorizado, nunca produção por engano. O comando não usa Gemini nem preenche o índice; depois, "Atualizar índice" requer chave e consome a cota da API.

### Carga de demonstração (200 notas)

Carga **fictícia, determinística e idempotente**, com produtos e fornecedores rurais.
Reaproveita as primeiras 24 notas da carga antiga; repetir não duplica nem altera notas
existentes. `--quantidade N` seleciona de 1 a 500 notas; o padrão é 200.
Cada nota é transacional: se uma falhar, as anteriores permanecem e repetir completa as faltantes.
Parcelas novas vencidas até 15/11/2026 recebem baixas determinísticas (cerca de 70%),
somente na criação e nunca com data futura; as 24 antigas não recebem baixa.

**Pré-requisito:** todas as migrations já aplicadas pelo responsável no banco correto.
Na homologação autorizada, confira o banco e simule antes de gravar:

```bash
python manage.py carregar_demonstracao --simular
python manage.py carregar_demonstracao --confirmar --permitir-remoto
```

Na **produção**, após as migrations e durante o deploy, execute manualmente
`./carregar_demonstracao_producao.sh` na raiz, com o ambiente Python ativo.
Ele pede as credenciais sem gravá-las em disco, recusa o destino da homologação,
aborta se houver qualquer migration pendente, simula e exige digitar `PRODUCAO`.
Não aplica migrations e **não entra em `build.sh`/`start.sh`**.

**A carga é permanente no banco: movimentos financeiros não podem ser excluídos.**
O script não configura embeddings; a indexação continua sendo uma ação separada.

## 4. Migrations

Migrations versionadas: `cadastros` 0001–0003, `documentos` 0001–0002, `financeiro` 0001–0008 e `consulta` 0001–0002. Para o RAG, `financeiro/0007` cria os itens e `0008` habilita RLS; `consulta/0001` cria os embeddings e `0002` habilita RLS. Sua aplicação é **manual em cada ambiente (PT-06)**, seguindo o processo abaixo; não se presume aplicação em QA/PROD.

**Ordem obrigatória da N3:** aplicar as migrations aditivas antes do deploy da
`main`: o código novo depende de `itens_notas_fiscais` e `embeddings_movimentos`;
sem elas, o detalhe da conta e a confirmação de toda nota falham.

**Roteiro de produção: `./migrar_producao.sh`** (raiz, manual, nunca no `build.sh`/`start.sh`).
Rode antes do deploy, no commit que será publicado, com o ambiente Python ativo:

1. Mostra o commit local e **aborta** se houver alteração local em arquivos de migrations.
2. Pede as credenciais do banco de produção sem gravá-las em disco (a senha não aparece) e **recusa** destino igual ao do `.env` (homologação).
3. Lista as migrations pendentes e **aborta** se alguma não estiver na lista aprovada do script: `financeiro` 0006 a 0008 e `consulta` 0001 e 0002, todas aditivas (colunas `NULL`, tabelas novas e RLS). Banco mais atrasado que a N3, ou migration nova, exige revisão do responsável.
4. Mostra o plano e exige digitar `PRODUCAO`; só então roda `migrate`.
5. Confere `migrate --check` e se `itens_notas_fiscais` e `embeddings_movimentos` existem com RLS ligado. Rodar de novo é seguro: sem pendências, só repete a conferência.

Sequência da N3 em produção: backup/recuperação preparados → `./migrar_producao.sh` → deploy da `main` → (se for o caso) `./carregar_demonstracao_producao.sh` → "Atualizar índice" na tela Consultar. O script foi exercitado só contra um PostgreSQL local descartável (aplicar, repetir, cancelar, pendência fora da lista, migration local não versionada e destino igual ao `.env`); **não foi executado em produção**, e a recuperação do banco é responsabilidade humana. Para uma migration futura, inclua-a na lista aprovada em uma tarefa revisada.

Processo (DQ-04, PT-06):

1. Gerar a migration no PostgreSQL local e **revisar o SQL** (ex.: `python manage.py sqlmigrate app 000X`).
2. Rodar a suíte local; confirmar que `makemigrations --check` não detecta mais nada.
3. O responsável confere host, banco, papel, ambiente e `migrate --plan`; registra a evidência **sem** segredos nem strings de conexão.
4. Aplicar em **QA** (homologação) apenas com autorização/coordenação; homologar.
5. Preparar recuperação; só então aplicar em **PROD**, com autorização.
6. **Não** adicionar `migrate` ao `build.sh`/`start.sh`.

Migrations com gatilho ou SQL (`financeiro/0002`) têm reversão própria; a `cadastros/0003` (carga) **não apaga** nada ao reverter.

**Índice e conexão:** "Atualizar índice" usa uma trava consultiva de sessão do
PostgreSQL (`pg_try_advisory_lock`), mantida durante todos os lotes e liberada ao
terminar (ou ao fechar a conexão). Use conexão de sessão, como o **Session Pooler
do Supabase**, não o **Transaction Pooler**. Uma segunda atualização recebe
`indice_ocupado` e não chama o Gemini. O orçamento de 120 s é conferido entre
lotes; um lote em curso pode terminar depois dele. O prazo do navegador inclui
esse lote e folga; seu vencimento não comprova que o servidor parou.

## 5. Ambientes

| Ambiente | Banco | Controle |
| --- | --- | --- |
| TEST | PostgreSQL **local**, banco `test_*` descartável criado e apagado pelo executor | Só variáveis `DB_TEST_*` |
| DEV | `DB_*` apontando para banco próprio com TLS ou para o de homologação (coordenado) | Não reutilizar TEST |
| QA | Supabase de homologação, dados **fictícios**, credenciais próprias | Testes automatizados **não** o usam |
| PROD | Projeto/banco e credenciais **separados** de QA | Esquema e deploy só com autorização |

Conexão com o Supabase: **Session Pooler** (porta 5432, compatível com IPv4), usuário no formato `postgres.<referência-do-projeto>`.

## 6. Publicação (Render)

```mermaid
flowchart LR
    T["branch de tarefa"] -->|PR + revisão + testes| D[develop]
    D -->|"PR de release após homologação"| M[main]
    M --> B["Render: build.sh<br/>pip install + collectstatic"]
    B --> S["Render: start.sh<br/>gunicorn config.wsgi"]
```

- `build.sh`: `pip install -r requirements.txt` e `collectstatic --noinput`. **Sem banco, sem migrate.**
- `start.sh`: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers ${WEB_CONCURRENCY:-1} --worker-class gthread --threads ${WEB_THREADS:-4} --timeout ${GUNICORN_TIMEOUT:-420}`. As threads evitam que uma chamada longa ao Gemini trave o serviço; o limite dela é o timeout do cliente Gemini.
- O Render injeta `PORT`, `RENDER_EXTERNAL_HOSTNAME` e `RENDER_GIT_COMMIT`.

**Verificação humana após publicar** (nada disso é feito pelo código):

1. A URL responde, com HTTPS; `DEBUG=False`; credenciais próprias do ambiente.
2. O rodapé mostra o SHA igual ao do commit publicado.
3. Migrations aplicadas no banco do ambiente (inclusive `financeiro/0007` e `0008`, `consulta/0001` e `0002`); conferir plano e evidência por ambiente.
4. Login, envio de PDF fictício, conferência, confirmação e conta manual funcionam.
5. HSTS/redirecionamento HTTPS efetivos (W004/W008) e Data API do Supabase **desativada** (ou RLS habilitada).
6. O health check do Render aponta para `/saude/`. Se ele falhar com 400, o host da checagem não está em `DJANGO_ALLOWED_HOSTS`. Com 503, o banco está fora do ar (por exemplo, projeto do Supabase pausado).
7. `WEB_THREADS` (padrão 4) cobre o uso simultâneo normal; suba o valor, ou `WEB_CONCURRENCY`, se mais gente processar PDFs ao mesmo tempo. Lembre que cada thread abre uma conexão com o banco (teto: workers x threads).

## 7. Rotinas operacionais

| Rotina | Estado |
| --- | --- |
| **Expirar análises** (`expirar_analises`) | Comando existe; o bloqueio por prazo ocorre em 30 min, mas a **limpeza** das abandonadas sem atividade exige executar o comando. Proposta: a cada 5 minutos por executor autorizado. **Agendamento não instalado** (GR-50) |
| Backups do Supabase | Controlados pelo provedor; retenção/WAL **não** são afetadas pelos mecanismos de limpeza da aplicação |
| Rotação de `DJANGO_SECRET_KEY` / `DEMO_PASSWORD` | Trocar a `DJANGO_SECRET_KEY` invalida os cookies assinados (todos saem do sistema). Trocar a `DEMO_PASSWORD` **não** invalida sessões existentes (o cookie guarda só o indicador de login). Sem procedimento formal documentado |

## 8. Entrega acadêmica (contexto)

- Link do GitHub e do site no Classroom; o **código da última atualização** aparece na tela principal (rodapé).
- O `Readme.txt` com login, senha e chave de LLM é **privado**: não vai ao Git; combine o canal restrito antes de enviar.
- Estado de homologação, URL pública e envio ao Classroom: **sem evidência** nas auditorias.

## 9. Fluxo Git (resumo)

Resumo do fluxo adotado pela equipe. O documento `ContextoFluxoGit.md` foi removido em 29/11/2026 (histórico no Git: `git show cba8512^:ContextoFluxoGit.md`).

- Branches de tarefa: `feature/*`, `fix/*`, `docs/*`, `refactor/*`, `test/*`, `chore/*` — criadas a partir de `develop` atualizada.
- `develop` (integração/homologação) e `main` (produção): **ninguém desenvolve nem faz push direto**; tudo entra por **Pull Request** com revisão e testes.
- `hotfix/*` nasce da `main`, vai por PR para `main`, e depois sincroniza `main → develop`.
- A branch `qa` foi excluída e não deve ser recriada.
- Commit, push, merge e deploy são decisões do responsável; não os automatize.
