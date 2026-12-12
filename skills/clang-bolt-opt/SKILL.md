---
name: clang-bolt-opt
description: >-
  Toolchain-only performance pipeline for an existing native C/C++ binary or shared library on Linux x86_64:
  rebuild with Clang + ThinLTO + LLD (optional icx shootout), AutoFDO/SamplePGO from hardware LBR, optional LLVM BOLT,
  paired A/B validation, atomic deploy with rollback. No source-code changes.
  Use when the user asks to recompile/rebuild a C/C++ program or library with maximum/extreme compiler optimization,
  AutoFDO, SamplePGO, PGO, LBR profiling or BOLT. For campaigns that also change source code (hypothesis rounds),
  use deep-code-opt instead (its c-cpp-native profile covers this pipeline).
---

# Clang, AutoFDO & LLVM BOLT — Toolchain-Only Optimization

Rebuilds an existing native target with a better toolchain and profile-guided layout, **without editing its source**. Every step is measured against the pristine original and kept only if it wins.

Shared with `deep-code-opt` (single source of truth, do not duplicate):
- Statistics, thresholds, thermal limit, 60 s budget, harness format: [`stats-protocol.md`](../deep-code-opt/references/stats-protocol.md) (read before Phase 0)
- Paired comparator: `~/.agents/skills/deep-code-opt/scripts/bench_compare.py` (ABBA/BAAB, A/A noise, MDE, guards, verdicts)
- Flag base: `~/.agents/skills/deep-code-opt/templates/flags.env` (same flags as `scripts/clang-makepkg-template.conf`)
- ELF/BOLT pitfalls and LBR audit: `~/.agents/skills/deep-code-opt/references/elf-abi-bolt-pitfalls.md`, `~/.agents/skills/deep-code-opt/references/bolt-workout-audit.md`
- BOLT and deploy scripts: `~/.agents/skills/deep-code-opt/scripts/bolt_pipeline.sh`, `~/.agents/skills/deep-code-opt/scripts/deploy_rollback.sh`

---

## Rules

1. **Pristine backup first.** Before any build, copy the installed target (resolve symlinks with `readlink -f`) to `$HOME/build-optimizations/backup-<target>/` and record SHA-256 + size.
2. **Measure, never assume.** Each candidate (flags build, icx build, AutoFDO build, BOLT build) is compared with `bench_compare.py --aa-json aa.json` against the current champion. Keep it only on `WIN`; `TIE`/`REGRESSION`/`CORRECTNESS_FAIL`/`INVALID_MEASUREMENT`/`AMDAHL_SUSPECT` → discard.
3. **Sanity, not bit-exactness (user decision).** Small floating-point rounding differences are acceptable and expected in exchange for speed. `-ffast-math` is part of the default flags. What blocks a candidate: crash/segfault, unintended `NaN`/`Inf`, visibly broken output (blank, scrambled, corrupt buffers) or failing core tests. Only then rebuild with `-fno-math-errno -fno-trapping-math` instead of `-ffast-math`. Because outputs may differ by rounding, run `bench_compare.py` with `--skip-correctness` and check sanity separately (test suite / visual or semantic check of the output).
4. **Hardening is inherited.** Flags are appended to the distro/project `CFLAGS`/`CXXFLAGS`/`LDFLAGS` (`_FORTIFY_SOURCE`, `-fstack-clash-protection`, `-fcf-protection`, stack protector stay). Removing any protection needs explicit user opt-in naming the flag, the target and the measured gain.
5. **Toolchain.** Clang + LLD + ThinLTO is the default. Intel `icx`/`icpx` enters a shootout only when installed (`command -v icx` or `/opt/intel/oneapi/compiler/*/bin`). GCC only when the target does not build with Clang. Do not carry speedup numbers from one target to another.
6. **NEVER reuse profiles across binaries or builds; NEVER profile idle targets (HARD RULE).** Every trace (`.perf.data`), `.fdata`, `.prof`, `.profdata`, or `.gcda` is strictly tied to one exact binary (`SHA-256`, and `Build-ID` when present, must match). Never fall back to or reuse an older profile — fix the workload and re-capture. Profile **only** during active, representative work (`start target → connect/feed deterministic workload → warmup → record LBR during work → stop`). Before running BOLT, audit the profile:
   - Provable work counter from the measured target/workload correlated to the trace window (`> 0` ops/frames/requests/bytes); top hot symbols are real domain work (not `epoll_wait`/`poll`/`futex`/`nanosleep` `> 50%`).
   - `stale <= 5%` (target `0%`); report BOLT's `CFG discontinuity` diagnostic.
   - `Nx more samples` warning is an **audit trigger**, not a blind reject: check target DSO sample share (`perf report --sort dso` / `out of range traces`). If the workload was idle/weak → **FAIL** and re-capture. If active work is proven but target DSO share `< 10%` (hot path in external `.so`), record the **Amdahl ceiling** and recommend BOLT on the dominant `.so` instead.
   - Never declare a winner from static `-dyno-stats` alone — always validate in **real runtime ABBA/BAAB** against the non-BOLT champion. Delete all profile artifacts at the end.
7. **BOLT is optional and needs explicit user confirmation** ("pode rodar o bolt" / `APROVO_BOLT`), after showing the champion's numbers.
8. **Deploy is atomic and symlink-safe**, only after explicit approval: `deploy_rollback.sh --deploy <candidate> <installed_path> [--service <unit>]` (replaces the real file behind the SONAME symlink, preserves mode, verifies SHA-256, warns when a package owns the file). Rollback: `deploy_rollback.sh --rollback <installed_path> <backup_file> [--service <unit>]` (same `--service` as the deploy, so the daemon stops using the candidate), immediately, whenever the user asks ("voltar", "desfazer", "ficou mais lento").

---

## Phase 0: Backup, Harness & Baseline

1. Backup (Rule 1).
2. Harness: a command that exercises the target with real data and prints, on its last line, `{"metric": <value>, "sha256": "<hash of the functional output>", "guards": {...}}` (format in `stats-protocol.md` §2). Always pass `--json-output` so the comparator reads `metric`/`sha256` from that line. For a `.so`, candidates are swapped via `LD_PRELOAD` (`--candidate-a Name=/path/lib.so --candidate-b Name=/path/lib.so --cmd "<harness>"`); for an executable use `--cmd-a`/`--cmd-b`. Confirm in `/proc/<pid>/maps` that the candidate is the one mapped.
3. A/A calibration: `bench_compare.py --mode aa --json-output --candidate-a Orig=<backup .so> --cmd "<harness>" --out-json aa.json` (executable: `--mode aa --json-output --cmd-a "<harness using the backup binary>"`). If the MDE exceeds the gain you can plausibly expect from a rebuild, say the target cannot be measured with this harness and stop.

---

## Phase 1: Flags Build (Clang + ThinLTO + LLD)

- makepkg: `makepkg --config <skill_path>/scripts/clang-makepkg-template.conf -o` then build; other build systems: `source ~/.agents/skills/deep-code-opt/templates/flags.env` and pass `CC`/`CXX`/`CFLAGS`/`CXXFLAGS`/`LDFLAGS`:
  - CMake: `cmake -B build -G Ninja -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DCMAKE_C_FLAGS="$CFLAGS" -DCMAKE_CXX_FLAGS="$CXXFLAGS" -DCMAKE_EXE_LINKER_FLAGS="$LDFLAGS" -DCMAKE_SHARED_LINKER_FLAGS="$LDFLAGS"`
  - Meson: export the variables, then `meson setup build`.
  - Autotools: `./configure CC=clang CXX=clang++ CFLAGS="$CFLAGS" CXXFLAGS="$CXXFLAGS" LDFLAGS="$LDFLAGS"`
- **Use one flag source for every candidate** (both makepkg templates are identical; `flags.env` lacks `-mllvm -inline-threshold=1500` and `-fstrict-vtable-pointers`). Otherwise the shootout measures flags, not compilers.
- Record the flags actually used (from the build log / `compile_commands.json`), not the intended ones.
- Compare with the pristine original (Rule 2). The winner is the champion.

| Flag | Why |
| :--- | :--- |
| `-O3 -march=native -mtune=native` | Full optimization for this CPU (already enables AVX2/FMA where present). |
| `-flto=thin -fuse-ld=lld` | Cross-TU optimization with low memory cost. |
| `-mllvm -inline-threshold=1500` | Larger inlining budget; measure, it can bloat i-cache. |
| `-fno-plt` | Direct GOT calls instead of PLT stubs. |
| `-fno-semantic-interposition` | Lets the compiler inline/call exported functions of a `.so` directly. |
| `-falign-functions=32 -falign-loops=32` | Fetch/decode alignment for hot code. |
| `-ffast-math` | Reassociation, reciprocal math and vectorized math calls; small rounding differences accepted (Rule 3). |
| `-gline-tables-only -fdebug-info-for-profiling` | Line tables needed by AutoFDO and BOLT. |
| `-fvisibility-inlines-hidden -fstrict-vtable-pointers` (C++) | Smaller dynamic symbol table, better devirtualization. |

Default includes `-ffast-math` (Rule 3; fallback `-fno-math-errno -fno-trapping-math` on a breaking defect). Opt-in only, never by default: `-fno-exceptions -fno-rtti` (breaks most C++ that uses them), `-fno-stack-protector` and other hardening removals (Rule 4).

---

## Phase 1.5: Compiler Shootout (only if icx is installed)

Build the same source with `scripts/icpx-makepkg-template.conf` (or `CC=icx CXX=icpx` + exactly the flag source used for Clang) and compare against the Clang champion with `bench_compare.py`. The winner stays champion. If icx is absent, record "icx not installed" and continue with Clang.

---

## Phase 2: Hardware Profile of the Champion (LBR)

```bash
scripts/capture-lbr.sh champion.perf.data <workload command...>
```
- The workload must be representative (real inputs, mixed scenarios); see `bolt-workout-audit.md`.
- It must run **the champion**, not the installed copy: `LD_PRELOAD=<champion.so>` or the champion executable path. Then prove it: `perf buildid-list -i champion.perf.data | grep "$(readelf -n <champion> | awk '/Build ID/{print $3}')"` must match; otherwise the AutoFDO profile describes another binary.
- `capture-lbr.sh` picks the right event (`cpu_core/cycles/u` on Intel hybrid, `cycles:u` elsewhere) and uses `sudo` only if `perf_event_paranoid > 1`.
- No LBR: check with `preflight.py --profile c-cpp-native`; if it reports "INDISPONIVEL / REQUER PRIVILEGIOS" and `perf_event_paranoid > 1`, retry the capture with `sudo` (both `capture-lbr.sh` and `bolt_pipeline.sh` elevate automatically in that case). Only if the CPU really lacks LBR/BRS: skip Phases 2–4 and record why. Instrumented PGO (`-fprofile-generate`) is not used in this workflow.

---

## Phase 3: AutoFDO / SamplePGO Rebuild

```bash
create_llvm_prof --binary=<champion> --profile=champion.perf.data --out=champion.prof
llvm-profdata merge -sample -output=champion.profdata champion.prof
CFLAGS="$CFLAGS -fprofile-sample-use=$PWD/champion.profdata"
CXXFLAGS="$CXXFLAGS -fprofile-sample-use=$PWD/champion.profdata"
LDFLAGS="$LDFLAGS -Wl,--call-graph-profile-sort=cdsort"
```
- `cdsort` only reorders functions when a profile produced `.llvm.call-graph-profile`; without a profile it is a no-op (byte-identical output). Add it only here.
- Compare the AutoFDO build with the champion (Rule 2); it becomes champion only on `WIN`. Delete `champion.perf.data` afterwards: it belongs to the old binary.

---

## Phase 4 (Optional): LLVM BOLT — Multi-Variant Shootout (after explicit user confirmation)

1. Re-link the **current champion** with `-Wl,--emit-relocs -Wl,-z,nopack-relative-relocs`, unstripped (`OPTIONS=(!strip)` in makepkg). This is a new binary: measure it against the champion first if in doubt.
2. Audit and run an **active training workload** (`bolt-workout-audit.md`) using the exact lifecycle (`start → connect/feed load → warmup → record LBR → stop`). Run `~/.agents/skills/deep-code-opt/scripts/bolt_pipeline.sh` or `perf record` + `perf2bolt` on this exact binary and pass every Rule 6 audit gate (Build-ID/SHA-256, correlated work counter, non-idle top symbols, `stale <= 5%`, target DSO sample share).
3. Generate a **matrix of distinct BOLT variants** on the **same fresh `.fdata`** (verify flag support with `llvm-bolt --help`; follow `elf-abi-bolt-pitfalls.md` for jump-tables, default `--jump-tables=none` for `.so` and `move` for executables; never test identical aliases like `hfsort+` alongside `cdsort`; document any variant skipped as unsupported or inapplicable to `.so`):
   - **`BOLT-nosplit`:** `-reorder-blocks=ext-tsp -reorder-functions=cdsort` (layout only, no function splitting).
   - **`BOLT-cdsort`:** `BOLT-nosplit` + `-split-functions` (plus `-split-all-cold` when supported; default `-split-strategy`).
   - **`BOLT-align`:** `BOLT-cdsort` + `-align-blocks` (cache-line alignment of hot blocks).
   - *(Optional)* **`BOLT-aggr`:** `BOLT-align` + `-icf=1 -peepholes=all` (executables, or `.so` only with functional sanity check for function-pointer identity).
4. Benchmark **every generated variant** against the non-BOLT champion in **real runtime ABBA/BAAB** (`bench_compare.py --aa-json aa.json`) on a holdout or deterministic workload (pin to P-cores discovered via `lscpu -e` on Intel hybrid CPUs, or a single CCX/CCD on AMD). Use `-dyno-stats` only as diagnostic. Select the winner by primary metric (`WIN` exceeding noise/MAD) + consistency (`paired MAD`) + zero guard regressions.

---

## Phase 5: Report, Deploy & Cleanup

1. Report in chat a standardized comparison table covering Original / Baseline + every tested compiler and BOLT variant, plus flags actually used and skipped steps:
   - **Mandatory universal columns:** `Variant`, `Size` (binary size), `Primary Metric` (domain metric such as latency/throughput/`wall_ms` or `cycles/op`, declared before measuring with direction `lower`/`higher`), `Paired Delta % (± paired MAD %)` (`median((B_i - A_i) / |A_i| * 100%)` per `stats-protocol.md`), **Generic PMU** (`IPC` = `instructions/cycles`, `branch-misses` — on Intel hybrid use `cpu_core/.../u` on P-cores; write `n/a` if unsupported or `<not counted>`, never silently substitute), and `Verdict` (`WIN`/`TIE`/`REGRESSION` + Amdahl ceiling note when target DSO share `< 10%`).
   - **Recommended PMU when exposed by CPU** (record the exact microarchitecture event name without assuming cross-vendor equivalence, or `n/a`): `L1i miss` (e.g., `frontend_retired.l1i_miss` / `L1-icache-load-misses`), `icache stalls` (e.g., `icache_data.stalls` / AMD `ic_fetch_stall`).
   - **Extensible domain guards** chosen by the agent for the target software/goal (e.g., `p95`/`p99`, `fps`, `wall_ms`, `RSS`, `startup_ms`, `audio_underruns`, functional sanity).
2. Deploy only after explicit approval (Rule 8). Post-deploy check: installed SHA-256 + loader/service health; do not re-benchmark the installed system.
3. App bundles with their own copy of the library (e.g. `~/.local/<app>/lib/`): back up the bundled copy before replacing it, same procedure.
4. Delete `*.perf.data`, `*.fdata`, `*.prof`, `*.profdata` from the work tree (Rule 6).
