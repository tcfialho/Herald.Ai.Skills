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
6. **Traces are tied to one exact binary.** A trace (`.perf.data`) and anything derived for BOLT (`.fdata`) are valid only with the ELF whose Build-ID appears in the trace. The AutoFDO `.profdata` is the input of the *next* build (Phase 3) and is discarded after it; any later step (BOLT) records a new trace on the new binary. Delete all of them at the end.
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

## Phase 4 (Optional): LLVM BOLT — after explicit user confirmation

1. Re-link the **current champion** with `-Wl,--emit-relocs -Wl,-z,nopack-relative-relocs`, unstripped (`OPTIONS=(!strip)` in makepkg). This is a new binary: measure it against the champion first if in doubt.
2. Audit the training workload (`bolt-workout-audit.md`).
3. `~/.agents/skills/deep-code-opt/scripts/bolt_pipeline.sh <relinked binary or .so> <training command...>` — records a **fresh** LBR profile on exactly this binary (checks Build-ID and ≥ 50 000 samples in the target), runs `perf2bolt` and `llvm-bolt` (`--jump-tables=none` for `.so`, `move` for executables), and checks the result loads.
4. Check `-dyno-stats` (taken branches should drop) and compare `<target>.bolt` with the champion (Rule 2) on a holdout workload, not only the training one.

---

## Phase 5: Report, Deploy & Cleanup

1. Report in chat: table Original × Flags × (icx) × AutoFDO × (BOLT) with median ± MAD, delta vs original, verdict and guards; flags actually used; skipped steps and why.
2. Deploy only after explicit approval (Rule 8). Post-deploy check: installed SHA-256 + loader/service health; do not re-benchmark the installed system.
3. App bundles with their own copy of the library (e.g. `~/.local/<app>/lib/`): back up the bundled copy before replacing it, same procedure.
4. Delete `*.perf.data`, `*.fdata`, `*.prof`, `*.profdata` from the work tree (Rule 6).
