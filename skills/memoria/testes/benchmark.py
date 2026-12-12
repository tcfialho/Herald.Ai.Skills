"""Compara duas CLIs em HOME de teste isolado, sem imprimir o histórico.

python3 -B benchmark.py ORIGINAL.py CANDIDATO.py --amostra HOME_TEMP \
  --projeto CAMINHO_ORIGINAL --ref codex:SESSAO:LINHA
A amostra deve conter as fontes nos caminhos relativos usados pelo leitor.
Sem wait4, mede-se apenas tempo de parede. O primeiro caso mede desempenho. Os demais exigem equivalência byte a byte.
"""
import argparse
import hashlib
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter


def manifesto(raiz):
    return {p.relative_to(raiz): (p.stat().st_ino, p.stat().st_size, p.stat().st_mtime_ns)
            for p in raiz.rglob('*') if p.is_file()}


def executar(script, caso, args):
    env = dict(os.environ, HOME=str(args.amostra), USERPROFILE=str(args.amostra), MEMORIA_LOG='',
               MEMORIA_EXCLUIR='', MEMORIA_PROJETO='')
    comando = [sys.executable, '-B', script, '--projeto', args.projeto, *caso]
    with tempfile.TemporaryFile() as saida, tempfile.TemporaryFile() as erros:
        inicio = perf_counter()
        with subprocess.Popen(comando, env=env, stdout=saida, stderr=erros) as proc:
            if hasattr(os, 'wait4'):
                _, status, uso = os.wait4(proc.pid, 0)
                proc.returncode = os.waitstatus_to_exitcode(status)
                recursos = ((uso.ru_utime + uso.ru_stime) * 1000, uso.ru_maxrss)
            else:
                proc.wait()
                recursos = ()
        tempo = perf_counter() - inicio
        saida.seek(0)
        erros.seek(0)
        resposta = (proc.returncode, saida.read(), erros.read())
    if proc.returncode or not resposta[1] or b'sessoes=0 ' in resposta[1]:
        raise SystemExit('FAIL: execução inválida ou projeto sem sessões')
    if caso[0] == 'abrir' and b' bytes=' not in resposta[1].splitlines()[0]:
        raise SystemExit('FAIL: referência indisponível')
    return resposta, (tempo * 1000, *recursos)


def comparar(args):
    casos = [
        ['buscar', 'AGENTS.override.md', 'CLAUDE.md'],
        ['buscar', '--papel', 'usuario', 'AGENTS.override', 'symlink', 'direto'],
        ['buscar', 'AGENTS.md', 'AGENTS.override', 'claude', 'link'],
        ['buscar', 'decisão', 'revisa\u0303o', 'ação'],
        ['buscar', 'inexistente_bf64a1ee359a'],
        ['buscar', '--papel', 'comando', 'git'],
        ['buscar', '--papel', 'resultado', 'status'],
        ['buscar', '--papel', 'agente', 'symlink'],
        ['restricoes'], ['recentes'], ['abrir', args.ref],
    ]
    fontes = manifesto(args.amostra)
    if not fontes:
        raise SystemExit('Amostra vazia')
    for nome, script in [('A', args.original), ('B', args.candidato)]:
        print(nome, hashlib.sha256(script.read_bytes()).hexdigest())
    for indice, caso in enumerate(casos):
        referencia, _ = executar(args.original, caso, args)
        if executar(args.candidato, caso, args)[0] != referencia:
            raise SystemExit(f'FAIL: divergência no caso {indice + 1}')
        if indice == 0:
            esperado = referencia
    print(f'PASS: {len(casos)} casos idênticos, incluindo avisos, stderr e código de saída')
    medidas = [[], []]
    for par in range(args.pares):
        for i in ((0, 1) if par % 2 == 0 else (1, 0)):
            saida, metricas = executar((args.original, args.candidato)[i], casos[0], args)
            if saida != esperado:
                raise SystemExit('FAIL: saída instável')
            medidas[i].append(metricas)
    if manifesto(args.amostra) != fontes:
        raise SystemExit('REVIEW_REQUIRED: amostra alterada durante a comparação')
    print(f'{args.pares} pares AB/BA após aquecimento, sem limpar cache')
    nomes = ('tempo_ms', 'cpu_ms', 'rss_KiB') if hasattr(os, 'wait4') else ('tempo_ms',)
    for j, nome in enumerate(nomes):
        a, b = ([m[j] for m in grupo] for grupo in medidas)
        delta = [x-y for x, y in zip(a, b)]
        ganho = median(delta)
        mad = median(abs(v-ganho) for v in delta)
        print(f'{nome} A={median(a):.2f} B={median(b):.2f} '
              f'ganho_pareado={ganho:.2f} MAD={mad:.2f} '
              f'pares_favoraveis={sum(v > 0 for v in delta)}/{args.pares}')
        if j < 2 and (min(delta) <= 0 or ganho <= 2 * mad):
            print('REVIEW_REQUIRED: ganho inconsistente em', nome)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('original', type=Path)
    cli.add_argument('candidato', type=Path)
    cli.add_argument('--amostra', required=True, type=Path)
    cli.add_argument('--projeto', required=True, type=Path)
    cli.add_argument('--ref', required=True)
    cli.add_argument('--pares', type=int, default=6)
    args = cli.parse_args()
    args.amostra = args.amostra.resolve()
    if args.amostra in (Path.home().resolve(), Path('/')) or not args.amostra.is_dir():
        cli.error('Use um HOME de teste isolado.')
    if args.pares < 6 or args.pares % 2:
        cli.error('Use um número par de pares, no mínimo seis.')
    comparar(args)


if __name__ == '__main__':
    main()
