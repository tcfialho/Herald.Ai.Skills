---
name: deep-code-opt
description: >-
  Evidence-driven software performance optimization across any language or runtime (C/C++, Rust, Go, Python, JS/TS, JVM/Android, kernel modules, daemons, services).
  Enforces reproducible baselines, A/A noise calibration (MDE), paired ABBA/BAAB benchmarking, profiling-first hypothesis loops, ablation, independent review, and safe delivery with rollback.
  Use when the user explicitly asks for a measured, multi-hypothesis optimization campaign (baseline, A/B benchmarks, profiling-guided code rounds, review, optional install) of a program, library, module or service. Not for a one-off "make this function faster" edit, quick code review, or a single compiler-flag question.
---

# deep-code-opt: Engenharia de Performance Orientada por Evidência

Pipeline científico agnóstico de linguagem em **8 fases**, composto por um **núcleo universal** (este arquivo) e **adaptadores sob demanda** em `profiles/` carregados conforme o alvo.

**Fonte Única de Verdade (SSOT):** todos os parâmetros numéricos (orçamento de `<= 60 s` de medição, `n >= 4` pares `ABBA`/`BAAB`, limiar térmico `75 °C`, cálculo de MDE, critério de aceitação e ablação) vivem em [`references/stats-protocol.md`](references/stats-protocol.md).

---

## Invariantes do Contrato

1. **Medir antes de mudar**: nenhuma alteração de código ou otimização de flags ocorre antes de fechar a Fase 1 (backup com hash, harness `<= 60 s`, calibração A/A e baseline *As-Is*). Em checkouts limpos sem binário pré-instalado (C/C++, Rust, Go), compilar a **revisão original intacta** sem alterações é permitido na Fase 1 exclusivamente para gerar o baseline *As-Is*.
2. **Desvios transparentes**: se uma etapa for tecnicamente inaplicável ao alvo, registre via `skillgate.py request <id> "<motivo>"` (entra no relatório como auto-registrado) e siga. Nunca simule evidência.
3. **Honestidade estatística**: o comparador [`scripts/bench_compare.py`](scripts/bench_compare.py) é quem produz os JSONs e o veredito (`WIN`, `TIE`, `REGRESSION`, `CORRECTNESS_FAIL`, `INVALID_MEASUREMENT`, `AMDAHL_SUSPECT`). O gate só aceita hipótese cujo JSON de medição **e** de confirmação dizem `WIN`. Se o MDE do A/A for maior que o ganho plausível declarado em `phase1/experiment.json`, o gate não avança: declare impossibilidade de medição e pare.
4. **Governança desacoplada**:
   - **Otimização** (local): flui sem interrupções após o início da campanha; pode terminar com o patch vencedor, medições e relatório local.
   - **Commit, Deploy, BOLT e Push** são ações independentes, bloqueadas por comando até o usuário aprovar: `skillgate.py request <commit|publish|bolt|deploy> "<o quê>"` e pare. Se o pedido original já autorizou alguma delas, o usuário pode pré-aprovar no chat (`pré-aprovo: commit`).
   - **Push**: exige destino (remoto/repositório) e branch definidos explicitamente — nunca criar repositório público automaticamente.
5. **Comunicação objetiva**: ao fim de cada fase, reporte em 1–3 linhas o que foi feito (com número/evidência) e o próximo passo. Antes de cada bateria, informe em 1 linha quantos testes e segundos estimados.

---

## Seleção do Adaptador (Carregamento Progressivo)

Identifique o alvo na Fase 1 e leia **apenas** o perfil correspondente em `profiles/`:

| Perfil | Quando carregar |
| :--- | :--- |
| `profiles/c-cpp-native.md` | Bibliotecas `.so`, executáveis C/C++ nativos, Clang/LLD/ThinLTO/PGO/BOLT |
| `profiles/kernel-daemon.md` | Módulos de kernel (`.ko`/DKMS), daemons, compositores, serviços de sistema |
| `profiles/rust-go.md` | Projetos Rust (`cargo`, `criterion`) e Go (`pprof`, `benchstat`) |
| `profiles/python-js-jvm.md` | Python (`py-spy`/`scalene`), JS/TS/Browser (CDP/V8), JVM/Android (`simpleperf`/JFR) |

---

## Fluxo em 8 Fases

### Fase 1: Alvo, Harness, Calibração A/A e Baseline (*As-Is*)
1. **Especificar o experimento** em `phase1/experiment.json`: `{"profile": "<perfil>", "has_build_step": true|false, "primary_metric": "...", "direction": "lower|higher", "guards": {"p95_ms": "lower", "fps": "higher"}, "correctness": "sha256|tolerance:<v>", "expected_gain_pct": <ganho plausível em %>}`. O harness deve emitir na última linha um JSON com `metric`, `sha256` do **resultado** (não do stdout com tempos) e `guards` (veja [`references/stats-protocol.md`](references/stats-protocol.md)).
2. **Backup *pristine***: salvar cópia ou referência imutável do artefato original + SHA-256 em `phase1/backup_manifest.txt`.
3. **Preflight & Harness**: rodar `scripts/preflight.py --profile <perfil>` e construir o harness calibrado para `10–40 s` (limite rígido `<= 60 s` de medição, excluindo compilação/preparo). **Teste o teste primeiro**: antes de medir, confirme que o harness funciona e dá resultado coerente.
4. **Plano enxuto**: gerar `phase1/test_plan.md` (com `PLAN_SHA256`) e auditar excesso de testes (via modelo independente ou revisão estruturada) salvando `phase1/test_budget_audit.md` com o mesmo `PLAN_SHA256` e `VERDICT: LEAN`.
5. **Calibração A/A e *As-Is***: executar `bench_compare.py --mode aa` (`phase1/aa.json`) para medir ruído e MDE, e `--mode asis` (`phase1/asis.json`) para o marco zero.

### Fase 2: Build / Configuração Base do Adaptador
1. Aplicar a configuração base recomendada pelo perfil ativo (ex.: toolchain/flags em `profiles/c-cpp-native.md` ou release profile em Rust).
2. Registrar a configuração real lida do build em `phase2/build_flags.txt`. Em projetos nativos C/C++, validar com `skillgate.py check-flags`.
3. Para runtimes interpretados sem etapa de build (Python/JS puro), registrar `N/A` documentado em `phase2/build_flags.txt` e avançar.

### Fase 3: Confronto Inicial (*As-Is* vs *Base*)
1. Comparar *As-Is* × *Base* com `bench_compare.py --aa-json phase1/aa.json` salvando `phase3/base_vs_asis.json` e `phase3/base_vs_asis.md`.
2. **Adoção condicional**: adote a Base como ponto de partida da Fase 4 **apenas se ela vencer ou empatar sem regressão** (`WIN` ou `TIE` com guardas OK). Se a Base regredir, mantenha o *As-Is* como ponto de partida e investigue.

### Fase 4: Profiling & Ciclos de Código Orientados por Evidência
Consulte [`references/hypothesis-playbook.md`](references/hypothesis-playbook.md).
1. **Passo zero**: coletar perfil real do campeão atual (`phase4/profile_top.txt`) usando o profiler do adaptador.
2. **Hipóteses guiadas pelo gargalo medido**: priorize pelo ranking do perfil — **Macro/Algoritmo → Dados/Memória/Alocações → Concorrência/I/O/Vetorização → Microarquitetura**.
   - **Orçamento**: até **25 hipóteses de código** (5 rodadas × 5). Flags de compilador não contam como hipótese de código. Se o usuário pedir explicitamente um número `N` de hipóteses/rodadas, execute as `N`.
   - **Regra de parada por ROI (somente quando o usuário delegar a quantidade)**: pode encerrar a Fase 4 antes do teto se o maior hotspot otimizável restante ficar abaixo de `2 × MDE` ou após 2 rodadas consecutivas sem nenhuma hipótese aceita após re-profiling (registrando o motivo no ledger).
   - **Experimentos coesos**: uma hipótese pode agrupar uma refatoração habilitadora + a otimização dependente (2 passos) quando indivisíveis.
3. **Snapshot, teste, confirmação e preservação**:
   - **Antes de editar** para a hipótese `<ID>`, salve o snapshot exato do campeão atual via `scripts/hyp_snapshot.sh save <ID> <artifacts_dir> <arquivos_alvo> [arquivos_novos_ainda_inexistentes]` (nunca dependa de `git checkout`, pois commit é opt-in e pode haver edições prévias do usuário ou hipóteses aceitas sem commit).
   - Medir cada hipótese com `bench_compare.py --aa-json phase1/aa.json --profile-share-pct <pct> --out-json phase4/bench/<ID>.json`.
   - `WIN` → rodar a confirmação independente (nova bateria, `--out-json phase4/bench/<ID>.confirm.json`); se também `WIN`, promover a Campeão com `hyp_snapshot.sh drop <ID> <artifacts_dir>` (salva `phase4/patches/<ID>.accepted.patch`).
   - Qualquer outro veredito (`TIE`, `REGRESSION`, `CORRECTNESS_FAIL`, `INVALID_MEASUREMENT`, `AMDAHL_SUSPECT`) → `scripts/hyp_snapshot.sh revert <ID> <artifacts_dir>`, que salva o diff isolado em `phase4/patches/<ID>.patch` e restaura exatamente o campeão anterior. Em git, o script recusa (exit 3) se a hipótese mexeu em arquivo fora da lista declarada.
   - Registrar toda hipótese com `skillgate.py hyp-add '<json>'` incluindo `bench_json` (e `confirm_json` se aceita), caminhos relativos a `artifacts/`. O gate confere o veredito dentro desses arquivos.
4. **Ablação final obrigatória (quando `>= 2` hipóteses aceitas)**: validar o campeão consolidado contra a Base e verificar que as hipóteses combinadas mantêm o ganho (`phase4/ablation.md`). Com `< 2` aceitas, ablação não é exigida.

### Fase 5: Revisão Crítica Independente (Juiz)
- Submeter o diff consolidado + resumo da metodologia (+ `ablation.md` se aplicável) a um **modelo diferente do driver** (nunca autorrevisão).
- Salvar o parecer em `phase5/review.md`. O gate libera com `VERDICT: APPROVE` ou `VERDICT: APPROVE_WITH_NOTES` com `BLOCKERS: 0`. Se `FIX`, `BLOCK` ou `BLOCKERS > 0`, corrigir, re-medir e re-submeter.

### Fase 6: Relatório Consolidado no Chat & Decisão
Consulte [`references/report-template.md`](references/report-template.md).
1. Salvar `phase6/report.md` **e apresentar na mensagem do chat**:
   - **(a)** Tabela comparativa por etapa: *As-Is* × *Base* × *Campeão pré-Juiz* × *Campeão Final* (métrica primária + todas as métricas de guarda, no mesmo regime);
   - **(b)** Se houve mudança pós-Juiz, o diff resumido e o efeito medido;
   - **(c)** Tabela das hipóteses testadas por rodada (`Rodada 1..N`) com $\Delta\%$, guardas, decisão e motivo técnico;
   - **(d)** Ganho acumulado contra o original e resultado da ablação;
   - **(e)** Flags/configuração reais lidas do build + desvios registrados.
2. Perguntar ao usuário em uma única mensagem qual destino deseja: **instalar/deploy**, **entregar apenas patch/artefato local**, **executar otimização extrema opcional (Fase 7)** ou **encerrar**.

### Fase 7 *(Opcional)*: Otimização Extrema do Adaptador (ex.: LLVM BOLT)
- Executada **somente** se o usuário solicitar explicitamente na Fase 6.
- `llvm-bolt`, `perf2bolt` e `bolt_pipeline.sh` ficam bloqueados até a aprovação `bolt` do usuário.
- Segue o procedimento do perfil ativo (em `profiles/c-cpp-native.md`: re-link com `--emit-relocs -Wl,-z,nopack-relative-relocs`, coleta LBR auditada, `--jump-tables=none` para `.so`, confronto tripartite *As-Is* × *Campeão* × *Pós-BOLT*).

### Fase 8: Entrega Segura & Limpeza
A Fase 8 suporta **3 desfechos válidos de primeira classe**:
1. **Deploy no sistema** *(somente após aprovação explícita do usuário)*: executar deploy atômico com preservação de symlinks e rollback pronto (`scripts/deploy_rollback.sh --deploy <origem> <destino> [--service <unit>]` ou equivalente do adaptador). **Verificação pós-deploy = SHA-256 + integridade do serviço** (não re-rodar benchmark após instalar). Registrar em `phase8/deploy_log.md`, incluindo o aviso de pacote dono do arquivo (o próximo upgrade dele desfaz o deploy).
2. **Entrega local sem instalar**: consolidar patch/artefatos validados e registrar em `phase8/patch_delivered.md`.
3. **Encerramento sem ganho**: registrar em `phase8/no_change.md` mantendo o sistema intacto.

Em todos os casos: remover arquivos temporários de perfil (`*.perf.data`, `*.fdata`, `*.profdata`) para evitar reuso *stale*. Commit e `git push` só ocorrem se o usuário pedir explicitamente.
