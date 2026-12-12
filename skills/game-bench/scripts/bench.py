#!/usr/bin/env python3
"""bench.py — benchmark repetível do Cyberpunk 2077 (Steam/Proton) + métricas de frametime.

  bench.py run NOME [--cap off|N] [--set Chave=valor ...] [--no-kill]
  bench.py stats NOME_OU_DIR
  bench.py compare PREFIXO_A PREFIXO_B     (usa runs PREFIXO_A1, A2, ... e PREFIXO_B1, B2, ...)

Dados ficam em $GAME_BENCH_DIR (padrão ~/Documents/poc/game-bench/runs).
"""
import csv, glob, json, os, re, shutil, statistics as S, subprocess, sys, time

APPID = "1091500"
PFX = os.path.expanduser(f"~/.local/share/Steam/steamapps/compatdata/{APPID}/pfx/drive_c/users/steamuser")
BENCH_RESULTS = f"{PFX}/Documents/CD Projekt Red/Cyberpunk 2077/benchmarkResults"
USER_SETTINGS = f"{PFX}/AppData/Local/CD Projekt Red/Cyberpunk 2077/UserSettings.json"
RUNS = os.environ.get("GAME_BENCH_DIR", os.path.expanduser("~/Documents/poc/game-bench/runs"))
TIMEOUT_S = 480
COOLDOWN_S = 25


def game_pids():
    out = subprocess.run(["pgrep", "-f", "Cyberpunk2077.exe"], capture_output=True, text=True).stdout.split()
    return [int(p) for p in out if int(p) != os.getpid()]


# ---------- UserSettings.json (backup + restore sempre) ----------
def read_us():
    raw = open(USER_SETTINGS, "rb").read()
    return raw, raw.startswith(b"\xef\xbb\xbf"), raw.decode("utf-8-sig")


def set_user_setting(text, name, value):
    m = re.search(r'\{[^{}]*"name"\s*:\s*"' + re.escape(name) + r'"[^{}]*\}', text)
    if not m:
        raise SystemExit(f"UserSettings: opção {name!r} não existe")
    block = m.group(0)
    new_val = value if value in ("true", "false") or re.fullmatch(r"-?\d+(\.\d+)?", value) else f'"{value}"'
    new_block, n = re.subn(r'("value"\s*:\s*)("[^"]*"|[^,\s}]+)', lambda x: x.group(1) + new_val, block)
    if n != 1:
        raise SystemExit(f"UserSettings: não consegui trocar {name}")
    return text.replace(block, new_block, 1)


def apply_settings(pairs):
    raw, bom, text = read_us()
    for k, v in pairs.items():
        text = set_user_setting(text, k, v)
    open(USER_SETTINGS, "wb").write((b"\xef\xbb\xbf" if bom else b"") + text.encode())
    return raw


# ---------- métricas ----------
def load_frametimes(d):
    rows = list(csv.reader(open(os.path.join(d, "frames.csv"))))[1:]
    return [float(r[1]) for r in rows if len(r) > 1]


def metrics(ft):
    n = len(ft)
    total_s = sum(ft) / 1000
    worst = sorted(ft, reverse=True)

    def low(pct):  # média FPS dos piores pct% quadros (definição "1% low" usada por benchmarks)
        k = max(1, int(n * pct / 100))
        return 1000 / (sum(worst[:k]) / k)

    return {
        "frames": n, "duracao_s": round(total_s, 2),
        "fps_medio": round(n / total_s, 2),
        "frametime_mediano_ms": round(S.median(ft), 3),
        "fps_1pct_low": round(low(1), 2), "fps_0p1pct_low": round(low(0.1), 2),
        "p99_ms": round(worst[n // 100], 2), "p99_9_ms": round(worst[n // 1000], 2),
        "max_ms": round(worst[0], 1),
        "quadros_gt_20ms": sum(x > 20 for x in ft), "quadros_gt_33ms": sum(x > 33.4 for x in ft),
        "desvio_padrao_ms": round(S.pstdev(ft), 3),
    }


def resolve(name):
    return name if os.path.isdir(name) else os.path.join(RUNS, name)


def cmd_stats(name):
    d = resolve(name)
    m = metrics(load_frametimes(d))
    json.dump(m, open(os.path.join(d, "metrics.json"), "w"), indent=1)
    print(os.path.basename(d.rstrip("/")), json.dumps(m, ensure_ascii=False))
    return m


# ---------- run ----------
def cmd_run(name, cap, sets, kill):
    out = os.path.join(RUNS, name)
    if os.path.exists(out):
        raise SystemExit(f"{out} já existe: use outro NOME (nunca sobrescrever medição)")
    if game_pids():
        raise SystemExit("Cyberpunk já está rodando: feche antes (a medição seria inválida)")
    os.makedirs(out)
    pairs = dict(sets)
    if cap is not None:
        pairs["MaximumFPS_OnOff"] = "false" if cap == "off" else "true"
        if cap != "off":
            pairs["MaximumFPS_Value"] = cap
    original = apply_settings(pairs) if pairs else read_us()[0]
    before = set(os.listdir(BENCH_RESULTS)) if os.path.isdir(BENCH_RESULTS) else set()
    time.sleep(COOLDOWN_S)  # esfria a GPU entre corridas
    smi = subprocess.Popen(["nvidia-smi", "dmon", "-s", "pucm", "-d", "1"], stdout=open(out + "/gpu_dmon.txt", "w"),
                           stderr=subprocess.DEVNULL)
    subprocess.Popen(["steam", "-applaunch", APPID, "-benchmark"], stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    t0 = time.time(); done = None
    try:
        while time.time() - t0 < TIMEOUT_S:
            new = [x for x in set(os.listdir(BENCH_RESULTS)) - before
                   if os.path.exists(f"{BENCH_RESULTS}/{x}/summary.json")] if os.path.isdir(BENCH_RESULTS) else []
            if new:
                time.sleep(3)
                shutil.copytree(f"{BENCH_RESULTS}/{new[0]}", out, dirs_exist_ok=True)
                done = new[0]; break
            time.sleep(2)
    finally:
        smi.terminate()
        if pairs:  # restaura configurações do jogo
            raw, bom = original, original.startswith(b"\xef\xbb\xbf")
            open(USER_SETTINGS, "wb").write(raw)
        if kill:
            for pid in game_pids():
                try: os.kill(pid, 15)
                except ProcessLookupError: pass
    if not done:
        raise SystemExit("benchmark não terminou no tempo limite (veja o jogo e " + out + ")")
    json.dump({"cap": cap, "set": sets, "quando": time.strftime("%F %T")}, open(out + "/run.json", "w"))
    cmd_stats(out)


# ---------- compare ----------
def runs_with_prefix(prefix):
    ds = sorted(d for d in glob.glob(os.path.join(RUNS, prefix + "*")) if re.fullmatch(re.escape(prefix) + r"\d+", os.path.basename(d)))
    return [cmd_stats_quiet(d) for d in ds]


def cmd_stats_quiet(d):
    return metrics(load_frametimes(d))


def cmd_compare(pa, pb):
    A, B = runs_with_prefix(pa), runs_with_prefix(pb)
    if len(A) < 3 or len(B) < 3:
        print(f"AVISO: {len(A)} runs de {pa} e {len(B)} de {pb}. Menos de 3 por lado não separa efeito de ruído.")
    if not A or not B:
        raise SystemExit("sem runs")
    higher_better = {"fps_medio", "fps_1pct_low", "fps_0p1pct_low"}
    print(f"{'métrica':24}{pa:>14}{pb:>14}{'delta':>10}   veredito")
    for k in ["fps_medio", "fps_1pct_low", "fps_0p1pct_low", "p99_ms", "p99_9_ms", "max_ms", "quadros_gt_20ms", "quadros_gt_33ms", "desvio_padrao_ms"]:
        a, b = [x[k] for x in A], [x[k] for x in B]
        ma, mb = S.mean(a), S.mean(b)
        noise = max(S.pstdev(a) if len(a) > 1 else 0, S.pstdev(b) if len(b) > 1 else 0)
        d = mb - ma
        if abs(d) <= 2 * noise or noise == 0 and len(a) < 3:
            v = "dentro do ruído" if len(a) >= 3 and len(b) >= 3 else "inconclusivo"
        else:
            good = (d > 0) == (k in higher_better)
            v = "MELHOR" if good else "PIOR"
        print(f"{k:24}{ma:>14.2f}{mb:>14.2f}{d:>10.2f}   {v}  (±{noise:.2f})")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: raise SystemExit(__doc__)
    if a[0] == "run":
        cap = None; sets = {}; kill = True; i = 2
        while i < len(a):
            if a[i] == "--cap": cap = a[i + 1]; i += 2
            elif a[i] == "--set": k, v = a[i + 1].split("=", 1); sets[k] = v; i += 2
            elif a[i] == "--no-kill": kill = False; i += 1
            else: raise SystemExit("opção desconhecida " + a[i])
        cmd_run(a[1], cap, sets, kill)
    elif a[0] == "stats": cmd_stats(a[1])
    elif a[0] == "compare": cmd_compare(a[1], a[2])
    else: raise SystemExit(__doc__)
