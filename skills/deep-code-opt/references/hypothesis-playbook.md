# Playbook de Formulação de Hipóteses Orientadas por Perfil

As hipóteses nunca são escolhidas por "chute" nem por lista fixa de microarquitetura. Elas nascem do **profiler real do campeão atual** e seguem a hierarquia de maior retorno sobre investimento (ROI).

---

## 1. Passo Zero: Profiling & Classificação do Gargalo

Antes da Rodada 1 (e novamente após cada rodada com ganhos relevantes), meça onde o tempo/recurso realmente vai usando o profiler do adaptador ativo:
- Salve o topo de hotspots (com % de tempo/amostras por função/linha) em `phase4/profile_top.txt`.
- Classifique o gargalo dominante:
  1. **Algorítmico / Complexidade**: loops quadráticos, buscas lineares repetidas, recomputação sem memoização/cache.
  2. **Dados / Memória / Alocações / GC**: alocações em hot path, cópias desnecessárias, cache misses (L1D/LLC), layout de dados (AoS vs SoA), pressão de GC.
  3. **Concorrência / I/O / Rede / Serialização**: lock contention, chamadas I/O ou queries N+1 sem batching, serialização/parsing redundante, bloqueio do event loop.
  4. **CPU Escalar / Vetorização / Microarquitetura**: chamadas indiretas/PLT, branches imprevisíveis, ausência de auto-vetorização SIMD, divisões/trigonometria repetidas.
- Se o uso de CPU não explicar a lentidão, descubra se o programa está trabalhando, esperando ou girando à toa antes de formular hipóteses.

---

## 2. Priorização Dinâmica das Rodadas (Macro → Micro)

Em vez de forçar temas fixos de x86, cada rodada ataca o gargalo #1 do perfil atual:
- **Prioridade 1 (Macro)**: complexidade algorítmica, eliminação de trabalho redundante, batching de I/O/queries.
- **Prioridade 2 (Memória & Alocação)**: reuso de buffers/pools, redução de cópias, localidade de cache, redução de alocações/GC.
- **Prioridade 3 (Paralelismo & Vetorização)**: redução de contenção de locks, paralelismo de dados, remoção de aliasing (`restrict`), simplificação de loops para SIMD.
- **Prioridade 4 (Microarquitetura & Código Quente)**: inlining cirúrgico, devirtualização, eliminação de divisões repetidas (`1/x`), previsibilidade de branches.
- **Rodada Final (Síntese & Re-profiling)**: re-perfilar o campeão após as mudanças aceitas, testar combinações sinérgicas e executar a **ablação final obrigatória**.

---

## 3. Experimentos Coesos (Refatoração Habilitadora em 2 Passos)

Algumas otimizações exigem uma mudança estrutural neutra (ex.: converter AoS → SoA, ou extrair estado para buffer contíguo) antes de destravar o ganho real (vetorização ou zero-copy).
- **Permitido**: agrupar a refatoração habilitadora + a otimização dependente dentro de **uma única hipótese atômica** quando separá-las destruiria o sinal.
- **Proibido**: misturar otimizações independentes na mesma hipótese (impede saber o que realmente funcionou).

---

## 4. Critério de Parada (Orçamento Máximo = 25 Hipóteses)

O teto padrão da campanha é de **25 hipóteses de código** (5 rodadas × 5).
- Se o usuário especificar uma quantidade `N` de hipóteses ou rodadas, **execute todas as `N`** (sem parada antecipada).
- Quando o usuário delegar a quantidade, você pode encerrar a Fase 4 antes do teto quando:
  1. O maior hotspot otimizável restante ocupar menos que `2 × MDE` no perfil (pela Lei de Amdahl, não há ganho mensurável restante); **ou**
  2. Duas rodadas consecutivas terminarem sem nenhuma hipótese aceita após re-profiling.

Documente a decisão de parada no ledger. **Nunca** crie hipóteses artificiais ("enchimento") apenas para atingir 25.

---

## 5. Registro (Ledger) e Preservação de Patches Rejeitados

Para cada hipótese `R<rodada>H<hipotese>`, registre via `skillgate.py hyp-add`:
- `id`: ex. `R1H1`
- `kind`: categoria de código (ex.: `algorithm`, `allocation`, `io_batching`, `cache_layout`, `simd`, `inlining`). **Proibido** usar flags de compilação como hipótese de código.
- `target`: `arquivo:linha` (função exata)
- `bottleneck`: gargalo medido
- `profile_share_pct`: fração (%) da função no perfil
- `evidence`: saída resumida do profiler
- `intervention`: descrição objetiva da alteração
- `bench_json`: JSON do `bench_compare` desta hipótese, relativo a `artifacts/` (ex.: `phase4/bench/R1H1.json`)
- `confirm_json`: (obrigatório se `ACEITO`) JSON da bateria de confirmação, também com `WIN`
- `delta_pct`: variação pareada medida (%)
- `decision`: `ACEITO` ou `REJEITADO`
- `reason`: mecanismo físico/técnico do resultado (sem prova, registre como hipótese, não como causa)

**Preservação exata do campeão (sem `git checkout`):** como commits são opt-in, a árvore de trabalho pode conter edições prévias do usuário e hipóteses já aceitas sem commit. Por isso, use sempre [`scripts/hyp_snapshot.sh`](../scripts/hyp_snapshot.sh):
1. **Antes de editar** para a hipótese `<ID>`: `bash scripts/hyp_snapshot.sh save <ID> <artifacts_dir> <arquivos_alvo> [arquivos_novos_ainda_inexistentes]` (grava revisão + SHA-256 + cópia exata do campeão imediatamente anterior).
2. **Se `REJEITADO`**: `bash scripts/hyp_snapshot.sh revert <ID> <artifacts_dir>` — gera `artifacts/phase4/patches/<ID>.patch` contendo **apenas** as mudanças desta hipótese (incluindo arquivos novos) e restaura os arquivos exatos do snapshot sem tocar em edições anteriores do usuário nem em ganhos já aceitos.
3. **Se `ACEITO`**: `bash scripts/hyp_snapshot.sh drop <ID> <artifacts_dir>` — salva `phase4/patches/<ID>.accepted.patch` e descarta o snapshot.

Em repositório git, `revert` e `drop` recusam (exit 3) quando a hipótese alterou ou criou arquivos fora da lista declarada no `save`; arquivos novos precisam ser declarados no `save` (caminho ainda inexistente).

Isso permite à rodada final revisitar uma ideia que perdeu isoladamente e testar sua combinação com outra hipótese com total segurança.
