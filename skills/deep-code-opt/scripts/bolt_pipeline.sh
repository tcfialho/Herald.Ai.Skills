#!/usr/bin/env bash
# bolt_pipeline.sh - Pipeline LLVM BOLT (Fase 7 Opcional do perfil c-cpp-native)
# Parte da skill deep-code-opt
set -euo pipefail

if [[ $# -lt 2 ]]; then
    echo "Uso: $0 <target_binary_or_so> <comando_treino_harness...>"
    exit 1
fi

TARGET="$1"
shift
# Preserva aspas/espacos de cada argumento; uma unica string com espacos continua aceita (executada via bash -c).
if [[ $# -eq 1 && "$1" == *" "* ]]; then
    TRAIN_CMD=(bash -c "$1")
else
    TRAIN_CMD=("$@")
fi
MIN_SAMPLES="${BOLT_MIN_SAMPLES:-50000}"   # meta de densidade (references/bolt-workout-audit.md)

if [[ ! -f "$TARGET" ]]; then
    echo "[ERRO] Alvo inexistente: $TARGET" >&2
    exit 1
fi

WORKDIR="$(dirname "$TARGET")"
BINNAME="$(basename "$TARGET")"
PERF_DATA="${WORKDIR}/${BINNAME}.perf.data"
FDATA="${WORKDIR}/${BINNAME}.fdata"
BOLTED="${TARGET}.bolt"

IS_SHARED=0
if [[ "$TARGET" == *.so* ]] || LC_ALL=C readelf -h "$TARGET" | grep -q "DYN (Shared object file)"; then
    IS_SHARED=1
fi

# 1. Validar DT_RELR e Build-ID antes do BOLT
if [[ "$IS_SHARED" -eq 1 ]] && LC_ALL=C readelf -d "$TARGET" | grep -qi "RELR"; then
    echo "[ERRO] $TARGET contem DT_RELR. Re-linke com -Wl,-z,nopack-relative-relocs antes do BOLT." >&2
    exit 1
fi

BUILD_ID="$(LC_ALL=C readelf -n "$TARGET" | awk '/Build ID:/ {print $3; exit}')"
if [[ -z "$BUILD_ID" ]]; then
    echo "[AVISO] Build-ID nao encontrado em $TARGET." >&2
else
    echo "=== [BOLT 0/4] Build-ID verificado: $BUILD_ID ==="
fi

# 2. Descoberta segura de P-Core (evitando CPU 0 e irmao HT da CPU 0) e evento PMU
P_CORE="$(python3 - <<'PY'
import os
def parse_list(s):
    out = []
    for part in s.strip().split(","):
        if not part: continue
        if "-" in part:
            a, b = map(int, part.split("-", 1))
            out.extend(range(a, b + 1))
        else:
            out.append(int(part))
    return out

siblings0 = set()
sib_path = "/sys/devices/system/cpu/cpu0/topology/thread_siblings_list"
if os.path.exists(sib_path):
    siblings0 = set(parse_list(open(sib_path).read()))
else:
    siblings0 = {0}

candidates = []
if os.path.exists("/sys/devices/cpu_core/cpus"):
    candidates = parse_list(open("/sys/devices/cpu_core/cpus").read())
elif os.path.exists("/sys/devices/system/cpu/online"):
    candidates = parse_list(open("/sys/devices/system/cpu/online").read())

good = [c for c in candidates if c not in siblings0]
print(good[0] if good else (candidates[0] if candidates else 2))
PY
)"

PERF_EVENT="cycles:u"
if [[ -d "/sys/devices/cpu_core" ]]; then
    PERF_EVENT="cpu_core/cycles/u"
fi

# perf sem privilegio so funciona com perf_event_paranoid <= 1
PERF=(perf)
if (( $(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo 2) > 1 )); then
    PERF=(sudo perf)
fi

echo "=== [BOLT 1/4] Amostragem LBR (evento=$PERF_EVENT, core=$P_CORE) ==="
rm -f "$PERF_DATA" "$FDATA"

PRELOAD_ENV=()
[[ "$IS_SHARED" -eq 1 ]] && PRELOAD_ENV=(env "LD_PRELOAD=$(readlink -f "$TARGET")")   # dentro do comando: sudo descarta LD_PRELOAD
"${PERF[@]}" record \
    -e "$PERF_EVENT" -j any,u -o "$PERF_DATA" -- \
    taskset -c "$P_CORE" "${PRELOAD_ENV[@]}" "${TRAIN_CMD[@]}"   # env DEPOIS do taskset: so o treino mapeia a lib (senao perf2bolt erra a base e gera perfil vazio)

[[ "${PERF[0]}" == sudo ]] && sudo chown "$(id -u):$(id -g)" "$PERF_DATA"

# Densidade amostral e identidade do binario perfilado (antes de gastar tempo no perf2bolt/BOLT)
# Conta so amostras cujo IP cai no proprio alvo (amostras de outras libs nao ajudam o BOLT).
TARGET_ABS="$(readlink -f "$TARGET")"
SAMPLES="$( { perf script -i "$PERF_DATA" -F ip,dso 2>/dev/null || true; } | grep -cF "(${TARGET_ABS})" || true)"
echo "  - Amostras LBR no alvo $BINNAME: $SAMPLES (minimo: $MIN_SAMPLES)"
if (( SAMPLES < MIN_SAMPLES )); then
    echo "[ERRO] Amostras insuficientes ($SAMPLES < $MIN_SAMPLES). Aumente as iteracoes do treino (ou ajuste BOLT_MIN_SAMPLES com justificativa no bolt_report.md)." >&2
    exit 1
fi
if [[ -n "$BUILD_ID" ]] && ! perf buildid-list -i "$PERF_DATA" 2>/dev/null | grep -qi "$BUILD_ID"; then
    echo "[ERRO] Build-ID $BUILD_ID nao aparece em $PERF_DATA: o binario executado no treino nao e $TARGET." >&2
    exit 1
fi

echo "=== [BOLT 2/4] Conversao LBR para FDATA via perf2bolt ==="
perf2bolt -p "$PERF_DATA" -o "$FDATA" "$TARGET"
if [[ ! -s "$FDATA" ]]; then
    echo "[ERRO] $FDATA vazio: as amostras nao foram atribuidas ao alvo (binario/base de carga divergente). Nao rode o BOLT." >&2
    exit 1
fi

JUMP_FLAG="--jump-tables=none"
if [[ "$IS_SHARED" -eq 0 ]]; then
    JUMP_FLAG="--jump-tables=move"
fi

echo "=== [BOLT 3/4] Reordenacao Pos-Link com LLVM BOLT ($JUMP_FLAG) ==="
llvm-bolt "$TARGET" \
    -o "$BOLTED" \
    --data "$FDATA" \
    "$JUMP_FLAG" \
    -reorder-blocks=ext-tsp \
    -reorder-functions=cdsort \
    -split-functions \
    -split-all-cold \
    -dyno-stats

echo "=== [BOLT 4/4] Verificacao de Integridade ELF (locale-independente) ==="
if LC_ALL=C readelf -d "$BOLTED" 2>/dev/null | grep -qi "unknown"; then
    echo "[ERRO CRITICO] Secao .dynamic corrompida em $BOLTED!" >&2
    exit 1
fi

if [[ "$IS_SHARED" -eq 1 ]]; then
    python3 - "$BOLTED" <<'PY'
import ctypes, sys
ctypes.CDLL(__import__("os").path.abspath(sys.argv[1]))
print("  [OK] Shared library carregada via dlopen com sucesso!")
PY
else
    LC_ALL=C readelf -h "$BOLTED" >/dev/null
    echo "  [OK] Cabecalho ELF do executavel verificado!"
fi

echo "=== [SUCESSO] Binario BOLT gerado e verificado: $BOLTED ==="
