import json
import re
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from memoria_agy import ler_banco
from memoria_texto import (
    INJETADO, INJETADO_CLAUDE, INJETADO_COPILOT, INJETADO_CURSOR, avisar, campo, mesmo_ou_sub, texto,
)


class Registro(NamedTuple):
    linha: str
    papel: str
    conteudo: str
    quando: str


def selecionar_linhas(fluxo, posicoes):
    if posicoes is None:
        yield from enumerate(fluxo, 1)
        return
    for numero, inicio in posicoes:
        fluxo.seek(inicio)
        yield numero, fluxo.readline()


def linhas(arquivo, filtro=None, alvo=None, posicoes=None):
    if posicoes == []:
        return
    with open(arquivo, 'rb') as fluxo:
        for numero, bruto in selecionar_linhas(fluxo, posicoes):
            if alvo and numero < alvo:
                continue
            if alvo and numero > alvo:
                break
            if filtro and bruto.endswith(b'\n') and not filtro(bruto):
                continue
            try:
                evento = json.loads(bruto)
            except (ValueError, RecursionError):
                avisar('linha_ilegivel' if bruto.endswith(b'\n') else 'registro_final_parcial')
                continue
            if isinstance(evento, dict):
                yield numero, evento
            else:
                avisar('linha_ilegivel')


def chamada(bloco):
    return f"{bloco.get('name', '')} id={bloco.get('id', '')} {campo(bloco.get('input', {}))}"


def retorno(bloco):
    return f"id={bloco.get('tool_use_id', '')} erro={bool(bloco.get('is_error'))} {campo(bloco.get('content'))}"


def blocos_mensagem(mensagem, papel):
    blocos = mensagem.get('content')
    if isinstance(blocos, str):
        yield papel, blocos
        return
    if not isinstance(blocos, list):
        avisar('bloco_desconhecido')
        return
    for bloco in blocos:
        if not isinstance(bloco, dict):
            avisar('bloco_desconhecido')
        elif bloco.get('type') == 'text':
            yield papel, bloco.get('text')
        elif bloco.get('type') == 'tool_use':
            yield 'comando', chamada(bloco)
        elif bloco.get('type') == 'tool_result':
            yield 'resultado', retorno(bloco)
        elif bloco.get('type') not in ('thinking', 'redacted_thinking'):
            avisar('bloco_desconhecido')


def claude(evento, sessao):
    if evento.get('isMeta') or evento.get('isCompactSummary'):
        return
    if evento.get('type') not in ('user', 'assistant'):
        return
    diretorio = evento.get('cwd')
    if not isinstance(diretorio, str) or not diretorio or not sessao.projetos:
        avisar('registro_sem_diretorio_omitido')
        return
    if not mesmo_ou_sub(diretorio, sessao.projetos[0]):
        avisar('registro_de_outro_diretorio_omitido')
        return
    papel = 'usuario' if evento['type'] == 'user' else 'agente'
    if evento.get('isSidechain') and papel == 'usuario':
        papel = 'agente'
    for autor, conteudo in blocos_mensagem(evento['message'], papel):
        if autor != 'usuario' or (isinstance(conteudo, str) and not conteudo.lstrip().startswith(INJETADO_CLAUDE)):
            yield autor, conteudo


def codex(evento, _sessao):
    if evento.get('type') != 'response_item':
        return
    item = evento['payload']
    tipo = item.get('type')
    if tipo == 'message' and item.get('role') in ('user', 'assistant'):
        conteudo = texto(item.get('content'))
        if item['role'] == 'user' and conteudo.lstrip().startswith(INJETADO):
            return
        yield 'usuario' if item['role'] == 'user' else 'agente', conteudo
    elif tipo in ('function_call', 'custom_tool_call'):
        args = campo(item.get('arguments', item.get('input', '')))
        yield 'comando', f"{item.get('name')} id={item.get('call_id')} {args}"
    elif tipo in ('function_call_output', 'custom_tool_call_output'):
        yield 'resultado', f"id={item.get('call_id')} {campo(item.get('output'))}"
    elif tipo not in ('message', 'reasoning'):
        avisar('bloco_desconhecido')


PEDIDO = re.compile(r'<user_query>(.*?)</user_query>', re.S)
NOTIFICACAO_SISTEMA = 'Briefly inform the user about the task result and perform any follow-up actions (if needed).'
HORA = re.compile(r'<timestamp>([^<]+)</timestamp>')
MESES = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()
FORMATO = re.compile(r'(\w{3}) (\d{1,2}), (\d{4}), (\d{1,2}):(\d\d) (AM|PM) \(UTC([+-]\d{1,2})?\)')


def horario_cursor(conteudo):
    marca = HORA.search(conteudo)
    if not marca:
        return ''
    valor = marca[1].strip()
    partes = FORMATO.search(valor)
    if not partes:
        return valor if re.match(r'\d{4}-\d\d-\d\d', valor) else ''
    mes, dia, ano, hora, minuto, turno, fuso = partes.groups()
    try:
        horas = int(hora) % 12 + (12 if turno == 'PM' else 0)
        zona = timezone(timedelta(hours=int(fuso or 0)))
        return datetime(int(ano), MESES.index(mes.lower()) + 1, int(dia), horas, int(minuto), tzinfo=zona).isoformat()
    except (ValueError, OverflowError):
        return ''


def limpar_cursor(conteudo):
    if not isinstance(conteudo, str):
        return None
    pedidos = [parte.strip() for parte in PEDIDO.findall(conteudo) if parte.strip()]
    if pedidos:
        if '<system_notification>' in conteudo and pedidos == [NOTIFICACAO_SISTEMA]:
            return None
        return '\n'.join(pedidos)
    if conteudo.lstrip().startswith(INJETADO_CURSOR):
        return None
    return conteudo


def cursor(evento, sessao):
    mensagem = evento.get('message', evento)
    origem = evento.get('role') or mensagem.get('role')
    if origem not in ('user', 'assistant', 'tool'):
        return
    if origem == 'tool':
        yield 'resultado', texto(mensagem.get('content'))
        return
    papel = 'usuario' if origem == 'user' else 'agente'
    for autor, conteudo in blocos_mensagem(mensagem, papel):
        if autor != 'usuario':
            yield autor, conteudo
            continue
        limpo = limpar_cursor(conteudo)
        if limpo is not None:
            yield 'agente' if sessao.filha else autor, limpo


def pedido_agy(conteudo):
    pedido = re.fullmatch(r'\s*<USER_REQUEST>(.*)</USER_REQUEST>\s*(?:<ADDITIONAL_METADATA>.*)?', conteudo, re.S)
    return pedido[1].strip() if pedido else conteudo


def agy_transcript(evento, _sessao):
    tipo = evento.get('type')
    conteudo = evento.get('content') or ''
    if tipo == 'USER_INPUT':
        yield 'usuario', pedido_agy(conteudo)
    elif tipo == 'PLANNER_RESPONSE':
        yield 'agente', conteudo
        chamadas = evento.get('tool_calls') or []
        if not isinstance(chamadas, list):
            avisar('bloco_desconhecido')
            return
        for comando in chamadas:
            yield 'comando', campo(comando)
    elif tipo not in ('SYSTEM_MESSAGE', 'CHECKPOINT', 'CONVERSATION_HISTORY'):
        yield 'resultado', conteudo

def copilot_saida(dados):
    partes = []
    resultado = dados.get('result')
    if isinstance(resultado, dict):
        corpo = resultado.get('content')
        if not isinstance(corpo, str) or not corpo:
            corpo = resultado.get('detailedContent')
        if isinstance(corpo, str) and corpo:
            partes.append(corpo)
        elif resultado:
            partes.append(campo(resultado))
    elif resultado is not None:
        partes.append(campo(resultado))
    erro = dados.get('error')
    if isinstance(erro, dict):
        mensagem = erro.get('message')
        partes.append(mensagem if isinstance(mensagem, str) and mensagem else campo(erro))
    elif erro is not None:
        partes.append(campo(erro))
    return '\n'.join(partes)


def copilot(evento, _sessao):
    tipo = evento.get('type')
    if tipo not in ('user.message', 'assistant.message', 'tool.execution_start', 'tool.execution_complete'):
        return
    dados = evento['data']
    conteudo = dados.get('content')
    if tipo == 'user.message':
        if not evento.get('agentId') and isinstance(conteudo, str) and not conteudo.lstrip().startswith(INJETADO_COPILOT):
            yield 'usuario', conteudo
    elif tipo == 'assistant.message':
        yield 'agente', conteudo
    elif tipo == 'tool.execution_start':
        nome = dados.get('toolName') or ''
        ident = dados.get('toolCallId') or ''
        argumentos = campo(dados.get('arguments', ''))
        yield 'comando', f'{nome} id={ident} {argumentos}'.lstrip()
    else:
        ident = dados.get('toolCallId') or ''
        erro = {True: 'False', False: 'True'}.get(dados.get('success'), 'desconhecido')
        yield 'resultado', f'id={ident} erro={erro} {copilot_saida(dados)}'


LEITORES = {'claude': claude, 'codex': codex, 'copilot': copilot, 'cursor': cursor, 'agy': agy_transcript}


def horario_evento(sessao, evento):
    quando = evento.get('timestamp') or evento.get('created_at') or ''
    if quando or sessao.agente != 'cursor':
        return quando
    mensagem = evento.get('message') if isinstance(evento.get('message'), dict) else evento
    if (evento.get('role') or mensagem.get('role')) == 'user':
        return horario_cursor(texto(mensagem.get('content')))
    return ''


def extrair(sessao, numero, evento):
    leitor = LEITORES[sessao.agente]
    try:
        quando = horario_evento(sessao, evento)
        for papel, conteudo in leitor(evento, sessao):
            if isinstance(conteudo, str) and conteudo.strip():
                conteudo.encode('utf-8')
                yield Registro(str(numero), papel, conteudo, str(quando))
    except UnicodeError:
        avisar('bloco_unicode_invalido')
    except (KeyError, AttributeError, TypeError, RecursionError, ValueError):
        avisar('bloco_desconhecido')


def do_banco(banco, prefixo='', alvo=None):
    for indice, papel, conteudo, quando in ler_banco(banco, avisar):
        if alvo is None or indice == alvo:
            yield Registro(f'{prefixo}{indice}', papel, conteudo, quando)


def antigravity(sessao, alvo):
    banco = sessao.banco
    if sessao.arquivo == banco or (alvo and alvo.startswith('db')):
        yield from do_banco(banco, alvo=numero_linha(alvo))
        return
    if alvo and alvo.isdigit():
        for numero, evento in linhas(sessao.arquivo, alvo=int(alvo)):
            yield from extrair(sessao, numero, evento)
        return
    vistos = set()
    for numero, evento in linhas(sessao.arquivo):
        for registro in extrair(sessao, numero, evento):
            vistos.add((evento.get('step_index'), registro.papel))
            if alvo is None or registro.linha == alvo:
                yield registro
    if not banco.is_file():
        return
    for registro in do_banco(banco, 'bd', numero_linha(alvo)):
        if (int(registro.linha[2:]), registro.papel) not in vistos:
            avisar('antigravity_registro_complementar_do_banco')
            yield registro


def numero_linha(alvo):
    return int(alvo.lstrip('bd')) if alvo else None


def registros(sessao, filtro=None, alvo=None, posicoes=None):
    try:
        if sessao.agente == 'agy':
            yield from antigravity(sessao, alvo)
            return
        for numero, evento in linhas(sessao.arquivo, filtro, numero_linha(alvo), posicoes):
            yield from extrair(sessao, numero, evento)
    except OSError as erro:
        avisar(f'leitura_{sessao.agente}_{type(erro).__name__}')
