#!/usr/bin/env python3
"""
preflight.py - Diagnostico de ambiente por perfil para deep-code-opt.
Nao exige ferramentas de BOLT/GitHub quando o perfil nao precisa delas.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile


PROFILE_TOOLS = {
    "generic": {"required": ["git", "python3"], "optional": []},
    "c-cpp-native": {
        "required": ["git", "python3", "clang", "ld.lld", "perf"],
        "optional": ["icx", "icpx", "llvm-bolt", "perf2bolt", "ninja", "cmake", "gh"],
    },
    "kernel-daemon": {
        "required": ["git", "python3", "perf"],
        "optional": ["bpftrace", "dkms", "systemctl"],
    },
    "rust-go": {
        "required": ["git", "python3"],
        "optional": ["cargo", "rustc", "go", "perf", "samply"],
    },
    "python-js-jvm": {
        "required": ["git", "python3"],
        "optional": ["py-spy", "scalene", "node", "npm", "java", "adb"],
    },
}


def parse_cpu_list(spec):
    out = []
    for part in spec.strip().split(","):
        if not part:
            continue
        if "-" in part:
            a, b = map(int, part.split("-", 1))
            out.extend(range(a, b + 1))
        else:
            out.append(int(part))
    return out


def detect_p_core():
    """Seleciona um P-core evitando CPU 0 e sua irma de hyperthreading."""
    siblings0 = {0}
    sib_path = "/sys/devices/system/cpu/cpu0/topology/thread_siblings_list"
    if os.path.exists(sib_path):
        try:
            siblings0 = set(parse_cpu_list(open(sib_path).read()))
        except Exception:
            pass

    for path in ("/sys/devices/cpu_core/cpus", "/sys/devices/system/cpu/online"):
        if os.path.exists(path):
            try:
                cpus = parse_cpu_list(open(path).read())
                good = [c for c in cpus if c not in siblings0]
                if good:
                    return good[0]
                if cpus:
                    return cpus[0]
            except Exception:
                pass
    return 2


def check_lbr_support(p_core):
    if not shutil.which("perf"):
        return False, "perf ausente"
    event = "cpu_core/cycles/u" if os.path.isdir("/sys/devices/cpu_core") else "cycles:u"
    try:
        with tempfile.TemporaryDirectory(prefix="preflight_lbr_") as tmpdir:
            tmp = os.path.join(tmpdir, "lbr.perf.data")
            cmd = ["perf", "record", "-e", event, "-j", "any,u", "-o", tmp, "--", "taskset", "-c", str(p_core), "true"]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
        return res.returncode == 0, event
    except Exception as e:
        return False, str(e)


def get_perf_paranoid():
    try:
        with open("/proc/sys/kernel/perf_event_paranoid", "r") as f:
            return int(f.read().strip())
    except Exception:
        return None


def main():
    parser = argparse.ArgumentParser(description="Preflight por perfil para deep-code-opt")
    parser.add_argument("--profile", choices=sorted(PROFILE_TOOLS.keys()), default="generic",
                        help="Perfil do alvo (padrao: generic)")
    parser.add_argument("--bolt", action="store_true", help="Exigir ferramentas de LLVM BOLT")
    args = parser.parse_args()

    spec = PROFILE_TOOLS[args.profile]
    required = list(spec["required"])
    optional = list(spec["optional"])
    if args.bolt:
        for t in ("llvm-bolt", "perf2bolt"):
            if t not in required:
                required.append(t)
            if t in optional:
                optional.remove(t)

    print(f"=== [PREFLIGHT] deep-code-opt (perfil: {args.profile}) ===")
    missing_req = []
    for tool in required:
        ok = shutil.which(tool) is not None
        if not ok:
            missing_req.append(tool)
        print(f"  - [REQ] {tool:<12}: {'OK' if ok else 'FALTANDO'}")
    for tool in optional:
        ok = shutil.which(tool) is not None
        print(f"  - [OPT] {tool:<12}: {'OK' if ok else 'ausente'}")

    p_core = detect_p_core()
    print(f"  - Core isolado sugerido : CPU {p_core}")

    if args.profile in ("c-cpp-native", "kernel-daemon") or args.bolt:
        paranoid = get_perf_paranoid()
        print(f"  - perf_event_paranoid   : {paranoid}")
        lbr_ok, info = check_lbr_support(p_core)
        print(f"  - LBR ({info}) : {'SUPORTADO' if lbr_ok else 'INDISPONIVEL / REQUER PRIVILEGIOS'}")

    if missing_req:
        print(f"\n[ERRO] Ferramentas obrigatorias ausentes para o perfil '{args.profile}': {', '.join(missing_req)}")
        sys.exit(1)

    print(f"\n[SUCESSO] Ambiente pronto para o perfil '{args.profile}'!")
    sys.exit(0)


if __name__ == "__main__":
    main()
