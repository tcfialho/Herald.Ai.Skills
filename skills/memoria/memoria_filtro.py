import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

COMBINANTE = r'(?:\p{M}|\\u(?:03[0-6]|1[ad]|20[d-f]|fe2)[0-9a-f])*'
LATIM = r'[\u00c0-\u024f\u1e00-\u1eff\u212a\u212b]|\\u(?:0[012]|1e)[0-9a-f]{2}|\\u212[ab]'
USUARIO_NATIVO = r'"user(?:\.message)?"|\\u00[0-9a-fA-F]{2}'
FINAL_PARCIAL = r'[^}\s]$'


def letra_nativa(char):
    if char.isalpha():
        return fr'(?:{char}|{LATIM}){COMBINANTE}'
    if char == '/':
        return r'(?:\\?/|\\u002f)'
    return fr'(?:{re.escape(char)}|\\u{ord(char):04x})'


def padrao_nativo(termo):
    base = termo.pista.decode()
    if len(base) < 2 and termo.valor.isascii() and len(termo.valor) >= 2:
        base = termo.valor
    if not base or (len(base) == 1 and not termo.sensivel):
        return None
    completo = not termo.parcial and base == termo.valor and len(base) <= 28
    trecho_base = base[:28]
    termina_palavra = trecho_base[-1].isalnum() or trecho_base[-1] == '_'
    fim = r'(?:[^A-Za-z0-9_]|$)' if completo and termina_palavra else ''
    if termo.sensivel:
        return ''.join(r'(?:\\?/|\\u002[fF])' if char == '/' else fr'(?:{re.escape(char)}|\\u(?i:{ord(char):04x}))'
                       for char in trecho_base) + fim
    return f'(?i:{"".join(letra_nativa(char) for char in trecho_base)}){fim}'


def lotes(arquivos):
    lote = []
    tamanho = 0
    for arquivo in arquivos:
        custo = len(os.fsencode(arquivo)) + 3
        if lote and tamanho + custo > 26000:
            yield lote
            lote, tamanho = [], 0
        lote.append(arquivo)
        tamanho += custo
    if lote:
        yield lote


def localizar(executavel, padrao, arquivos):
    comando = [executavel, '--no-config', '--no-heading', '--color=never', '--encoding=none',
               '-j3', '-aHn0b', '-M1', '-e', padrao, '-e', FINAL_PARCIAL, '--', *arquivos]
    retorno = subprocess.run(comando, capture_output=True, timeout=20, stdin=subprocess.DEVNULL)
    if retorno.returncode not in (0, 1):
        return None
    posicoes = {arquivo: [] for arquivo in arquivos}
    for registro in retorno.stdout.splitlines():
        origem, resto = registro.split(b'\0', 1)
        linha, inicio, _ = resto.split(b':', 2)
        posicoes[Path(os.fsdecode(origem))].append((int(linha), int(inicio)))
    return posicoes


def listar_arquivos(executavel, padrao, arquivos):
    comando = [executavel, '--no-config', '--color=never', '--encoding=none',
               '-j3', '-al0', '-e', padrao, '-e', FINAL_PARCIAL, '--', *arquivos]
    retorno = subprocess.run(comando, capture_output=True, timeout=20, stdin=subprocess.DEVNULL)
    if retorno.returncode not in (0, 1):
        return None
    return {Path(os.fsdecode(item)) for item in retorno.stdout.split(b'\0') if item}


def executar_lotes(funcao, executavel, padrao, arquivos):
    partes = list(lotes(arquivos))
    if len(partes) == 1:
        return [funcao(executavel, padrao, partes[0])]
    with ThreadPoolExecutor(max_workers=3) as fila:
        tarefas = [fila.submit(funcao, executavel, padrao, lote) for lote in partes]
        return [tarefa.result() for tarefa in tarefas]


def localizar_todos(executavel, padrao, arquivos):
    posicoes = {}
    for parte in executar_lotes(localizar, executavel, padrao, arquivos):
        if parte is None:
            return None
        posicoes.update(parte)
    return posicoes


def selecionar_sessao(executavel, arquivos, consulta):
    ordenados = sorted(consulta.termos, key=lambda item: (len(item.pista) + (8 if item.sensivel else 0), item.sensivel), reverse=True)
    padroes = [padrao_nativo(termo) for termo in ordenados]
    if not all(padroes):
        return {}
    vivos = list(arquivos)
    for padrao in padroes:
        encontrados = set()
        for parte in executar_lotes(listar_arquivos, executavel, padrao, vivos):
            if parte is None:
                return {}
            encontrados.update(parte)
        vivos = [arquivo for arquivo in vivos if arquivo in encontrados]
        if not vivos:
            break
    posicoes = {arquivo: [] for arquivo in arquivos}
    if vivos:
        padrao_final = USUARIO_NATIVO if consulta.papel == 'usuario' else '|'.join(padroes)
        detalhes = localizar_todos(executavel, padrao_final, vivos)
        if detalhes is None:
            return {}
        posicoes.update(detalhes)
    return posicoes


def expressao_nativa(consulta):
    if consulta.regras:
        return USUARIO_NATIVO
    if not consulta.termos:
        return None
    termos = [consulta.pista] if consulta.todos else consulta.termos
    padroes = [padrao_nativo(termo) for termo in termos]
    return '|'.join(padroes) if all(padroes) else None


def selecionar(sessoes, consulta):
    executavel = shutil.which('rg')
    if not executavel or len(sessoes) < 3 or not Path(executavel).is_absolute():
        return {}
    if Path(executavel).parent == Path.cwd() or Path(executavel).name.lower() not in ('rg', 'rg.exe'):
        return {}
    arquivos = [sessao.arquivo for sessao in sessoes if sessao.agente != 'agy']
    if not arquivos:
        return {}
    try:
        if consulta.na_sessao and len(consulta.termos) > 1:
            return selecionar_sessao(executavel, arquivos, consulta)
        padrao = expressao_nativa(consulta)
        if not padrao:
            return {}
        return localizar_todos(executavel, padrao, arquivos) or {}
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired):
        return {}
