---
name: game-bench
description: Mede desempenho de jogo (FPS médio, 1% low, 0,1% low, frametime p99, quadros lentos) com o benchmark automático do Cyberpunk 2077 e compara variantes com A/B repetido. Use antes e depois de qualquer otimização cujo objetivo seja FPS médio, frametime ou 1% low (driver, wlroots/river, Proton, flags, MangoHud, kernel), ou quando o usuário pedir para medir/comparar desempenho de jogo.
---

# game-bench

Régua única para otimizações de jogo nesta máquina (RTX 4050 renderiza, Intel compõe, Proton). O Cyberpunk tem benchmark interno: mesma cena, ~64 s, sem input humano. Isso dá repetibilidade.

## Antes de medir (obrigatório)

1. Cyberpunk fechado. O Steam pode estar aberto.
2. Escolha o **modo** conforme o objetivo:
   - **Throughput** (FPS médio, 1% low): `--cap off`. Sem limite, senão o médio fica travado em 60.
   - **Estabilidade/stream** (frametime, quadros lentos): `--cap 60`. O médio fica em 60; o que importa é p99, quadros >20 ms e desvio padrão.
3. MangoHud no Cyberpunk usa `~/.config/MangoHud/wine-Cyberpunk2077.conf` com `fps_limit=0`. **Não** ponha limite no MangoHud: briga com o Reflex e trava o ritmo em 37–100 ms. Limite só no jogo (`--cap`).
4. Uma variável por vez. Tudo o mais igual entre A e B (cap, HUD, resolução, Reflex, driver).

## Comandos

```
S=~/.agents/skills/game-bench/scripts/bench.py
python3 $S run A1 --cap off              # uma corrida (~3 min); salva em ~/Documents/poc/game-bench/runs/A1
python3 $S run B1 --cap off --set ReflexMode=Disabled   # --set muda opção do UserSettings só nesta corrida (restaura depois)
python3 $S stats A1                      # métricas de uma corrida
python3 $S compare A B                   # compara runs A1,A2,... contra B1,B2,...
```

Nunca reuse um NOME: o script recusa. Cada `run` espera 25 s antes (esfriar a GPU), grava `gpu_dmon.txt` (util, clocks, potência, memória) e fecha o jogo pelo PID.

## Protocolo A/B

1. Mínimo **3 corridas por lado**, **intercaladas**: A1 B1 B2 A2 A3 B3 (ABBA). Nunca todas de A e depois todas de B: o calor e o estado do sistema derivam.
2. Mudar o que é "B" (build de biblioteca, flag, conf) entre as corridas, sempre com o original salvo. Biblioteca nova: nome novo lado a lado, nunca sobrescrever build provada.
3. `compare A B` só chama de MELHOR/PIOR quando a diferença passa de 2× o desvio entre corridas; senão diz "dentro do ruído". **Dentro do ruído = sem ganho provado.** Não declare vitória.
4. Corrida com frames absurdos (jogo recém-aberto, shader compilando, outro app pesado) → descarte e repita; registre o motivo.

## Como ler as métricas

| Métrica | O que diz |
|---|---|
| `fps_medio` | Vazão. Só útil sem cap. |
| `fps_1pct_low` / `fps_0p1pct_low` | FPS médio dos piores 1% / 0,1% dos quadros: percepção de engasgo. |
| `p99_ms`, `p99_9_ms`, `max_ms` | Cauda do frametime. |
| `quadros_gt_20ms`, `quadros_gt_33ms` | Quantos quadros ficaram abaixo de 50 / 30 FPS. A 60 FPS o ideal é 0. |
| `desvio_padrao_ms` | Regularidade. A 60 FPS bom ≈ 0,2 ms. |

Referência de corrida sã a 60 FPS (stream): sd ≈ 0,2 ms, 0 quadros >20 ms, p99 ≈ 17,1 ms. A corrida defeituosa de antes tinha 476 quadros >20 ms e p99 de 72 ms.

## Telemetria que ajuda a explicar

`gpu_dmon.txt` (por segundo): se o FPS caiu e `sm` (uso) caiu junto, o gargalo é CPU/pacing, não GPU. Clock e potência mostram térmico/limite. Para atribuir causa, cruze com `journalctl`, `perf` ou `strace`; esta skill só mede.

## Limites (diga no relatório)

- Mede o que o jogo entrega. **Não mede o que chega na TV** (captura, codificação, rede, Fire TV).
- Uma só cena e um só jogo: ganho aqui não prova ganho em outro engine.
- Sem input-to-photon: não mede latência de entrada.

## Resultado

Reporte: modo (cap), nº de corridas por lado, tabela do `compare`, e a frase de veredito (MELHOR / PIOR / dentro do ruído).
