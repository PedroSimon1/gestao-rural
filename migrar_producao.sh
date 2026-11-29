#!/usr/bin/env bash
# Aplica no banco de PRODUÇÃO as migrations pendentes da N3, e somente elas. Manual: nunca entra em build.sh/start.sh.
#
# Rode ANTES do deploy da main, na raiz do projeto, no commit que será publicado:
#
#     ./migrar_producao.sh
#
# Pede as credenciais no terminal (a senha não aparece), usa-as só durante a execução, não grava nada em
# disco e não altera o .env. Para antes de aplicar se: o destino for o do .env (homologação); houver
# migration pendente fora da lista APROVADAS; houver alteração local não versionada em migrations; ou você
# não digitar a confirmação. Rodar de novo é seguro: sem pendências, só confere o resultado.
set -o errexit -o nounset -o pipefail
# Nunca deixe o rastreamento do shell revelar a senha digitada.
set +o xtrace

# Todas aditivas: colunas NULL, tabelas novas e RLS. Qualquer outra pendente exige revisar este roteiro.
APROVADAS=(
    financeiro.0006_baixa_de_parcela_e_data_de_emissao
    financeiro.0007_itens_notas_fiscais
    financeiro.0008_habilitar_rls_itens
    consulta.0001_embeddings_movimentos
    consulta.0002_habilitar_rls
)
# Tabelas novas que precisam terminar com RLS ligado (protege a Data API do Supabase).
TABELAS_COM_RLS="itens_notas_fiscais embeddings_movimentos"

[[ -f manage.py ]] || { echo "Rode na raiz do projeto (onde fica o manage.py)."; exit 1; }
if [[ -f .venv/bin/activate ]]; then
    # shellcheck disable=SC1091
    source .venv/bin/activate
fi
command -v python >/dev/null || { echo "python não encontrado; ative o .venv."; exit 1; }

echo "== Código local =="
if command -v git >/dev/null && git rev-parse --git-dir >/dev/null 2>&1; then
    echo "Commit: $(git rev-parse --short HEAD) ($(git rev-parse --abbrev-ref HEAD))"
    if [[ -n "$(git status --porcelain -- '*/migrations/*')" ]]; then
        echo "ABORTADO: há alterações locais em arquivos de migrations; use o commit que será publicado."
        exit 1
    fi
    echo "Confira que este é o commit que vai para a main: as migrations aplicadas saem dele."
else
    echo "Sem Git neste diretório: confira por conta própria que as migrations são as do commit a publicar."
fi

echo
echo "== Credenciais do banco de PRODUÇÃO (nada é gravado em disco) =="
read -r -p "DB_HOST: " DB_HOST
read -r -p "DB_PORT [5432]: " DB_PORT
read -r -p "DB_NAME: " DB_NAME
read -r -p "DB_USER: " DB_USER
read -r -s -p "DB_PASSWORD (não aparece): " DB_PASSWORD
echo
read -r -p "DB_SSLMODE [require] (igual ao do Render, se definido lá): " DB_SSLMODE
read -r -p "DB_SSLROOTCERT [vazio] (só se definido no Render): " DB_SSLROOTCERT
DB_PORT="${DB_PORT:-5432}"
DB_SSLMODE="${DB_SSLMODE:-require}"
[[ -n "$DB_HOST" && -n "$DB_NAME" && -n "$DB_USER" && -n "$DB_PASSWORD" ]] \
    || { echo "DB_HOST, DB_NAME, DB_USER e DB_PASSWORD são obrigatórios."; exit 1; }

# Exportadas só neste processo: o python-dotenv do projeto não sobrescreve o que já está no ambiente,
# então estas valem no lugar das do .env. Todas as DB_* de conexão são fixadas, para nada vazar do .env.
export DB_HOST DB_PORT DB_NAME DB_USER DB_PASSWORD DB_SSLMODE DB_SSLROOTCERT

echo
echo "== Verificando o destino =="
# Compara com o .env sem imprimir valores. Host e banco sozinhos não bastam: o pooler do Supabase usa o
# mesmo host e o mesmo banco ("postgres") em projetos diferentes; o usuário (postgres.<projeto>) é que muda.
if [[ -f .env ]]; then
    python - <<'PY'
import os
import sys

from dotenv import dotenv_values

env = dotenv_values(".env")
campos = {"DB_HOST": "", "DB_PORT": "5432", "DB_NAME": "", "DB_USER": ""}
if all((env.get(campo) or padrao) == os.environ[campo] for campo, padrao in campos.items()):
    print("ABORTADO: host, porta, banco e usuário são iguais aos do .env (homologação).")
    sys.exit(1)
PY
else
    echo "ABORTADO: .env ausente; não é possível conferir o destino da homologação."
    exit 1
fi

python manage.py shell --no-imports -c "
from django.conf import settings
banco = settings.DATABASES['default']
print('Host :', banco['HOST'])
print('Banco:', banco['NAME'])
print('Papel:', banco['USER'])
"

verificar() {
    echo
    echo "== Conferência =="
    if ! python manage.py migrate --check; then
        echo "FALHA: ainda há migrations pendentes (ou não foi possível conferir)."
        return 1
    fi
    echo "Todas as migrations estão aplicadas."
    TABELAS_COM_RLS="$TABELAS_COM_RLS" python manage.py shell --no-imports -c "
import os

from django.db import connection

nomes = os.environ['TABELAS_COM_RLS'].split()
with connection.cursor() as cursor:
    cursor.execute(
        'SELECT c.relname, c.relrowsecurity FROM pg_class c '
        'JOIN pg_namespace n ON n.oid = c.relnamespace '
        'WHERE n.nspname = current_schema() AND c.relname = ANY(%s)',
        [nomes],
    )
    achadas = dict(cursor.fetchall())
falhas = 0
for nome in nomes:
    if nome not in achadas:
        estado = 'TABELA AUSENTE'
    elif achadas[nome]:
        estado = 'RLS ligado'
    else:
        estado = 'RLS DESLIGADO'
    if estado != 'RLS ligado':
        falhas += 1
    print(f'  {nome}: {estado}')
raise SystemExit(1 if falhas else 0)
" || { echo "FALHA: confira as tabelas acima antes de publicar."; return 1; }
}

echo
echo "== Migrations pendentes neste banco =="
PENDENTES=()
while IFS= read -r linha; do
    nome="${linha#\[ \]}"
    PENDENTES+=("${nome//[[:space:]]/}")
done < <(python manage.py showmigrations --plan | grep '^\[ \]' || true)

if [[ ${#PENDENTES[@]} -eq 0 ]]; then
    echo "Nenhuma: este banco já está atualizado. Nada a aplicar."
    verificar
    exit 0
fi

INESPERADAS=()
for pendente in "${PENDENTES[@]}"; do
    esperada=0
    for aprovada in "${APROVADAS[@]}"; do
        [[ "$pendente" == "$aprovada" ]] && esperada=1
    done
    echo "  $pendente"
    [[ $esperada -eq 1 ]] || INESPERADAS+=("$pendente")
done
if [[ ${#INESPERADAS[@]} -gt 0 ]]; then
    echo
    echo "ABORTADO: pendentes fora da lista aprovada deste roteiro:"
    printf '  %s\n' "${INESPERADAS[@]}"
    echo "Se o banco estiver mais atrasado que a N3, ou houver migration nova, o responsável revisa antes."
    exit 1
fi

echo
echo "== Plano =="
python manage.py migrate --plan

echo
echo "Vai aplicar as ${#PENDENTES[@]} migrations acima no banco indicado (todas aditivas)."
echo "Tenha a recuperação do banco preparada antes de seguir."
read -r -p "Esse é o banco de PRODUÇÃO? Digite PRODUCAO para aplicar: " CONFIRMA
[[ "$CONFIRMA" == "PRODUCAO" ]] || { echo "Cancelado. Nada foi alterado."; exit 1; }

echo
echo "== Aplicando =="
python manage.py migrate --noinput

verificar
echo
echo "Pronto. Próximos passos: deploy da main; depois, se for o caso, ./carregar_demonstracao_producao.sh"
echo "e 'Atualizar índice' na tela Consultar. Credenciais descartadas ao fim deste processo."
