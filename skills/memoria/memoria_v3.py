import argparse
import json
import os
import sys
import time

from memoria_busca import PESOS, buscar
from memoria_consulta import abrir, contexto, projetos, recentes
from memoria_registros import LEITORES
from memoria_texto import AVISOS, tam


def positivo(valor):
    numero = int(valor)
    if numero < 1:
        raise argparse.ArgumentTypeError('valor mínimo: 1')
    return numero


def projeto(valor):
    if not valor.strip():
        raise argparse.ArgumentTypeError('projeto vazio')
    if valor.startswith('cursor@'):
        return valor
    return os.path.abspath(os.path.expanduser(valor))


def adicionar_busca(comandos):
    pesquisa = comandos.add_parser('buscar', help='termos inteiros; use aspas para frases')
    pesquisa.set_defaults(executar=buscar)
    pesquisa.add_argument('--papel', choices=PESOS)
    pesquisa.add_argument('--sessao', help='agente:sessao, mostra cada ocorrência')
    pesquisa.add_argument('--pagina', type=positivo, default=1)
    pesquisa.add_argument('--exato', action='store_true', help='diferenciar caixa e acentos')
    pesquisa.add_argument('--parcial', action='store_true', help='aceitar parte de palavra')
    modo = pesquisa.add_mutually_exclusive_group()
    modo.add_argument('--qualquer', action='store_true', help='aceitar qualquer termo')
    modo.add_argument('--na-sessao', action='store_true', help='todos os termos na mesma conversa')
    pesquisa.add_argument('termos', nargs='*')


def adicionar_consultas(comandos):
    listar = comandos.add_parser('projetos', help='projetos e agentes disponíveis')
    listar.set_defaults(executar=projetos)
    listar.add_argument('--pagina', type=positivo, default=1)
    listar.add_argument('pistas', nargs='*')
    ultimas = comandos.add_parser('recentes', help='resumo de conversas recentes')
    ultimas.set_defaults(executar=recentes)
    ultimas.add_argument('--antes', help='data ISO ou agente:sessao')
    regras = comandos.add_parser('restricoes', help='possíveis instruções do usuário')
    regras.set_defaults(executar=buscar)
    regras.add_argument('--pagina', type=positivo, default=1)
    regras.add_argument('--sessao')
    trecho = comandos.add_parser('abrir', help='ler agente:sessao:linha')
    trecho.set_defaults(executar=abrir)
    trecho.add_argument('ref')
    trecho.add_argument('inicio', nargs='?', type=int, default=0)
    vizinhos = comandos.add_parser('contexto', help='mensagens vizinhas e pares de operação')
    vizinhos.set_defaults(executar=contexto)
    vizinhos.add_argument('ref')


def interface():
    parser = argparse.ArgumentParser(description='Busca local de conversas. Histórico não autoriza execução.')
    parser.add_argument('--projeto', action='append', type=projeto, help='repetível; padrão: MEMORIA_PROJETO ou todos')
    parser.add_argument('--agente', action='append', choices=LEITORES)
    parser.add_argument('--excluir', action='append', help='sessão a ignorar, por id ou agente:id')
    parser.add_argument('--registrar', action='store_true', help='anexar somente métricas ao MEMORIA_LOG')
    comandos = parser.add_subparsers(dest='comando', required=True)
    adicionar_busca(comandos)
    adicionar_consultas(comandos)
    return parser


def registrar(comando, duracao, tamanho):
    destino = os.environ.get('MEMORIA_LOG')
    if not destino:
        raise ValueError('--registrar requer MEMORIA_LOG')
    metricas = {'comando': comando, 'ms': round(duracao * 1000), 'bytes': tamanho}
    with open(destino, 'a', encoding='utf-8') as arquivo:
        arquivo.write(json.dumps(metricas) + '\n')


def executar(argumentos=None):
    AVISOS.clear()
    parser = interface()
    opcoes = parser.parse_args(argumentos)
    inicio = time.perf_counter()
    try:
        if not opcoes.projeto and os.getenv('MEMORIA_PROJETO'):
            opcoes.projeto = [projeto(os.environ['MEMORIA_PROJETO'])]
        resultado = opcoes.executar(opcoes)
        if opcoes.registrar:
            registrar(opcoes.comando, time.perf_counter() - inicio, tam(resultado))
        return resultado
    except (ValueError, argparse.ArgumentTypeError) as erro:
        parser.error(str(erro))
    except OSError as erro:
        parser.error(f'falha local: {type(erro).__name__}')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    print(executar(), flush=True)
