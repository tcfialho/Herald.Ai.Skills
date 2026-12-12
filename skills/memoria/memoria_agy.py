"""Campos verificados dos passos protobuf do Antigravity, lidos em SQLite."""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def varint(buffer, posicao):
    numero = 0
    for deslocamento in range(0, 70, 7):
        byte = buffer[posicao]
        posicao += 1
        numero |= (byte & 127) << deslocamento
        if byte < 128:
            return numero, posicao
    raise ValueError('varint inválido')


def campos(buffer):
    posicao = 0
    resultado = {}
    while posicao < len(buffer):
        tag, posicao = varint(buffer, posicao)
        campo, formato = divmod(tag, 8)
        if not campo:
            raise ValueError('campo inválido')
        if formato == 0:
            valor, posicao = varint(buffer, posicao)
        elif formato in (1, 2, 5):
            if formato == 2:
                tamanho, posicao = varint(buffer, posicao)
            else:
                tamanho = 8 if formato == 1 else 4
            fim = posicao + tamanho
            if fim > len(buffer):
                raise ValueError('campo incompleto')
            valor, posicao = buffer[posicao:fim], fim
        else:
            raise ValueError('formato inválido')
        resultado.setdefault(campo, []).append(valor)
    return resultado


def primeiro(mensagem, campo, default=b''):
    return mensagem.get(campo, [default])[0]


def mensagem(dados):
    if not isinstance(dados, bytes):
        raise ValueError('mensagem inválida')
    return campos(dados)


def texto(dados):
    if not isinstance(dados, bytes):
        raise ValueError('texto inválido')
    return dados.decode('utf-8')


def data(step):
    meta = mensagem(primeiro(step, 5))
    instante = mensagem(primeiro(meta, 1))
    segundos = primeiro(instante, 1, None)
    if segundos is None:
        return ''
    nanos = primeiro(instante, 2, 0)
    return datetime.fromtimestamp(segundos + nanos / 1_000_000_000, timezone.utc).isoformat()


def recuperar(tipo, step, avisar):
    if tipo == 14:
        yield 'usuario', texto(primeiro(mensagem(primeiro(step, 19)), 2))
    elif tipo == 15:
        resposta = mensagem(primeiro(step, 20))
        fala = texto(primeiro(resposta, 8) or primeiro(resposta, 1))
        if fala:
            yield 'agente', fala
        for bruto in resposta.get(7, []):
            chamada = mensagem(bruto)
            nome = texto(primeiro(chamada, 2))
            if nome:
                argumentos = texto(primeiro(chamada, 3))
                ident = texto(primeiro(chamada, 1))
                yield 'comando', f'{nome} id={ident} {argumentos}'.rstrip()
    elif tipo == 132:
        generico = mensagem(primeiro(step, 140))
        chamada = mensagem(primeiro(generico, 1))
        retorno = mensagem(primeiro(generico, 2))
        nome = texto(primeiro(chamada, 1) or primeiro(chamada, 2))
        saida = texto(primeiro(retorno, 1))
        if saida:
            yield 'resultado', f'{nome}\n{saida}' if nome else saida
        else:
            avisar('antigravity_resultado_sem_texto')
    elif tipo == 21:
        execucao = mensagem(primeiro(step, 28))
        comando = texto(primeiro(execucao, 2))
        if comando:
            yield 'comando', comando
        saida = mensagem(primeiro(execucao, 21))
        if primeiro(saida, 1):
            yield 'resultado', texto(primeiro(saida, 1))
        else:
            avisar('antigravity_resultado_sem_texto')
    elif tipo == 17:
        erro = mensagem(primeiro(mensagem(primeiro(step, 24)), 3))
        saida = texto(primeiro(erro, 1))
        if saida:
            yield 'resultado', saida
    elif tipo not in (23, 90, 98, 101):
        avisar('antigravity_tipo_de_passo_nao_lido')


def ler_banco(arquivo, avisar):
    uri = Path(arquivo).absolute().as_uri() + '?mode=ro'
    try:
        with closing(sqlite3.connect(uri, uri=True)) as conexao:
            conexao.execute('PRAGMA query_only=ON')
            for indice, tipo, formato, dados in conexao.execute(
                'SELECT idx, step_type, step_format, step_payload FROM steps ORDER BY idx'
            ):
                if formato != 0:
                    avisar('antigravity_formato_desconhecido')
                    continue
                try:
                    step = mensagem(dados)
                    if primeiro(step, 1, tipo) != tipo:
                        raise ValueError('tipo de passo divergente')
                    instante = data(step)
                    for papel, fala in recuperar(tipo, step, avisar):
                        if fala:
                            yield indice, papel, fala, instante
                except (ValueError, IndexError, OverflowError, OSError, TypeError):
                    avisar('antigravity_passo_ilegivel')
    except sqlite3.Error:
        avisar('antigravity_banco_indisponivel')
