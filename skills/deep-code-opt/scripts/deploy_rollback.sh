#!/usr/bin/env bash
# deploy_rollback.sh - Instalacao Atomica (preservando symlinks SONAME) e Rollback Seguro
# Parte da skill deep-code-opt
set -euo pipefail

ACTION="${1:-}"

verify_candidate() {
    local target="$1"
    if [[ ! -f "$target" ]]; then
        echo "[ERRO] Arquivo inexistente: $target" >&2
        return 1
    fi
    if [[ "$target" == *.so* ]]; then
        if LC_ALL=C readelf -d "$target" 2>/dev/null | grep -qi "unknown"; then
            echo "[ERRO] Secao .dynamic corrompida em $target" >&2
            return 1
        fi
        python3 - "$target" <<'PY'
import ctypes, sys
ctypes.CDLL(__import__("os").path.abspath(sys.argv[1]))
print("  [OK] Smoke test dlopen aprovado antes da instalacao.")
PY
    elif [[ -x "$target" ]]; then
        if ! file "$target" | grep -qiE "ELF|script"; then
            echo "[ERRO] $target nao e ELF nem script executavel" >&2
            return 1
        fi
        if file "$target" | grep -qi "ELF"; then
            local ldd_out
            ldd_out="$(LC_ALL=C ldd "$target" 2>&1 || true)"
            if grep -q "not found" <<<"$ldd_out"; then
                echo "[ERRO] Dependencias dinamicas ausentes para $target:" >&2
                grep "not found" <<<"$ldd_out" >&2
                return 1
            fi
        fi
        echo "  [OK] Executavel validado antes da instalacao."
    fi
}

warn_package_owner() {
    local path="$1"
    if command -v pacman >/dev/null 2>&1 && pacman -Qo "$path" >/dev/null 2>&1; then
        echo "  [AVISO] $path pertence ao pacote '$(pacman -Qoq "$path")': o proximo upgrade desse pacote sobrescreve este deploy."
    elif command -v dpkg >/dev/null 2>&1 && dpkg -S "$path" >/dev/null 2>&1; then
        echo "  [AVISO] $path pertence a um pacote dpkg: o proximo upgrade sobrescreve este deploy."
    fi
}

check_service() {
    local unit="$1"
    [[ -z "$unit" ]] && return 0
    sudo systemctl restart "$unit"
    sleep 2
    if ! systemctl is-active --quiet "$unit"; then
        echo "[ERRO] Servico $unit nao ficou ativo apos o deploy (rode --rollback)." >&2
        systemctl status "$unit" --no-pager -n 20 >&2 || true
        return 1
    fi
    echo "  [OK] Servico $unit ativo."
}

install_atomic() {
    local src="$1"
    local dest="$2"

    # Resolver symlink para nunca destruir o SONAME com mv
    local real_dest="$dest"
    if [[ -L "$dest" ]]; then
        real_dest="$(readlink -f "$dest")"
        echo "  [INFO] Destino e symlink ($dest -> $real_dest); substituindo o alvo real."
    fi

    local mode="755"
    if [[ -e "$real_dest" ]]; then
        mode="$(stat -c '%a' "$real_dest")"
    fi

    local src_sha
    src_sha="$(sha256sum "$src" | awk '{print $1}')"
    local temp_dest
    temp_dest="$(dirname "$real_dest")/.deep-code-opt.$(basename "$real_dest").tmp.$$"
    trap 'sudo rm -f "$temp_dest" 2>/dev/null || true' RETURN

    sudo cp "$src" "$temp_dest"
    sudo chmod "$mode" "$temp_dest"
    sudo mv -f "$temp_dest" "$real_dest"

    if [[ "$real_dest" == *.so* ]] || [[ "$dest" == *.so* ]]; then
        sudo ldconfig
    fi

    local dst_sha
    dst_sha="$(sha256sum "$real_dest" | awk '{print $1}')"
    if [[ "$src_sha" != "$dst_sha" ]]; then
        echo "[ERRO CRITICO] SHA-256 divergente apos copia! src=$src_sha dst=$dst_sha" >&2
        return 1
    fi
    echo "  [OK] SHA-256 verificado em producao: $dst_sha (modo $mode)"
    warn_package_owner "$real_dest"
}

# Opcional em qualquer acao: --service <unit> reinicia o servico e exige que fique ativo.
SERVICE=""
ARGS=()
for ((i = 1; i <= $#; i++)); do
    if [[ "${!i}" == "--service" ]]; then
        j=$((i + 1)); SERVICE="${!j:-}"; i=$j
        if [[ -z "$SERVICE" || "$SERVICE" == --* ]]; then
            echo "[ERRO] --service exige o nome da unit systemd" >&2
            exit 1
        fi
    else
        ARGS+=("${!i}")
    fi
done
set -- "${ARGS[@]}"

if [[ "$ACTION" == "--deploy" ]]; then
    if [[ $# -lt 3 ]]; then
        echo "Uso: $0 --deploy <origem> <destino> [--service <unit>]"
        exit 1
    fi
    SRC="$2"
    DEST="$3"

    echo "=== [DEPLOY 1/2] Validacao pre-instalacao de $SRC ==="
    verify_candidate "$SRC"

    echo "=== [DEPLOY 2/2] Instalacao atomica em $DEST ==="
    install_atomic "$SRC" "$DEST"
    check_service "$SERVICE"
    echo "=== [SUCESSO] Deploy atomico concluido ==="

elif [[ "$ACTION" == "--rollback" ]]; then
    if [[ $# -lt 3 ]]; then
        echo "Uso: $0 --rollback <destino> <backup_original>"
        exit 1
    fi
    DEST="$2"
    BACKUP="$3"

    echo "=== [ROLLBACK] Validando backup $BACKUP ==="
    verify_candidate "$BACKUP"

    echo "=== [ROLLBACK] Restaurando $BACKUP em $DEST ==="
    install_atomic "$BACKUP" "$DEST"
    check_service "$SERVICE"
    echo "=== [SUCESSO] Rollback concluido ==="

else
    echo "Uso:"
    echo "  $0 --deploy <origem> <destino> [--service <unit>]"
    echo "  $0 --rollback <destino> <backup_original> [--service <unit>]"
    exit 1
fi
