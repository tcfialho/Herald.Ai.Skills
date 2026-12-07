# Perfil Adaptador: C/C++ Nativo (Linux ELF — `.so` e Executáveis)

Carregue este perfil apenas quando o alvo for código C/C++ nativo compilado em Linux.

---

## 1. Toolchain & Flags Base (SSOT)

Use [`templates/flags.env`](../templates/flags.env) como base limpa e verificável:
- **Compilador padrão**: Clang + `ld.lld` + ThinLTO (`-O3 -march=native -mtune=native -flto=thin -fuse-ld=lld`).
- **Shootout de compiladores (opcional/recomendado quando `icx`/`icpx` estiver instalado)**: compare Clang vs `icx`/`icpx` com `bench_compare.py` na Fase 2/3 e adote o vencedor medido; se `icx` não estiver disponível, registre via `skillgate.py request no-icx "icx indisponivel"` e siga com Clang.
- **Sem `--emit-relocs` no build padrão**: o build base não emite relocações extras para manter o binário enxuto e compatível com `strip`.

### Regras Explícitas de Segurança & Precisão (Sem Contradições)
1. **CDSort (`-Wl,--call-graph-profile-sort=cdsort`)**:
   - **Verdade técnica**: `ld.lld` só reordena funções por call graph quando existe a seção `.llvm.call-graph-profile` gerada por **PGO/AutoFDO**. Sem perfil, `cdsort` e `none` produzem binários byte-idênticos.
   - Portanto: **não** afirme ganho de CDSort sem perfil PGO/AutoFDO aplicado; só ative CDSort quando houver perfil real no build.
2. **`-ffast-math` vs Corretude**:
   - **Padrão seguro**: `-fno-math-errno -fno-trapping-math` (preserva bit-exact e não injeta `crtfastmath.o`/FTZ global em `.so`).
   - **Opt-in explícito**: só adicione `-ffast-math` se o critério de corretude da Fase 1 declarar tolerância numérica (não bit-exact) e se o alvo não for uma `.so` que contamine o processo host com `crtfastmath.o`.
3. **`-fno-exceptions -fno-rtti`**:
   - **Opt-in**: nunca force em projetos C++ que usam exceções ou RTTI (ex.: Boost, Qt, daemons C++ modernos). Ative apenas quando verificado compatível com o projeto.
4. **Hardening da distro e do projeto**:
   - **Herde e preserve** por padrão todas as proteções efetivas do projeto e da distribuição (`_FORTIFY_SOURCE`, `-fstack-clash-protection`, `-fcf-protection`, `-fstack-protector*`).
   - Um pedido genérico de *"otimização extrema"* **não autoriza** relaxar hardening. Qualquer redução de proteção exige opt-in explícito informando **qual flag muda, em qual alvo e qual ganho foi medido**.

---

## 2. Profiling & Verificação de Identidade

- **Profiler**: `perf record -g` (detecte automaticamente `cpu_core/cycles/u` em Intel híbrido ou `cycles:u` em CPUs homogêneas/AMD) + `perf report --no-children --stdio` + `perf annotate`.
- **Avisos do compilador**: `-Rpass-missed=loop-vectorize -Rpass-missed=inline` para identificar barreiras de aliasing/inlining.
- **Identidade de `.so`**: ao usar `LD_PRELOAD`, confirme que o caminho carregado em `/proc/<pid>/maps` aponta para o candidato testado (não `/usr/lib/`).

---

## 3. Fase 7 Opcional: LLVM BOLT Pós-Link

Executada **somente** se o usuário pedir explicitamente na Fase 6. Antes de rodar, leia:
- [`references/elf-abi-bolt-pitfalls.md`](../references/elf-abi-bolt-pitfalls.md)
- [`references/bolt-workout-audit.md`](../references/bolt-workout-audit.md)

Checklist obrigatório do BOLT:
1. Recompilar/re-linkar o Campeão com `-gline-tables-only -fdebug-info-for-profiling -Wl,--emit-relocs -Wl,-z,nopack-relative-relocs` (sem `strip` antes do BOLT).
2. Validar que `readelf -d <lib.so> | grep -i relr` retorna vazio (evita corrupção de `DT_RELR`).
3. Auditar o script de treino LBR com o juiz independente (`>= 50.000` amostras LBR recomendadas em `perf2bolt`, holdout separado para evitar overfit).
4. **Flag obrigatória para `.so` PIC**: usar sempre **`--jump-tables=none`** (nunca `-jump-tables=move` em shared libraries PIC).
5. Executar via [`scripts/bolt_pipeline.sh`](../scripts/bolt_pipeline.sh) e validar com confronto tripartite (*As-Is* × *Campeão pré-BOLT* × *Pós-BOLT*).

---

## 4. Deploy & Rollback

- Use [`scripts/deploy_rollback.sh`](../scripts/deploy_rollback.sh), que valida o binário **antes** de mover, resolve `readlink -f` para nunca sobrescrever symlinks de SONAME, preserva permissões e confere SHA-256 pós-instalação.
