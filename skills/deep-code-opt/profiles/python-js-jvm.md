# Perfil Adaptador: Python, JavaScript/TypeScript (Node/Browser) e JVM/Android

Carregue este perfil quando o alvo rodar em runtime gerenciado, interpretado, JIT ou navegador.

---

## 1. Controle de Ruído, Warmup e Métricas

Runtimes com JIT e Garbage Collector (V8, HotSpot, ART, CPython) têm aquecimento significativo e maior variância natural:
- **Warmup obrigatório**: configure `--warmup >= 2` (ou warmup interno no harness) para estabilizar JIT/caches antes de coletar amostras.
- **Métricas de guarda obrigatórias**: além da mediana, registre **`p95`/`p99`**, **`frame_time_ms`** (em apps gráficos/WebGL/Three.js), **pausas de GC** e **memória/RSS**. Guardas em que maior é melhor (FPS, throughput) vão em `"guard_directions"` do JSON do harness ou `--guard-higher`.
- **Corretude**: o `sha256` do JSON do harness deve ser de um resultado determinístico (ex.: hash do estado final da simulação ou de um frame renderizado com seed fixa), nunca do stdout com tempos.
- **Piso de ruído realista**: meça o A/A (`bench_compare.py --mode aa`) e deixe o **MDE** definir automaticamente o limiar efetivo. Se o MDE exceder o ganho esperado, declare impossibilidade de medição em vez de aceitar ruído.

---

## 2. Fase 2: Configuração Base

- **Python / JS puro (sem etapa de build)**: registre `N/A (runtime interpretado)` em `phase2/build_flags.txt` e pule direto para a Fase 4 (ou avalie flags de runtime/bundler como Base na Fase 2/3, ex.: `NODE_ENV=production`, minificação/tree-shaking, `PYTHONOPTIMIZE`).
- **JVM / Android**: build `release` com R8/ProGuard ou flags de GC medidas na Base.

---

## 3. Profiling (Passo Zero da Fase 4)

- **Python**: `py-spy top/record`, `scalene` (CPU + memória + Python vs C), `cProfile`/`pstats`.
- **JS/TS (Node)**: `node --cpu-prof`, `--heap-prof`, `clinic.js` / `0x`.
- **JS/Browser (WebGL/Three.js/DOM)**: trace de performance via **CDP** (Chrome já aberto), medindo *scripting*, *rendering*, *GPU frame time* e *GC pauses*.
- **JVM / Android**: JFR (`jcmd JFR.start`), `async-profiler`, ou `simpleperf` (Android).

---

## 4. Categorias Prioritárias de Hipóteses

1. **Algoritmos, I/O e Queries**: eliminar N+1, batching, caching/memoização, evitar recomputação por frame.
2. **Alocações & Pressão de GC**: reuso de objetos/TypedArrays/buffers fora de loops quentes (`requestAnimationFrame`), evitar closures/arrays temporários em hot paths.
3. **Vetorização / Fronteira Nativa**: mover laços numéricos Python para NumPy/Polars/Cython/extensão Rust; em WebGL/Three.js, instancing, redução de draw calls, frustum culling, shaders.
4. **Event Loop & Serialização**: streaming/chunking, parsers rápidos, evitar bloqueio síncrono da thread principal.

---

## 5. Troca A/B e Entrega

- **Troca A/B**: use `bench_compare.py --cmd-a ... --cmd-b ... --json-output` (ou reload controlado via CDP no browser, garantindo estado inicial idêntico).
- **Entrega**: normalmente **patch/commit local** (`phase8/patch_delivered.md`) ou build de pacote/APK/deploy web somente sob aprovação explícita.
