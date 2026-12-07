# Armadilhas Técnicas de ELF, ABI, Toolchain e LLVM BOLT

Este documento consolida os pontos cegos de baixo nível mapeados durante otimizações de produção em Linux x86_64 moderno (Intel Raptor Lake / Clang 23 / LLVM BOLT).

---

## 1. O Bug do DT_RELR no LLVM BOLT para Bibliotecas Compartilhadas (`.so`)

### O Problema
No Arch Linux e distros recentes (GCC 13+ / LLVM 16+ / pacman 6.1+), o linker ativa por padrão `-Wl,-z,pack-relative-relocs` (compactação SHT_RELR / DT_RELR).
O `llvm-bolt` **não consegue reconstruir o bitmap de realocação relativa comprimida** em bibliotecas PIC (`.so`). Ao processar o arquivo, o BOLT sobrescreve a tabela dinâmica `.dynamic` com offsets corrompidos, resultando em:
```
error while loading shared libraries: : cannot open shared object file
```

### A Mitigação Obrigatória
Em qualquer compilação destinada ao BOLT, force a desativação da compactação de realocações adicionando ao LDFLAGS:
```bash
LDFLAGS="$LDFLAGS -Wl,-z,nopack-relative-relocs"
```
Validação imediata pós-link:
```bash
readelf -d <lib.so> | grep -i relr
# DEVE RETORNAR VAZIO. Se retornar DT_RELR, o binário corromperá sob o BOLT.
```

---

## 2. Tabelas de Salto PIC (`--jump-tables=none`)

### O Problema
Em bibliotecas compartilhadas com tabelas de salto baseadas em PIC (ex: analisadores sintáticos, switches de tipos OpenType/Cairo), o BOLT pode quebrar o deslocamento de tabela de salto relativa à base se tentar movê-las.

### A Regra Obrigatória
Para bibliotecas compartilhadas (`.so`), passe **sempre**:
```bash
llvm-bolt <lib.so> -o <lib.so.bolt> --data=<profile.fdata> --jump-tables=none ...
```
Isso instrui o BOLT a manter as tabelas de salto no lugar e reordenar apenas os blocos básicos e as funções (`-reorder-blocks=ext-tsp -reorder-functions=cdsort`).

---

## 3. Preservação de Realocações e Linhas DWARF

O LLVM BOLT precisa reconstruir o grafo de fluxo de controle (CFG) do binário montado:
1. **Realocações Textuais**: O linker DEVE receber `-Wl,--emit-relocs` (ou `-Wl,-q`). Sem isso, o BOLT opera em modo simplificado ou aborta.
2. **Debug Lines**: Use `-gline-tables-only` ou `-g1`. O binário NÃO PODE ser stripado antes do BOLT. O strip só pode ser feito (se desejado) no binário final pós-BOLT.
3. **Build-ID Idêntico**: O binário fornecido ao `perf2bolt` e ao `llvm-bolt` deve ter **exatamente o mesmo Build-ID** (`readelf -n <lib.so>`) daquele executado durante o `perf record`.

---

## 4. Carga de Exercício LBR: Benchmark vs Script Dedicado de Uso Real

O layout físico de instruções gerado pelo BOLT reflete estritamente o perfil de branches coletado durante o treino:
1. **Momento da Execução**: A coleta LBR e a execução do BOLT **SÓ OCORREM APÓS A AUTORIZAÇÃO EXPRESSA DO USUÁRIO** no Portão Pré-BOLT ("ok", "pode rodar").
2. **Definição da Carga de Exercício**:
   - **Opção A (O próprio Benchmark)**: Válido quando o benchmark da Fase 1 já cobre múltiplos cenários e simula fielmente as operações típicas do usuário na máquina.
   - **Opção B (Script Dedicado de Treino Real)**: Construído especificamente para esta fase, simulando a sessão real do usuário:
     * Cargas mistas, contínuas e diversificadas (ex: navegação web com renderização de páginas reais, renderização de textos em vários idiomas/fontes, desenho de janelas e sombras do compositor).
     * Evita criar atalhos artificiais que otimizem apenas laços fechados de micro-benchmarks.
3. **Densidade Amostral**: O script deve executar com iterações suficientes para gerar $\ge 50.000$ amostras LBR válidas no `perf2bolt` (mantendo a estabilidade térmica).

---

## 5. CPUs Híbridas (Intel Raptor Lake / Alder Lake) & LBR

1. **Assimetria de PMU**: Processadores híbridos possuem núcleos de Performance (P-cores, `cpu_core`) e Eficiência (E-cores, `cpu_atom`). **O hardware LBR (Last Branch Record) só existe nos P-cores**.
2. **Sintaxe do perf**:
   ```bash
   perf record -e cpu_core/cycles/u -j any,u -o profile.perf.data -- taskset -c <P-CORE> <comando>
   ```
   *Nota de versão*: Em versões modernas do `perf`, **não combine `-b` com `-j any,u`**, pois eles conflitam e causam `exit code 129`. Use apenas `-j any,u`.
3. **Acesso Não-Privilegiado**: Verifique `/proc/sys/kernel/perf_event_paranoid`. Se for `<= 1` (ou `-1`), amostragem de branches por usuário comum funciona sem necessidade de `sudo`.

---

## 6. Verificação de Carregamento em `/proc/<pid>/maps`

Ao benchmarkar bibliotecas com `LD_PRELOAD` ou `LD_LIBRARY_PATH`, certifique-se de que o executável não esteja carregando silenciosamente a versão padrão do sistema em `/usr/lib/`:
```bash
grep <nome_lib> /proc/<pid>/maps
```
O benchmark só é válido se a linha mapeada apontar para o caminho absoluto do candidato testado.

---

## 7. Deploy Atômico & Prevenção de `ETXTBSY`

Nunca use `cp <novo.so> /usr/lib/<lib.so>` diretamente sobre um arquivo em uso:
1. O kernel retornará `Text file busy` (`ETXTBSY`) se processos estiverem executando o inode.
2. Mesmo que não retorne erro, sobrescrever o inode em uso pode causar segfault nos processos ativos.

### Procedimento Correto:
Use [`scripts/deploy_rollback.sh`](../scripts/deploy_rollback.sh) `--deploy <novo> /usr/lib/<lib.so> [--service <unit>]`. Ele:
1. resolve `readlink -f` do destino, para substituir o **arquivo real** e não transformar o symlink de SONAME em arquivo comum;
2. copia para um temporário no mesmo diretório, preserva o modo original (`stat -c %a`) e faz `mv -f` atômico;
3. roda `ldconfig`, confere SHA-256 instalado e avisa se o arquivo pertence a um pacote (o próximo upgrade desfaz o deploy).

Processos já abertos continuam executando o inode antigo desvinculado de forma segura, enquanto novos processos abrem o novo inode.
