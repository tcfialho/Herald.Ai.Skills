#!/usr/bin/env bash
# gh_publish.sh - Publicacao Opt-In de Fork/Branch Otimizado no GitHub
# Parte da skill deep-code-opt (executar SOMENTE quando o usuario solicitar explicitamente)
set -euo pipefail

VISIBILITY="--private"
DO_FORK=0
DO_CREATE=0
REPO_NAME=""
BRANCH=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --public) VISIBILITY="--public"; shift ;;
        --private) VISIBILITY="--private"; shift ;;
        --fork) DO_FORK=1; shift ;;
        --create) DO_CREATE=1; shift ;;
        -h|--help)
            echo "Uso: $0 [--private|--public] [--create|--fork] <nome_do_repo> <branch>"
            exit 0
            ;;
        *)
            if [[ -z "$REPO_NAME" ]]; then REPO_NAME="$1"
            elif [[ -z "$BRANCH" ]]; then BRANCH="$1"
            else echo "[ERRO] Argumento inesperado: $1" >&2; exit 1
            fi
            shift
            ;;
    esac
done

if [[ -z "$REPO_NAME" || -z "$BRANCH" ]]; then
    echo "[ERRO] Destino (<nome_do_repo>) e <branch> devem ser informados explicitamente." >&2
    echo "Uso: $0 [--private|--public] [--create|--fork] <nome_do_repo> <branch>" >&2
    exit 1
fi
GH_USER="$(gh api user -q .login)"
EXPECTED_URL="https://github.com/${GH_USER}/${REPO_NAME}.git"

echo "=== [GITHUB] Usuario autenticado: $GH_USER | Alvo: $GH_USER/$REPO_NAME ($VISIBILITY) ==="

if [[ "$DO_FORK" -eq 1 ]]; then
    gh repo fork --remote=true --remote-name=fork-opt
    REMOTE_NAME="fork-opt"
    ACTUAL_PUSH_URL="$(git remote get-url --push "$REMOTE_NAME")"
    if [[ "$ACTUAL_PUSH_URL" != *"/${GH_USER}/${REPO_NAME}"* ]]; then
        echo "[ERRO] URL de push do fork ($ACTUAL_PUSH_URL) nao coincide com ${GH_USER}/${REPO_NAME}. Abortando." >&2
        exit 1
    fi
else
    REMOTE_NAME="opt-publish"
    if gh repo view "${GH_USER}/${REPO_NAME}" >/dev/null 2>&1; then
        echo "  - Repositorio ${GH_USER}/${REPO_NAME} ja existe."
    elif [[ "$DO_CREATE" -eq 1 ]]; then
        echo "  - Criando repositorio (${VISIBILITY#--}) ${GH_USER}/${REPO_NAME}..."
        gh repo create "${GH_USER}/${REPO_NAME}" "$VISIBILITY" \
            --description "Evidence-driven performance optimization build of ${REPO_NAME}."
    else
        echo "[ERRO] Repositorio ${GH_USER}/${REPO_NAME} nao existe. Passe --create explicitamente para criar." >&2
        exit 1
    fi

    if git remote get-url "$REMOTE_NAME" >/dev/null 2>&1; then
        CUR_PUSH_URL="$(git remote get-url --push "$REMOTE_NAME")"
        if [[ "$CUR_PUSH_URL" != "$EXPECTED_URL" ]]; then
            echo "[ERRO] URL de push do remoto '$REMOTE_NAME' aponta para $CUR_PUSH_URL (esperado $EXPECTED_URL). Abortando." >&2
            exit 1
        fi
    else
        git remote add "$REMOTE_NAME" "$EXPECTED_URL"
    fi
    ACTUAL_PUSH_URL="$(git remote get-url --push "$REMOTE_NAME")"
fi

echo "=== [GITHUB] Enviando branch $BRANCH para $REMOTE_NAME ($ACTUAL_PUSH_URL) ==="
git push -u "$REMOTE_NAME" "$BRANCH"
echo "=== [SUCESSO] Publicado em $ACTUAL_PUSH_URL (branch $BRANCH) ==="
