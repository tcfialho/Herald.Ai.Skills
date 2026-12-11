# Diretriz de Dupla Verificação do Script de Treino para LLVM BOLT

A otimização pós-link com LLVM BOLT reorganiza funções e blocos básicos e particiona agressivamente o código entre seções quentes (`.text`) e frias (`.text.cold` via `-split-all-cold`). Qualquer caminho que não receba amostras de hardware LBR é relegado à seção fria, pagando penalidades de iTLB e page fault caso venha a ser executado posteriormente.

Para garantir que o perfil de treino seja **abrangente, representativo do uso real do ecossistema e livre de overfitting**, adota-se o protocolo obrigatório de **Dupla Verificação do Script de Treino por um Juiz Independente** (modelo diferente do driver).

---

## 🛡️ O Protocolo de Dupla Verificação em 2 Passadas

```mermaid
flowchart TD
    D["Driver"] -->|"Passo 1: Manifesto de Treino"| M["workout_manifest.md"]
    M -->|"Passo 2: Auditoria Adversarial"| J["Juiz Independente"]
    J -->|"Veredito"| V{"APROVADO?"}
    V -->|"Sim"| B["Execução perf record & BOLT"]
    V -->|"Não (Fix)"| R["Ajustar Cenários / Amostragem"]
    R --> D
```

### Passo 1: Manifesto de Treino (Elaborado pelo Driver)
Antes de acionar o `perf record`, o driver compila um documento `workout_manifest.md` detalhando:
1. **Consumidores do Mundo Real**: Quais softwares de desktop / produção chamam a biblioteca e quais caminhos utilizam (ex: navegadores Chromium/Firefox, Wayland compositors, toolkits GTK/Qt, suítes de imagem).
2. **Matriz Cenário $\to$ Símbolo / Caminho Quente**: Mapeamento de cada cenário de teste aos filtros, transformações e rotinas internas que devem ser exercitadas.
3. **Caminhos Deliberadamente Frios**: Lista explícita do que é intencionalmente mantido frio (ex: rotinas de compressão/escrita em codecs com foco de leitura, rotinas de erro catastrófico/aborto, opções obsoletas da API), com a respectiva justificativa técnica.
4. **Conjunto de Treino vs Conjunto Holdout (Validação Independente)**: Fontes de dados distintas para evitar overfitting.

---

### Passo 2: Auditoria Adversarial (Executada pelo Juiz Independente)
Um modelo independente do Driver analisa o manifesto e o script de carga sob as seguintes 7 checagens:

| # | Checagem de Auditoria | Critério de Aceitação |
| :--- | :--- | :--- |
| **1** | **Cobertura de APIs Reais** | As principais APIs públicas usadas pelos consumidores reais (identificadas via `nm -D` ou análise de fontes de GTK/Chromium) possuem cenário ativo ou justificativa de frieza documentada. |
| **2** | **Não-Trivialidade de Dados** | Nenhum cenário de treino utiliza dados triviais (ex: imagens de cor sólida ou vetores repetitivos de zeros) que provoquem ramos degenerados no branch predictor. |
| **3** | **Distribuição de Amostras** | Nenhum cenário concentra desproporcionalmente mais de 40% das amostras LBR do perfil sem justificativa de domínio. |
| **4** | **Densidade Estatística** | O perfil de treino atinge densidade suficiente para decisões robustas do ext-tsp (mínimo de $50.000$ amostras LBR, conferido pelo `bolt_pipeline.sh`; abaixo disso só com `BOLT_MIN_SAMPLES` justificado no `bolt_report.md`). |
| **5** | **Proibição de Reuso e de Perfil Ocioso (Anti-Idle)** | **NUNCA reaproveitar** `.fdata`, `.perf.data`, `.profdata` ou `.gcda` de outro binário/build (`SHA-256`, e `Build-ID` quando presente, idênticos) e **NUNCA perfilar processo parado**. Exigir ciclo ativo (`subir → conectar/alimentar carga → warmup → gravar LBR → encerrar`), contador de trabalho correlacionado à janela (`> 0`), top símbolos não dominados por espera (`epoll_wait`/`poll`/`futex`/`nanosleep` `<= 50%`) e `stale <= 5%`. O aviso `Nx more samples` dispara auditoria de fração no DSO alvo (`perf report --sort dso`): carga ociosa → **FAIL**; trabalho provado com share `< 10%` no alvo → registrar **teto de Amdahl** e recomendar BOLT na `.so` dominante. Nunca declarar ganho só por `-dyno-stats` — exigir runtime real ABBA/BAAB. |
| **6** | **Identificação de Pontos Cegos** | Identificação explícita de modos especiais ou caminhos raros mas relevantes do domínio (ex: streaming progressivo, formatos alternativos, fallbacks frequentes). |
| **7** | **Integridade de Baseline** | O comparativo pré/pós BOLT utiliza rigorosamente o binário com o mesmo compilador e flags (ThinLTO), sem contaminação externa. |

---

## 📋 Veredito do Judge & Desdobramentos

* **`APROVADO`**: O script está validado. O driver pode executar a Fase 7 (coleta LBR e execução do `llvm-bolt`).
* **`REPROVADO`**: O BOLT fica bloqueado. O driver deve incorporar os cenários ou ajustar o número de iterações/amostragem conforme apontado pelo auditor antes de reiniciar a coleta.
