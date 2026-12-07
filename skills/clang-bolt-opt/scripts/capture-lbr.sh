#!/bin/bash
# capture-lbr.sh: grava LBR (branch stack) de um comando ou do sistema inteiro por N segundos.
# Uso: capture-lbr.sh <saida.perf.data> <comando> [args...]   |   capture-lbr.sh <saida.perf.data> <segundos>
set -euo pipefail

OUTPUT_FILE="${1:-lbr-profile.perf.data}"
shift || true

EVENT="cycles:u"
[[ -d /sys/devices/cpu_core ]] && EVENT="cpu_core/cycles/u"   # Intel hibrido: LBR so nos P-cores

PARANOID="$(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo 2)"
SUDO=()
(( PARANOID > 1 )) && SUDO=(sudo)   # comando de usuario so precisa de sudo com paranoid > 1

if [[ $# -eq 0 || ( $# -eq 1 && "$1" =~ ^[0-9]+$ ) ]]; then
    SECONDS_TO_RECORD="${1:-30}"
    echo "==> Gravando LBR do sistema inteiro por ${SECONDS_TO_RECORD}s (evento ${EVENT})..."
    SUDO=(sudo)   # gravacao do sistema inteiro (-a) sempre exige privilegio
    sudo perf record -a -e "$EVENT" -j any,u -o "$OUTPUT_FILE" -- sleep "$SECONDS_TO_RECORD"
elif [[ $# -eq 1 && "$1" == *" "* ]]; then
    echo "==> Gravando LBR do comando: $1 (evento ${EVENT})"
    "${SUDO[@]}" perf record -e "$EVENT" -j any,u -o "$OUTPUT_FILE" -- bash -c "$1"
else
    echo "==> Gravando LBR do comando: $* (evento ${EVENT})"
    "${SUDO[@]}" perf record -e "$EVENT" -j any,u -o "$OUTPUT_FILE" -- "$@"
fi

if [[ ${#SUDO[@]} -gt 0 ]]; then
    sudo chown "$(id -u):$(id -g)" "$OUTPUT_FILE" 2>/dev/null || true
fi
echo "==> LBR gravado: $OUTPUT_FILE ($(du -h "$OUTPUT_FILE" | cut -f1))"
