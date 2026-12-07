# Perfil Adaptador: Rust e Go

Carregue este perfil quando o alvo for um projeto em Rust ou Go.

---

## 1. Fase 2: Configuração Base (Build)

### Rust (`Cargo.toml`)
- Verifique perfil `release`: `opt-level = 3`, `lto = "thin"` (ou `"fat"`), `codegen-units = 1`, `panic = "abort"` (se compatível).
- CPU alvo local: `RUSTFLAGS="-C target-cpu=native"` (somente para binários locais; não usar em artefatos distribuíveis).
- PGO do `rustc` (opcional): apenas se o profiler mostrar gargalo de layout/branch em código quente.

### Go
- Garanta build limpo sem `-race` e com versão atual do toolchain (`go version`).
- Avalie flags de GC (`GOGC`, `GOMEMLIMIT`) apenas como configuração medida separadamente das hipóteses de código.

---

## 2. Profiling (Passo Zero da Fase 4)

- **Rust**: `cargo flamegraph` / `perf record --call-graph dwarf` / `samply`; microbenchmarks com `criterion` (ou harness JSON para `bench_compare.py`).
- **Go**: `go test -cpuprofile=cpu.prof -memprofile=mem.prof -benchmem` + `go tool pprof -top`; análise de escape (`go build -gcflags="-m"`) para eliminar alocações no heap; comparação auxiliar com `benchstat`.

---

## 3. Categorias Prioritárias de Hipóteses

1. **Algoritmos & estruturas de dados** (`HashMap` hasher `FxHash`/`ahash`, pré-alocação com `with_capacity`/`make(..., 0, n)`).
2. **Eliminação de alocações / cópias** (`clone()`, `String`/`Vec` em loops, escape para o heap em Go, `sync.Pool`, slicing zero-copy).
3. **Contenção de concorrência** (sharding de mutexes, `RWMutex`/atomics, redução de contenção em channels).
4. **Bounds checks, inlining e SIMD** (iteradores em vez de indexação repetida em Rust, `#[inline]`, `std::simd`/auto-vetorização).

---

## 4. Troca A/B e Entrega

- **Troca A/B**: use `bench_compare.py --cmd-a "./target/baseline/app ..." --cmd-b "./target/candidate/app ..." --json-output`.
- **Entrega**: patch/branch local ou instalação atômica do binário (se aprovada).
