# Perfil Adaptador: Módulos de Kernel, Daemons e Serviços de Sistema

Carregue este perfil quando o alvo for um módulo de kernel (`.ko`/DKMS), compositor gráfico, daemon ou serviço gerenciado por `systemd`.

---

## 1. Regras de Estabilidade e Troca A/B

1. **Limite de recargas**: em módulos de kernel ou compositores gráficos, faça no máximo **1 recarga por hipótese** (`module_reloads <= 1`, registrado com `bench_compare.py --module-reloads N`) para evitar instabilidade de sessão ou piscar de tela. Meça a referência do campeão uma vez por ciclo se a recarga for disruptiva, documentando o protocolo no `test_plan.md`.
2. **Proxies de medição**: quando o alvo não puder ser chamado diretamente como função, construa um proxy reproduzível (microbenchmark de `ioctl`, latência de frame/present, throughput de DMA/socket, contadores `perf stat`).
3. **Métricas de guarda obrigatórias**: além da latência mediana, monitore `p95`/`p99`, *frame drops*, consumo de CPU do daemon e memória residente (RSS).

---

## 2. Build & Flags

- **Módulos de kernel (kbuild/DKMS)**: nunca injete `-march=native`, `-ffast-math`, `-flto=thin` ou flags userspace diretamente sem verificar compatibilidade com o `Kbuild` e o compilador do kernel instalado (`/proc/version`). Registre adaptações em `phase2/adaptations.md`.
- **Daemons C/C++**: siga `profiles/c-cpp-native.md`, mantendo exceções/RTTI e hardening intactos por padrão.

---

## 3. Profiling

- **Kernel**: `perf record -g -a` ou `bpftrace` / `ftrace` focado nos símbolos do módulo (`[nome_modulo]`).
- **Daemon**: `perf record -g -p <PID>` durante a execução da carga do proxy.

---

## 4. Deploy & Rollback

- Backup obrigatório do módulo/binário original + registro de versão/hash (`modinfo` ou `sha256sum`) e unit file do `systemd`.
- Daemon: `deploy_rollback.sh --deploy <origem> <destino> --service <unit>` reinicia e exige o serviço ativo.
- Pós-deploy: verificar apenas **hash instalado + serviço/módulo ativo e saudável** (`systemctl is-active`, `lsmod`, `dmesg` sem oops/warnings) — nunca re-rodar benchmark após instalar.
