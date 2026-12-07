# Protocolo Estatístico de Medição & Validação (Fonte Única de Verdade)

Este documento define **os únicos parâmetros oficiais** de medição, orçamento de tempo, ruído, aceitação e ablação da skill `deep-code-opt`.

---

## 1. Parâmetros Oficiais (SSOT)

| Parâmetro | Valor Oficial | Por quê |
| :--- | :--- | :--- |
| **Orçamento máximo de medição** | `<= 60 s` por bateria | Evita espera excessiva do usuário e acúmulo térmico durante a janela de medida. **Preparação/compilação não entram na conta**; se a medição ultrapassar 60 s, o comparador aborta com `INVALID_MEASUREMENT` (`exit 4`). |
| **Alvo de calibração** | `10–40 s` por bateria | Margem segura contra estouro de 60 s mantendo amostras suficientes. |
| **Amostragem mínima** | `>= 4 pares` (padrão: 4 ciclos `ABBA`/`BAAB` = 8 pares) | Elimina falsos positivos de `n=2` onde o MAD colapsa. |
| **Aquecimento (warmup)** | `>= 1` execução descartada por candidato | Evita contaminar a primeira amostra com cold cache / JIT / paginação. |
| **Limiar térmico** | `75 °C` (loop de pausa de 2 s, máx. 15 s) | Previne thermal throttling no meio da bateria sem travar indefinidamente. |
| **Piso de ruído A/A (alvo)** | `MAD < 0,2%` (ideal CPU-bound) | Se o alvo for inerentemente ruidoso (GPU, browser, rede, Android), o ruído medido **eleva automaticamente o limiar efetivo** (MDE) em vez de ser ignorado. |
| **Ganho mínimo base** | `>= 0,5%` | Evita complexidade de código por ganhos imperceptíveis. |
| **Multiplicador de ruído (`k`)** | `2,0 × max(ruído_AA, MAD_pareado)` | Garante que o efeito exceda o ruído real na **mesma unidade (%)**. |
| **Regressão máxima em guardas** | `max(0,5%, 2,0 × ruído pareado da guarda, 2,0 × ruído A/A da guarda)` | Impede mascarar piora em latência de cauda (`p95`/`p99`, `frame_time_ms`, RSS) sem transformar o ruído natural de uma guarda em falsa regressão. Cada guarda tem sentido próprio: menor é melhor por padrão; `--guard-higher fps,...` ou `"guard_directions"` no JSON do harness para maior é melhor. |
| **Ganho plausível** | `expected_gain_pct` em `phase1/experiment.json` | O gate exige `mde_pct <= expected_gain_pct`; se não couber, a campanha não consegue medir o que procura. |

---

## 2. Formato do Harness e Corretude

O harness deve imprimir, na **última linha** do stdout, um JSON e ser chamado com `--json-output`:
```json
{"metric": 12.34, "sha256": "<hash do resultado funcional>", "guards": {"p95_ms": 20.1, "fps": 59.8}, "guard_directions": {"fps": "higher"}}
```
O `sha256` deve ser do **resultado** (arquivo gerado, buffer, resposta), nunca do stdout inteiro com tempos. Sem `--json-output` o comparador usa o hash do stdout: se ele variar entre execuções do **mesmo** candidato, o veredito é `INVALID_MEASUREMENT` (erro do harness), não `CORRECTNESS_FAIL`. O A/A já avisa isso (`output_deterministic: false` em `aa.json`).

---

## 3. Calibração A/A e Mínimo Efeito Detectável (MDE)

Antes de testar qualquer otimização, execute o comparador em modo `aa`:

```bash
# Modo genérico (qualquer linguagem/binário)
python3 scripts/bench_compare.py --mode aa --cmd-a "<comando_harness>" --rounds 4 --out-json phase1/aa.json

# Modo biblioteca compartilhada (.so)
python3 scripts/bench_compare.py --mode aa --candidate-a Stock=/caminho/lib.so --cmd "<comando_harness>" --rounds 4 --out-json phase1/aa.json
```

O `aa.json` registra `mad_pct_max` e calcula o **MDE** (`mde_pct = max(0.5%, 2.0 * mad_pct_max)`):
- Se `mad_pct_max < 0.2%`: ambiente de alta precisão; limiar efetivo = `0.5%`.
- Se `mad_pct_max >= 0.2%`: tente reduzir o ruído (mais iterações dentro de 60 s, isolamento de processo/core). Se permanecer acima de `0.2%`, **não finja que o limiar é `0.5%`**: passe `--aa-json phase1/aa.json` em todas as comparações para elevar o limiar efetivo ao MDE.
- **Regra de honestidade**: se o `mde_pct` for maior que os ganhos plausíveis para o alvo, **declare formalmente a impossibilidade de medição** e pare a campanha.

---

## 4. Desenho Pareado Intercalado (`ABBA` / `BAAB`)

Para cancelar deriva térmica e variações de clock/carga de fundo, o comparador alterna os blocos:
- Ciclos pares: `A → B → B → A`
- Ciclos ímpares: `B → A → A → B`

O ganho é calculado sobre os **deltas relativos pareados** `((B_i - A_i) / |A_i|) * 100%` (sempre na mesma unidade `%`).

---

## 5. Critérios Estritos de Aceitação de Hipótese

Uma hipótese só é **ACEITA** se passar em **todos** os critérios:
1. **Veredito `WIN` (`exit 0`)**: melhoria pareada `>= max(0.5%, 2.0 * ruído_efetivo)` usando `--aa-json`.
2. **Corretude intacta**: `correctness_ok == true` (SHA-256 bit-exact ou tolerância numérica explícita declarada no perfil).
3. **Sem regressão em guardas**: nenhuma métrica de guarda (`frame_time_ms`, `p95`, `p99`, `rss`, outros workloads) regrediu `> 0.5%`.
4. **Sanidade física (Lei de Amdahl)**: com `--profile-share-pct`, um ganho acima de `1,5 × fração + 1%` vira veredito `AMDAHL_SUSPECT` (`exit 5`), não `WIN`. Ganhos "impossíveis" costumam indicar erro de medição, cache/alinhamento acidental ou otimização de código morto: investigar, corrigir harness/perfil e medir de novo.
5. **Confirmação independente**: toda candidata `WIN` passa por uma segunda bateria (`phase4/bench/<ID>.confirm.json`) que também precisa dar `WIN`. O gate confere os dois arquivos.

Qualquer outro estado (`TIE`, `REGRESSION`, `CORRECTNESS_FAIL`, `INVALID_MEASUREMENT`) resulta em **reversão imediata**, salvando o `diff -u` da tentativa para histórico/síntese.

---

## 6. Ablação Final Obrigatória

Antes de enviar o diff ao juiz independente (Fase 5):
- Se houver `>= 2` hipóteses aceitas, execute uma **validação de ablação**: confirme o Campeão Final consolidado contra a Base **e** verifique se cada hipótese (ou grupo lógico) ainda contribui de forma real quando combinada.
- Hipóteses cujo ganho desaparecer na ablação (interferência ou ruído acumulado) devem ser removidas antes da revisão final.
