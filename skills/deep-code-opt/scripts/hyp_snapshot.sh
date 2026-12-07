#!/usr/bin/env bash
# hyp_snapshot.sh - Snapshot e reversao cirurgica por hipotese (sem apagar edicoes do usuario ou aceitas sem commit)
# Uso:
#   hyp_snapshot.sh save <HYP_ID> <ARTIFACTS_DIR> <arquivo1> [arquivo2 ...]
#   hyp_snapshot.sh revert <HYP_ID> <ARTIFACTS_DIR>     (arquivos novos: declare no save, ainda inexistentes)
#   hyp_snapshot.sh drop <HYP_ID> <ARTIFACTS_DIR>      (hipotese aceita: salva phase4/patches/<ID>.accepted.patch)
# Em repositorio git, save registra o estado da arvore inteira; revert/drop recusam (exit 3) se a hipotese
# alterou arquivos fora da lista declarada, para nenhuma mudanca escapar do snapshot sem ser vista.
set -euo pipefail

ACTION="${1:-}"
HYP_ID="${2:-}"
ART_DIR="${3:-}"

if [[ -z "$ACTION" || -z "$HYP_ID" || -z "$ART_DIR" ]]; then
    echo "Uso: $0 <save|revert|drop> <HYP_ID> <ARTIFACTS_DIR> [arquivos...]" >&2
    exit 1
fi
shift 3

SNAP_DIR="${ART_DIR}/phase4/snapshots/${HYP_ID}"
BASE_DIR="${SNAP_DIR}/base"
PATCH_DIR="${ART_DIR}/phase4/patches"
PATCH_FILE="${PATCH_DIR}/${HYP_ID}.patch"

in_git() { git rev-parse --is-inside-work-tree >/dev/null 2>&1; }

# Caminho relativo a raiz do repositorio (o script pode ser chamado de qualquer subdiretorio).
to_top() { realpath -m --relative-to="$(git rev-parse --show-toplevel)" "$1"; }

# Uma linha "caminho<TAB>modo:sha256" por arquivo modificado/nao rastreado (exceto o diretorio de artefatos).
tree_state() {
    local top art_rel
    top="$(git rev-parse --show-toplevel)"
    art_rel="$(to_top "$ART_DIR")"
    { git -C "$top" diff --name-only HEAD 2>/dev/null; git -C "$top" ls-files --others --exclude-standard 2>/dev/null; } | sort -u | while IFS= read -r f; do
        [[ -z "$f" || "$f" == "$art_rel"/* ]] && continue
        if [[ -e "$top/$f" ]]; then
            printf '%s\t%s:%s\n' "$f" "$(stat -c '%a' "$top/$f")" "$(sha256sum "$top/$f" | awk '{print $1}')"
        else
            printf '%s\tDELETED\n' "$f"
        fi
    done || true
}

# Rotulo legivel no patch: relativo a raiz do repo (git) ou ao diretorio atual.
label() { if in_git; then to_top "$1"; else realpath -m --relative-to="$(pwd)" "$1"; fi; }

# Arquivos (relativos a raiz) que mudaram desde o save e NAO estao na lista declarada.
undeclared_changes() {
    [[ -f "${SNAP_DIR}/tree_before.txt" ]] || return 0
    local declared
    declared="$( { cat "${SNAP_DIR}/existing_files.txt" "${SNAP_DIR}/new_files.txt"; printf '%s\n' "$@"; } | while IFS= read -r f; do [[ -n "$f" ]] && to_top "$f"; done)"
    { diff <(sort "${SNAP_DIR}/tree_before.txt") <(tree_state | sort) || true; } | grep -E '^[<>] ' | cut -c3- | cut -f1 | sort -u | while IFS= read -r f; do
        grep -qxF "$f" <<<"$declared" || echo "$f"
    done || true
}

check_undeclared() {
    local extra
    extra="$(undeclared_changes "$@")"
    if [[ -n "$extra" ]]; then
        echo "[ERRO] A hipotese ${HYP_ID} alterou arquivos fora da lista do snapshot (caminhos relativos a raiz do repo):" >&2
        echo "$extra" | sed 's/^/  - /' >&2
        echo "Nada foi revertido. Desfaca essas alteracoes manualmente (sem apagar edicoes previas do usuario) e rode de novo;" >&2
        echo "nas proximas hipoteses, declare no 'save' todo arquivo que sera editado." >&2
        exit 3
    fi
}

# Arquivos novos devem ser declarados no 'save' (caminho ainda inexistente). Extras no revert/drop so sao aceitos
# se ja constam em new_files.txt: assim nunca se apaga um arquivo que existia antes (rastreado, ignorado ou nao).
check_extras_are_new() {
    local f abs
    for f in "$@"; do
        abs="$(realpath -m "$f")"
        if ! grep -qxF "$abs" "${SNAP_DIR}/new_files.txt"; then
            echo "[ERRO] '$f' nao foi declarado como arquivo novo no 'save' desta hipotese; nada foi apagado." >&2
            echo "Declare arquivos que a hipotese vai criar ja no save: hyp_snapshot.sh save <ID> <ARTIFACTS_DIR> <existentes...> <novos...>" >&2
            exit 3
        fi
    done
}

case "$ACTION" in
    save)
        if [[ $# -lt 1 ]]; then
            echo "[ERRO] Informe ao menos um arquivo-alvo para snapshot." >&2
            exit 1
        fi
        rm -rf "$SNAP_DIR"
        mkdir -p "$BASE_DIR"
        REV="$(git rev-parse HEAD 2>/dev/null || echo 'no-git')"
        {
            echo "HYP_ID=${HYP_ID}"
            echo "CHAMPION_REV=${REV}"
            echo "SAVED_AT=$(date -Iseconds)"
        } > "${SNAP_DIR}/meta.txt"
        : > "${SNAP_DIR}/existing_files.txt"
        : > "${SNAP_DIR}/new_files.txt"

        for rel in "$@"; do
            f="$(realpath -m "$rel")"   # caminho absoluto: revert/drop funcionam de qualquer diretorio
            if [[ -e "$f" ]]; then
                mkdir -p "${BASE_DIR}$(dirname "$f")"
                cp -a "$f" "${BASE_DIR}${f}"
                echo "$f" >> "${SNAP_DIR}/existing_files.txt"
                sha256sum "$f" >> "${SNAP_DIR}/meta.txt"
            else
                echo "$f" >> "${SNAP_DIR}/new_files.txt"
            fi
        done
        if in_git; then tree_state > "${SNAP_DIR}/tree_before.txt"; fi
        echo "[SNAPSHOT OK] ${HYP_ID} salvo em ${SNAP_DIR} (rev=${REV})"
        ;;

    revert)
        if [[ ! -d "$SNAP_DIR" ]]; then
            echo "[ERRO] Snapshot inexistente para ${HYP_ID}: ${SNAP_DIR}" >&2
            exit 1
        fi
        check_extras_are_new "$@"
        if in_git; then check_undeclared "$@"; fi
        mkdir -p "$PATCH_DIR"
        {
            echo "# Hypothesis: ${HYP_ID}"
            sed 's/^/# /' "${SNAP_DIR}/meta.txt"
            echo ""
        } > "$PATCH_FILE"

        # 1. Diff e restauracao dos arquivos existentes no campeao
        while IFS= read -r f; do
            [[ -z "$f" ]] && continue
            if [[ -e "$f" ]]; then
                diff -u --label "a/$(label "$f")" --label "b/$(label "$f")" "${BASE_DIR}${f}" "$f" >> "$PATCH_FILE" || true
            else
                diff -u --label "a/$(label "$f")" --label "/dev/null" "${BASE_DIR}${f}" /dev/null >> "$PATCH_FILE" || true
            fi
            mkdir -p "$(dirname "$f")"
            cp -a "${BASE_DIR}${f}" "$f"
        done < "${SNAP_DIR}/existing_files.txt"

        # 2. Diff e remocao apenas dos arquivos novos criados pela hipotese
        NEW_LIST=()
        while IFS= read -r f; do
            [[ -n "$f" ]] && NEW_LIST+=("$f")
        done < "${SNAP_DIR}/new_files.txt"
        for extra in "$@"; do
            NEW_LIST+=("$(realpath -m "$extra")")
        done
        for f in "${NEW_LIST[@]}"; do
            if [[ -e "$f" ]]; then
                diff -u --label "/dev/null" --label "b/$(label "$f")" /dev/null "$f" >> "$PATCH_FILE" || true
                rm -f "$f"
            fi
        done

        echo "[REVERT OK] ${HYP_ID} revertida ao snapshot do campeao; patch salvo em ${PATCH_FILE}"
        ;;

    drop)
        if [[ ! -d "$SNAP_DIR" ]]; then
            echo "[ERRO] Snapshot inexistente para ${HYP_ID}: ${SNAP_DIR}" >&2
            exit 1
        fi
        check_extras_are_new "$@"
        if in_git; then check_undeclared "$@"; fi
        mkdir -p "$PATCH_DIR"
        ACCEPTED_PATCH="${PATCH_DIR}/${HYP_ID}.accepted.patch"
        {
            echo "# Hypothesis (ACEITA): ${HYP_ID}"
            sed 's/^/# /' "${SNAP_DIR}/meta.txt"
            echo ""
        } > "$ACCEPTED_PATCH"
        while IFS= read -r f; do
            [[ -z "$f" ]] && continue
            if [[ -e "$f" ]]; then
                diff -u --label "a/$(label "$f")" --label "b/$(label "$f")" "${BASE_DIR}${f}" "$f" >> "$ACCEPTED_PATCH" || true
            else
                diff -u --label "a/$(label "$f")" --label "/dev/null" "${BASE_DIR}${f}" /dev/null >> "$ACCEPTED_PATCH" || true
            fi
        done < "${SNAP_DIR}/existing_files.txt"
        while IFS= read -r f; do
            if [[ -n "$f" && -e "$f" ]]; then
                diff -u --label "/dev/null" --label "b/$(label "$f")" /dev/null "$f" >> "$ACCEPTED_PATCH" || true
            fi
        done < <(cat "${SNAP_DIR}/new_files.txt"; for x in "$@"; do realpath -m "$x"; done)
        rm -rf "$SNAP_DIR"
        echo "[SNAPSHOT DROP] ${HYP_ID} aceita; patch salvo em ${ACCEPTED_PATCH}"
        ;;

    *)
        echo "[ERRO] Acao desconhecida: $ACTION (use save, revert ou drop)" >&2
        exit 1
        ;;
esac
