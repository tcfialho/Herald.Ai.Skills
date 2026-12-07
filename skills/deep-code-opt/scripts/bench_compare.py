#!/usr/bin/env python3
"""
bench_compare.py - Comparador estatistico pareado (ABBA/BAAB, Mediana +- MAD, MDE)
Parte da skill deep-code-opt (nucleo agnostico de linguagem).

Codigos de saida:
  0 = WIN (ganho significativo, sem regressao de guarda, corretude OK) ou OK em modos aa/asis
  1 = TIE (empate / dentro do ruido ou abaixo do limiar efetivo)
  2 = REGRESSION (regressao na metrica primaria ou em metrica de guarda)
  3 = CORRECTNESS_FAIL (divergencia de hash/saida)
  4 = INVALID_MEASUREMENT (candidato ausente, orcamento de tempo excedido, n insuficiente, saida nao deterministica, erro de execucao)
  5 = AMDAHL_SUSPECT (ganho maior que o teto fisico dado pela fracao do perfil; investigar antes de aceitar)
"""

import argparse
import ctypes
import glob
import hashlib
import json
import math
import os
import shlex
import statistics
import subprocess
import sys
import time


EXIT_WIN = 0
EXIT_TIE = 1
EXIT_REGRESSION = 2
EXIT_CORRECTNESS = 3
EXIT_INVALID = 4
EXIT_AMDAHL = 5


def get_cpu_temp():
    """Le temperatura do pacote CPU (Intel, AMD ou thermal_zone). Retorna float ou None."""
    try:
        out = subprocess.check_output(["sensors"], text=True, stderr=subprocess.DEVNULL, timeout=3)
        for marker in ("Package id 0:", "Tctl:", "Tdie:"):
            for line in out.splitlines():
                if marker in line:
                    part = line.split(":", 1)[1].split("°C")[0].split("C")[0].strip().replace("+", "")
                    return float(part.split()[0])
    except Exception:
        pass

    try:
        for ztype_path in sorted(glob.glob("/sys/class/thermal/thermal_zone*/type")):
            with open(ztype_path, "r", encoding="utf-8") as f:
                ztype = f.read().strip().lower()
            if any(k in ztype for k in ("x86_pkg_temp", "k10temp", "coretemp", "acpitz")):
                tpath = os.path.join(os.path.dirname(ztype_path), "temp")
                with open(tpath, "r", encoding="utf-8") as f:
                    val = float(f.read().strip())
                return val / 1000.0 if val > 200 else val
    except Exception:
        pass
    return None


def wait_for_cooling(max_temp=75.0, max_wait_s=15.0, warned_state=None):
    """Aguarda resfriamento em loop ate <= max_temp ou atingir max_wait_s. Retorna tempo gasto."""
    t = get_cpu_temp()
    if t is None:
        if warned_state is not None and not warned_state.get("temp_warned"):
            print("[AVISO] Sensor termico indisponivel; monitoramento de temperatura desativado.", file=sys.stderr)
            warned_state["temp_warned"] = True
        return 0.0
    if t <= max_temp:
        return 0.0
    waited = 0.0
    while t is not None and t > max_temp and waited < max_wait_s:
        time.sleep(2.0)
        waited += 2.0
        t = get_cpu_temp()
    return waited


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def calc_median_mad(samples):
    med = statistics.median(samples)
    mad = statistics.median([abs(x - med) for x in samples])
    mad_pct = (mad / abs(med) * 100.0) if med != 0 else 0.0
    return med, mad, mad_pct


def parse_run_output(stdout_text, elapsed_ms, json_output=False):
    """Extrai metrica primaria, hash de integridade e metricas de guarda."""
    stdout_stripped = stdout_text.strip()
    if json_output:
        lines = [ln.strip() for ln in stdout_stripped.splitlines() if ln.strip()]
        if not lines:
            raise ValueError("stdout vazio no modo --json-output")
        payload = json.loads(lines[-1])
        if "metric" not in payload:
            raise ValueError("JSON de saida nao contem chave obrigatoria 'metric'")
        metric = float(payload["metric"])
        out_hash = str(payload.get("sha256", "")) or hashlib.sha256(stdout_stripped.encode("utf-8")).hexdigest()
        guards = {k: float(v) for k, v in (payload.get("guards") or {}).items()}
        for k, v in (payload.get("guard_directions") or {}).items():
            GUARD_DIRECTIONS.setdefault(k, str(v))
        return metric, out_hash, guards

    out_hash = hashlib.sha256(stdout_stripped.encode("utf-8")).hexdigest()
    return elapsed_ms, out_hash, {}


GUARD_DIRECTIONS = {}  # nome da guarda -> "lower" | "higher" (preenchido por --guard-higher e pelo payload JSON)


def paired_guard_deltas(vals_a, vals_b):
    """Deltas relativos pareados (%) de uma guarda; pares alinhados pela ordem de coleta."""
    return [((b - a) / abs(a)) * 100.0 for a, b in zip(vals_a, vals_b) if a != 0]


def verify_shared_lib(lib_path):
    """Prova que o loader consegue carregar a biblioteca antes de medir."""
    try:
        ctypes.CDLL(os.path.abspath(lib_path))
    except OSError as e:
        raise RuntimeError(f"Loader rejeitou biblioteca {lib_path}: {e}") from e


def run_once(cmd_tokens, lib_path=None, p_core=None, json_output=False, timeout_s=None):
    env = os.environ.copy()
    if lib_path is not None:
        if not os.path.isfile(lib_path):
            raise FileNotFoundError(f"Candidato inexistente: {lib_path}")
        env["LD_PRELOAD"] = os.path.abspath(lib_path)

    full_cmd = (["taskset", "-c", str(p_core)] if p_core is not None else []) + cmd_tokens
    start = time.perf_counter()
    res = subprocess.run(
        full_cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        timeout=timeout_s,
    )
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    if lib_path is not None and ("ERROR: ld.so: object" in res.stderr or "cannot be preloaded" in res.stderr):
        raise RuntimeError(f"ld.so ignorou LD_PRELOAD ({lib_path}): {res.stderr.strip()[:400]}")
    if res.returncode != 0:
        raise RuntimeError(
            f"Comando falhou (rc={res.returncode}): {' '.join(full_cmd)}\nstderr: {res.stderr.strip()[:400]}"
        )
    metric, out_hash, guards = parse_run_output(res.stdout, elapsed_ms, json_output=json_output)
    return metric, out_hash, guards


def parse_candidate_spec(spec):
    if "=" in spec:
        name, path = spec.split("=", 1)
    else:
        name, path = os.path.basename(spec), spec
    if not path or not os.path.isfile(path):
        return name, path, None
    return name, os.path.abspath(path), sha256_file(path)


def write_json(path, data):
    if not path:
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(
        description="Comparador estatistico pareado (ABBA/BAAB, Mediana +- MAD, MDE, guardas e corretude)"
    )
    parser.add_argument("--mode", choices=["compare", "aa", "asis"], default="compare",
                        help="compare (A vs B), aa (calibracao A vs A), asis (medicao baseline)")
    # Modo biblioteca (.so via LD_PRELOAD)
    parser.add_argument("--candidate-a", help="Candidato A como Nome=/caminho/lib.so (modo LD_PRELOAD)")
    parser.add_argument("--candidate-b", help="Candidato B como Nome=/caminho/lib.so (modo LD_PRELOAD)")
    parser.add_argument("--cmd", help="Comando de benchmark compartilhado (modo LD_PRELOAD)")
    # Modo comando generico (qualquer linguagem/binario/script)
    parser.add_argument("--cmd-a", help="Comando completo do candidato A (modo generico)")
    parser.add_argument("--cmd-b", help="Comando completo do candidato B (modo generico)")
    parser.add_argument("--name-a", default="Baseline", help="Rotulo do candidato A (modo generico)")
    parser.add_argument("--name-b", default="Candidato", help="Rotulo do candidato B (modo generico)")

    parser.add_argument("--rounds", type=int, default=4, help="Numero de ciclos ABBA/BAAB (cada ciclo = 2 pares; padrao 4 = 8 pares)")
    parser.add_argument("--min-pairs", type=int, default=4, help="Numero minimo de pares para validade estatistica (padrao 4)")
    parser.add_argument("--warmup", type=int, default=1, help="Iteracoes de aquecimento descartadas por candidato (padrao 1)")
    parser.add_argument("--pcore", type=int, default=None, help="Core para afinidade via taskset (opcional)")
    parser.add_argument("--max-temp", type=float, default=75.0, help="Limiar termico em °C (padrao 75.0)")
    parser.add_argument("--max-seconds", type=float, default=60.0, help="Orcamento maximo de medicao em segundos (padrao 60.0; aborta se exceder)")
    parser.add_argument("--direction", choices=["lower", "higher"], default="lower",
                        help="lower = menor e melhor (latencia); higher = maior e melhor (throughput)")
    parser.add_argument("--json-output", action="store_true",
                        help="Ler metrica, sha256 e guards da ultima linha JSON do stdout")
    parser.add_argument("--check-hash", action="store_true",
                        help="Exigir igualdade exata de hash (sha256) entre A e B (ativo por padrao em compare)")
    parser.add_argument("--skip-correctness", action="store_true",
                        help="Pular verificacao de hash (marca correctness_ok=null; nunca finge true)")
    parser.add_argument("--min-gain-pct", type=float, default=0.5, help="Ganho minimo absoluto em %% (padrao 0.5)")
    parser.add_argument("--sigma-k", type=float, default=2.0, help="Multiplicador de MAD/ruido (padrao 2.0)")
    parser.add_argument("--aa-json", help="Caminho para aa.json da Fase 1 para incorporar piso de ruido")
    parser.add_argument("--aa-noise-pct", type=float, default=0.0, help="Piso de ruido A/A em %% (alternativa a --aa-json)")
    parser.add_argument("--guard-max-regression-pct", type=float, default=0.5,
                        help="Regressao maxima tolerada em metricas de guarda em %% (padrao 0.5)")
    parser.add_argument("--guard-higher", default="",
                        help="Guardas em que MAIOR e melhor (ex.: fps,throughput), separadas por virgula; as demais sao 'menor e melhor'")
    parser.add_argument("--profile-share-pct", type=float, default=None,
                        help="Fracao do perfil ocupada pelo alvo em %% (checagem de teto de Amdahl; WIN acima do teto vira AMDAHL_SUSPECT)")
    parser.add_argument("--module-reloads", type=int, default=0,
                        help="Recargas de modulo/servico feitas nesta bateria (registrado no JSON para o contrato)")
    parser.add_argument("--out-json", help="Arquivo JSON de saida para registro/contrato")

    args = parser.parse_args()
    for gname in filter(None, (s.strip() for s in args.guard_higher.split(","))):
        GUARD_DIRECTIONS[gname] = "higher"

    # Resolver configuracao de A e B
    lib_a = lib_b = None
    sha_a = sha_b = None
    if args.candidate_a or args.candidate_b:
        if not args.cmd:
            print("[ERRO] Modo --candidate-a/b exige --cmd.", file=sys.stderr)
            sys.exit(EXIT_INVALID)
        cmd_a = shlex.split(args.cmd)
        cmd_b = list(cmd_a)
        if not args.candidate_a:
            print("[ERRO] --candidate-a obrigatorio.", file=sys.stderr)
            sys.exit(EXIT_INVALID)
        name_a, lib_a, sha_a = parse_candidate_spec(args.candidate_a)
        if sha_a is None:
            print(f"[INVALID_MEASUREMENT] Candidato A inexistente: {lib_a}", file=sys.stderr)
            write_json(args.out_json, {"verdict": "INVALID_MEASUREMENT", "reason": f"Candidato A inexistente: {lib_a}"})
            sys.exit(EXIT_INVALID)
        try:
            verify_shared_lib(lib_a)
        except Exception as e:
            print(f"[INVALID_MEASUREMENT] {e}", file=sys.stderr)
            write_json(args.out_json, {"verdict": "INVALID_MEASUREMENT", "reason": str(e)})
            sys.exit(EXIT_INVALID)
        if args.mode == "compare":
            if not args.candidate_b:
                print("[ERRO] Modo compare exige --candidate-b.", file=sys.stderr)
                sys.exit(EXIT_INVALID)
            name_b, lib_b, sha_b = parse_candidate_spec(args.candidate_b)
            if sha_b is None:
                print(f"[INVALID_MEASUREMENT] Candidato B inexistente: {lib_b}", file=sys.stderr)
                write_json(args.out_json, {"verdict": "INVALID_MEASUREMENT", "reason": f"Candidato B inexistente: {lib_b}"})
                sys.exit(EXIT_INVALID)
            try:
                verify_shared_lib(lib_b)
            except Exception as e:
                print(f"[INVALID_MEASUREMENT] {e}", file=sys.stderr)
                write_json(args.out_json, {"verdict": "INVALID_MEASUREMENT", "reason": str(e)})
                sys.exit(EXIT_INVALID)
        else:
            name_b, lib_b, sha_b = f"{name_a}(A2)", lib_a, sha_a
    elif args.cmd_a:
        cmd_a = shlex.split(args.cmd_a)
        name_a = args.name_a
        if args.mode == "compare":
            if not args.cmd_b:
                print("[ERRO] Modo compare com --cmd-a exige --cmd-b.", file=sys.stderr)
                sys.exit(EXIT_INVALID)
            cmd_b = shlex.split(args.cmd_b)
            name_b = args.name_b
        else:
            cmd_b = list(cmd_a)
            name_b = f"{name_a}(A2)"
    else:
        print("[ERRO] Forneca (--candidate-a + --cmd) ou --cmd-a.", file=sys.stderr)
        sys.exit(EXIT_INVALID)

    expected_pairs = args.rounds * 2 if args.mode != "asis" else args.rounds * 2
    if args.mode != "asis" and expected_pairs < args.min_pairs:
        msg = f"Numero de pares planejado ({expected_pairs}) menor que --min-pairs ({args.min_pairs})."
        print(f"[INVALID_MEASUREMENT] {msg}", file=sys.stderr)
        write_json(args.out_json, {"verdict": "INVALID_MEASUREMENT", "reason": msg})
        sys.exit(EXIT_INVALID)

    # Carregar piso de ruido A/A se fornecido (ausente/invalido = INVALID_MEASUREMENT)
    aa_noise_pct = args.aa_noise_pct
    aa_guard_noise = {}
    if args.aa_json:
        try:
            with open(args.aa_json, "r", encoding="utf-8") as f:
                aa_data = json.load(f)
            if "mad_pct_max" not in aa_data:
                raise ValueError("chave 'mad_pct_max' ausente em aa.json")
            aa_noise_pct = max(aa_noise_pct, float(aa_data["mad_pct_max"]))
            aa_guard_noise = {k: float(v) for k, v in (aa_data.get("guard_noise_pct") or {}).items()}
        except Exception as e:
            msg = f"Falha ao carregar --aa-json ({args.aa_json}): {e}"
            print(f"[INVALID_MEASUREMENT] {msg}", file=sys.stderr)
            write_json(args.out_json, {"mode": args.mode, "verdict": "INVALID_MEASUREMENT", "reason": msg})
            sys.exit(EXIT_INVALID)

    warned_state = {}
    cooling_secs = 0.0
    meas_start = time.perf_counter()

    def remaining_budget():
        elapsed = (time.perf_counter() - meas_start) - cooling_secs
        rem = args.max_seconds - elapsed
        if rem <= 0.0:
            msg = f"Orcamento de tempo excedido: {elapsed:.2f}s > {args.max_seconds:.1f}s (medicao abortada)."
            print(f"[INVALID_MEASUREMENT] {msg}", file=sys.stderr)
            write_json(args.out_json, {
                "mode": args.mode,
                "verdict": "INVALID_MEASUREMENT",
                "budget_exceeded": True,
                "bench_secs": round(elapsed, 3),
                "cooling_secs": round(cooling_secs, 3),
                "reason": msg,
            })
            sys.exit(EXIT_INVALID)
        return rem

    # Aquecimento (fora das amostras, com timeout respeitando o orcamento)
    try:
        for _ in range(args.warmup):
            run_once(cmd_a, lib_a, args.pcore, args.json_output, timeout_s=remaining_budget())
            if args.mode == "compare":
                run_once(cmd_b, lib_b, args.pcore, args.json_output, timeout_s=remaining_budget())
    except subprocess.TimeoutExpired:
        elapsed = (time.perf_counter() - meas_start) - cooling_secs
        msg = f"Timeout no aquecimento: orcamento de {args.max_seconds:.1f}s excedido ({elapsed:.2f}s)."
        print(f"[INVALID_MEASUREMENT] {msg}", file=sys.stderr)
        write_json(args.out_json, {"mode": args.mode, "verdict": "INVALID_MEASUREMENT", "budget_exceeded": True, "bench_secs": round(elapsed, 3), "reason": msg})
        sys.exit(EXIT_INVALID)
    except Exception as e:
        msg = f"Falha no aquecimento: {e}"
        print(f"[INVALID_MEASUREMENT] {msg}", file=sys.stderr)
        write_json(args.out_json, {"verdict": "INVALID_MEASUREMENT", "reason": msg})
        sys.exit(EXIT_INVALID)

    samples_a = []
    samples_b = []
    paired_deltas_pct = []
    hashes_a = set()
    hashes_b = set()
    guards_a = {}
    guards_b = {}

    def record_guards(target_dict, g):
        for k, v in g.items():
            target_dict.setdefault(k, []).append(v)

    def check_budget():
        elapsed = (time.perf_counter() - meas_start) - cooling_secs
        if elapsed > args.max_seconds:
            msg = f"Orcamento de tempo excedido: {elapsed:.2f}s > {args.max_seconds:.1f}s (medicao abortada)."
            print(f"[INVALID_MEASUREMENT] {msg}", file=sys.stderr)
            write_json(args.out_json, {
                "mode": args.mode,
                "verdict": "INVALID_MEASUREMENT",
                "budget_exceeded": True,
                "bench_secs": round(elapsed, 3),
                "cooling_secs": round(cooling_secs, 3),
                "reason": msg,
            })
            sys.exit(EXIT_INVALID)

    print(f"=== [{args.mode.upper()}] {name_a} vs {name_b} ({args.rounds} ciclos ABBA/BAAB = {args.rounds * 2} pares) ===")

    try:
        for r in range(args.rounds):
            cooling_secs += wait_for_cooling(args.max_temp, warned_state=warned_state)
            check_budget()

            if args.mode == "asis":
                m1, h1, g1 = run_once(cmd_a, lib_a, args.pcore, args.json_output, timeout_s=remaining_budget())
                m2, h2, g2 = run_once(cmd_a, lib_a, args.pcore, args.json_output, timeout_s=remaining_budget())
                samples_a.extend([m1, m2])
                hashes_a.update([h1, h2])
                record_guards(guards_a, g1)
                record_guards(guards_a, g2)
            elif r % 2 == 0:
                # Ciclo par: A1 -> B1 -> B2 -> A2
                ma1, ha1, ga1 = run_once(cmd_a, lib_a, args.pcore, args.json_output, timeout_s=remaining_budget())
                mb1, hb1, gb1 = run_once(cmd_b, lib_b, args.pcore, args.json_output, timeout_s=remaining_budget())
                mb2, hb2, gb2 = run_once(cmd_b, lib_b, args.pcore, args.json_output, timeout_s=remaining_budget())
                ma2, ha2, ga2 = run_once(cmd_a, lib_a, args.pcore, args.json_output, timeout_s=remaining_budget())
                samples_a.extend([ma1, ma2])
                samples_b.extend([mb1, mb2])
                hashes_a.update([ha1, ha2])
                hashes_b.update([hb1, hb2])
                record_guards(guards_a, ga1); record_guards(guards_a, ga2)
                record_guards(guards_b, gb1); record_guards(guards_b, gb2)
                if ma1 != 0: paired_deltas_pct.append(((mb1 - ma1) / abs(ma1)) * 100.0)
                if ma2 != 0: paired_deltas_pct.append(((mb2 - ma2) / abs(ma2)) * 100.0)
            else:
                # Ciclo impar: B1 -> A1 -> A2 -> B2 (alternancia BAAB)
                mb1, hb1, gb1 = run_once(cmd_b, lib_b, args.pcore, args.json_output, timeout_s=remaining_budget())
                ma1, ha1, ga1 = run_once(cmd_a, lib_a, args.pcore, args.json_output, timeout_s=remaining_budget())
                ma2, ha2, ga2 = run_once(cmd_a, lib_a, args.pcore, args.json_output, timeout_s=remaining_budget())
                mb2, hb2, gb2 = run_once(cmd_b, lib_b, args.pcore, args.json_output, timeout_s=remaining_budget())
                samples_a.extend([ma1, ma2])
                samples_b.extend([mb1, mb2])
                hashes_a.update([ha1, ha2])
                hashes_b.update([hb1, hb2])
                record_guards(guards_a, ga1); record_guards(guards_a, ga2)
                record_guards(guards_b, gb1); record_guards(guards_b, gb2)
                if ma1 != 0: paired_deltas_pct.append(((mb1 - ma1) / abs(ma1)) * 100.0)
                if ma2 != 0: paired_deltas_pct.append(((mb2 - ma2) / abs(ma2)) * 100.0)

            check_budget()
    except subprocess.TimeoutExpired:
        elapsed = (time.perf_counter() - meas_start) - cooling_secs
        msg = f"Timeout de subprocesso: orcamento de {args.max_seconds:.1f}s excedido ({elapsed:.2f}s)."
        print(f"[INVALID_MEASUREMENT] {msg}", file=sys.stderr)
        write_json(args.out_json, {"mode": args.mode, "verdict": "INVALID_MEASUREMENT", "budget_exceeded": True, "bench_secs": round(elapsed, 3), "reason": msg})
        sys.exit(EXIT_INVALID)
    except Exception as e:
        msg = f"Erro durante medicao: {e}"
        print(f"[INVALID_MEASUREMENT] {msg}", file=sys.stderr)
        write_json(args.out_json, {"mode": args.mode, "verdict": "INVALID_MEASUREMENT", "reason": msg})
        sys.exit(EXIT_INVALID)

    bench_secs = (time.perf_counter() - meas_start) - cooling_secs
    med_a, mad_a, mad_a_pct = calc_median_mad(samples_a)

    if args.mode == "asis":
        result = {
            "mode": "asis",
            "verdict": "OK",
            "bench_secs": round(bench_secs, 3),
            "cooling_secs": round(cooling_secs, 3),
            "n_samples": len(samples_a),
            "median": round(med_a, 4),
            "mad": round(mad_a, 4),
            "mad_pct": round(mad_a_pct, 4),
            "sha256_outputs": sorted(hashes_a),
            "candidate_a": {"name": name_a, "lib": lib_a, "sha256": sha_a},
        }
        write_json(args.out_json, result)
        print(f"[AS-IS OK] {name_a}: mediana={med_a:.3f} +- {mad_a:.3f} ({mad_a_pct:.3f}%) em {bench_secs:.2f}s")
        sys.exit(EXIT_WIN)

    med_b, mad_b, mad_b_pct = calc_median_mad(samples_b)
    delta_pct = ((med_b - med_a) / abs(med_a)) * 100.0 if med_a != 0 else 0.0
    paired_med_pct, paired_mad_pct, _ = calc_median_mad(paired_deltas_pct)
    mad_pct_max = max(mad_a_pct, mad_b_pct, paired_mad_pct)

    # Normalizar sinal de melhoria: improvement_pct > 0 significa MELHORA
    improvement_pct = -paired_med_pct if args.direction == "lower" else paired_med_pct

    # Limiar efetivo na MESMA UNIDADE (%) ancorado no A/A e no MAD pareado
    noise_floor_pct = max(aa_noise_pct, paired_mad_pct, (mad_a_pct + mad_b_pct) / 2.0)
    effective_threshold_pct = max(args.min_gain_pct, args.sigma_k * noise_floor_pct)
    mde_pct = max(args.min_gain_pct, args.sigma_k * mad_pct_max)

    # Corretude: em compare, checagem de hash e padrao (salvo --skip-correctness, que marca None e nao True)
    # Uma saida que varia entre execucoes do MESMO candidato (ex.: imprime o proprio tempo) nao serve de prova
    # de corretude: isso e erro do harness (INVALID_MEASUREMENT), nao do candidato (CORRECTNESS_FAIL).
    output_deterministic = len(hashes_a) == 1 and len(hashes_b) == 1
    do_check_hash = (args.check_hash or args.mode == "compare") and not args.skip_correctness
    correctness_checked = do_check_hash
    correctness_ok = None
    correctness_reason = ""
    if do_check_hash and output_deterministic:
        if hashes_a != hashes_b:
            correctness_ok = False
            correctness_reason = f"Hash divergiu: A={sorted(hashes_a)} vs B={sorted(hashes_b)}"
        else:
            correctness_ok = True
    elif do_check_hash:
        correctness_reason = (f"Saida nao deterministica (A tem {len(hashes_a)} hashes, B tem {len(hashes_b)}): "
                              "emita uma linha JSON com 'sha256' do resultado e use --json-output")

    # Metricas de guarda: UNIAO das chaves (guarda omitida em A ou B invalida a medicao)
    # Cada guarda tem sentido proprio (lower/higher) e limiar ancorado no proprio ruido pareado e no A/A.
    guard_results = {}
    guard_regressed = False
    guard_missing = []
    guard_noise_pct = {}
    all_guard_names = sorted(set(guards_a.keys()) | set(guards_b.keys()))
    for gname in all_guard_names:
        if gname not in guards_a or gname not in guards_b or len(guards_a[gname]) != len(samples_a) or len(guards_b[gname]) != len(samples_b):
            guard_missing.append(gname)
            continue
        g_direction = GUARD_DIRECTIONS.get(gname, "lower")
        g_pairs = paired_guard_deltas(guards_a[gname], guards_b[gname])
        g_delta_pct, g_mad_pct, _ = calc_median_mad(g_pairs) if g_pairs else (0.0, 0.0, 0.0)
        guard_noise_pct[gname] = round(g_mad_pct, 4)
        # Delta entre medianas cobre pares com A == 0 (ex.: frame drops), que o delta pareado descarta.
        ga_m, gb_m = calc_median_mad(guards_a[gname])[0], calc_median_mad(guards_b[gname])[0]
        if ga_m != 0:
            med_delta_pct = (gb_m - ga_m) / abs(ga_m) * 100.0
        else:
            med_delta_pct = 0.0 if gb_m == 0 else math.copysign(float("inf"), gb_m)
        sign = 1.0 if g_direction == "lower" else -1.0
        worsening_pct = max(sign * g_delta_pct, sign * med_delta_pct)
        g_threshold = max(args.guard_max_regression_pct, args.sigma_k * max(g_mad_pct, aa_guard_noise.get(gname, 0.0)))
        regressed = args.mode != "aa" and worsening_pct > g_threshold
        if regressed:
            guard_regressed = True
        guard_results[gname] = {
            "direction": g_direction,
            "med_a": round(calc_median_mad(guards_a[gname])[0], 4),
            "med_b": round(calc_median_mad(guards_b[gname])[0], 4),
            "delta_pct": round(g_delta_pct, 3),
            "median_delta_pct": med_delta_pct if math.isinf(med_delta_pct) else round(med_delta_pct, 3),
            "worsening_pct": worsening_pct if math.isinf(worsening_pct) else round(worsening_pct, 3),
            "threshold_pct": round(g_threshold, 3),
            "regressed": regressed,
        }

    # Checagem de teto de Amdahl
    # Teto fisico: eliminar por completo um trecho de s% do tempo reduz a latencia em s% e aumenta o throughput em s/(100-s).
    amdahl_warning = False
    amdahl_ceiling_pct = None
    if args.profile_share_pct is not None:
        s = min(max(args.profile_share_pct, 0.0), 99.9)
        amdahl_ceiling_pct = s if args.direction == "lower" else s / (100.0 - s) * 100.0
        amdahl_warning = improvement_pct > (amdahl_ceiling_pct * 1.5 + 1.0)

    if guard_missing:
        verdict = "INVALID_MEASUREMENT"
        exit_code = EXIT_INVALID
        correctness_reason = f"Guarda(s) ausente(s) ou incompleta(s) em um dos candidatos: {guard_missing}"
    elif args.mode == "aa":
        verdict = "OK"
        exit_code = EXIT_WIN
    elif do_check_hash and not output_deterministic:
        verdict = "INVALID_MEASUREMENT"
        exit_code = EXIT_INVALID
    elif correctness_ok is False:
        verdict = "CORRECTNESS_FAIL"
        exit_code = EXIT_CORRECTNESS
    elif guard_regressed or improvement_pct < -effective_threshold_pct:
        verdict = "REGRESSION"
        exit_code = EXIT_REGRESSION
    elif improvement_pct >= effective_threshold_pct and amdahl_warning:
        verdict = "AMDAHL_SUSPECT"
        exit_code = EXIT_AMDAHL
    elif improvement_pct >= effective_threshold_pct:
        verdict = "WIN"
        exit_code = EXIT_WIN
    else:
        verdict = "TIE"
        exit_code = EXIT_TIE

    result = {
        "mode": args.mode,
        "verdict": verdict,
        "direction": args.direction,
        "bench_secs": round(bench_secs, 3),
        "cooling_secs": round(cooling_secs, 3),
        "n_pairs": len(paired_deltas_pct),
        "median_a": round(med_a, 4),
        "mad_a": round(mad_a, 4),
        "mad_a_pct": round(mad_a_pct, 4),
        "median_b": round(med_b, 4),
        "mad_b": round(mad_b, 4),
        "mad_b_pct": round(mad_b_pct, 4),
        "delta_pct": round(delta_pct, 4),
        "paired_delta_pct": round(paired_med_pct, 4),
        "paired_mad_pct": round(paired_mad_pct, 4),
        "mad_pct_max": round(mad_pct_max, 4),
        "improvement_pct": round(improvement_pct, 4),
        "aa_noise_pct": round(aa_noise_pct, 4),
        "effective_threshold_pct": round(effective_threshold_pct, 4),
        "mde_pct": round(mde_pct, 4),
        "correctness_checked": correctness_checked,
        "correctness_ok": correctness_ok,
        "correctness_reason": correctness_reason,
        "guard_missing": guard_missing,
        "guard_regressed": guard_regressed,
        "guards": guard_results,
        "guard_noise_pct": guard_noise_pct,
        "output_deterministic": output_deterministic,
        "amdahl_warning": amdahl_warning,
        "profile_share_pct": args.profile_share_pct,
        "amdahl_ceiling_pct": None if amdahl_ceiling_pct is None else round(amdahl_ceiling_pct, 3),
        "candidates": {
            "a": {"name": name_a, "lib": lib_a, "sha256": sha_a},
            "b": {"name": name_b, "lib": lib_b, "sha256": sha_b},
        },
        "module_reloads": args.module_reloads,
    }
    write_json(args.out_json, result)

    print("-" * 82)
    print(f"{'Candidato':<24} | {'Mediana':<14} | {'MAD (% rel)':<18} | {'Delta Pareado'}")
    print("-" * 82)
    print(f"{name_a:<24} | {med_a:10.3f}     | +-{mad_a:7.3f} ({mad_a_pct:5.2f}%) | BASELINE")
    print(f"{name_b:<24} | {med_b:10.3f}     | +-{mad_b:7.3f} ({mad_b_pct:5.2f}%) | {paired_med_pct:+6.2f}% (MAD {paired_mad_pct:.2f}%)")
    print("-" * 82)
    print(f"Duracao: {bench_secs:.2f}s (resfriamento: {cooling_secs:.1f}s) | Limiar efetivo: {effective_threshold_pct:.2f}% | MDE: {mde_pct:.2f}%")
    if guard_results:
        print("Guardas:", ", ".join(f"{k}={v['delta_pct']:+.2f}%/med {v['median_delta_pct']:+.2f}%{' [REGRESSAO]' if v['regressed'] else ''}" for k, v in guard_results.items()))
    if amdahl_warning:
        print(f"[ALERTA AMDAHL] Ganho ({improvement_pct:.2f}%) excede o teto fisico ({amdahl_ceiling_pct:.2f}%) para alvo de {args.profile_share_pct:.2f}% do perfil! Investigar artefato.")
    if args.mode == "aa" and not output_deterministic:
        print("[AVISO] Saida nao deterministica no A/A: comparacoes com checagem de hash darao INVALID_MEASUREMENT. "
              "Emita JSON com 'sha256' do resultado (--json-output) ou declare tolerancia e use --skip-correctness.")
    if correctness_reason and verdict != "WIN":
        print(f"[MOTIVO] {correctness_reason}")
    print(f"[VEREDITO] {verdict}")
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
