# Modelo de Relatório Consolidado (Fase 6 — Portão de Decisão)

Este relatório deve ser salvo em `phase6/report.md` **e apresentado diretamente no chat** ao encerrar a Fase 6.

---

## 1. Resumo Comparativo por Etapa (Mesmo Regime de Medição)

| Etapa | Métrica Primária (Mediana ± MAD) | Δ vs As-Is | Guardas (`p95`/`frame_time`/RSS) | Integridade |
| :--- | :--- | :--- | :--- | :--- |
| **As-Is (Original)** | `X.XX` ± `0.XX` | `0.00%` | `...` | Referência |
| **Base (Build/Config)** | `X.XX` ± `0.XX` | `-X.XX%` | `...` | OK |
| **Campeão Pré-Juiz** | `X.XX` ± `0.XX` | `-X.XX%` | `...` | OK |
| **Campeão Final (Pós-Juiz)** | `X.XX` ± `0.XX` | **`-X.XX%`** | `...` | OK |

- **Piso de ruído A/A**: `MAD = X.XX%` | **MDE efetivo**: `X.XX%` | **Ganho acumulado total**: **`-X.XX%`**
- **Mudança pós-Juiz**: Sim/Não. *(Se sim: diff resumido + efeito medido.)*
- **Ablação final**: resultado consolidado confirmando que as hipóteses aceitas mantêm ganho quando combinadas.

---

## 2. Hipóteses Testadas por Rodada

### Rodada X (Foco medido no perfil: `<gargalo dominante>`)

| ID | Alvo & Modificação | Perfil (%) | Δ Primária & Guardas | Decisão | Motivo Técnico |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **RXH1** | `arquivo:linha`: Descrição cirúrgica. | `XX%` | `-X.XX%` (guardas OK, confirmação OK) | **ACEITO** | Mecanismo físico/algorítmico do ganho. |
| **RXH2** | `arquivo:linha`: Descrição cirúrgica. | `XX%` | `+0.40%` (empate/regressão) | **REJEITADO** (`patch salvo`) | Motivo da falha/reversão. |

*(Repetir para todas as rodadas executadas: `Rodada 1` até a rodada final ou parada por ROI.)*

---

## 3. Parecer do Juiz Independente

- **Modelo do Juiz**: `<modelo diferente do driver>`
- **Veredito**: `VERDICT: APPROVE | BLOCKERS: 0`
- **Resumo dos apontamentos e ações tomadas**: ...

---

## 4. Configuração Real do Build / Runtime & Desvios

- **Perfil ativo**: `<perfil>`
- **Flags / configuração lidas do build real**: `...`
- **Desvios registrados (`skillgate.py request`)**: lista de todos os desvios e justificativas (ou "nenhum").

---

## 5. Próximo Passo (Decisão do Usuário)

Escolha uma opção:
1. **Instalar/Deploy** no sistema (requer confirmação explícita `APROVO_DEPLOY`);
2. **Entregar apenas patch/artefato local** (sem alterar o sistema);
3. **Executar Fase 7 opcional** (ex.: LLVM BOLT pós-link, apenas no perfil nativo);
4. **Encerrar** sem alterações.
