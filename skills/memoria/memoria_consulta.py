import json
import re
from collections import defaultdict, deque
from datetime import datetime, timezone

from memoria_busca import descricao, escopo, pagina
from memoria_fontes import chave, chave_cursor, fontes
from memoria_registros import linhas, numero_linha, registros
from memoria_texto import (
    REVISAO, TETO, TETO_ABRIR, avisos, instante, mascarar, norm, tam, trecho,
)


def projetos(opcoes):
    pistas = [norm(pista) for pista in opcoes.pistas]
    encontrados = defaultdict(set)
    nomes, por_slug = {}, defaultdict(set)
    sessoes = list(fontes(opcoes))
    for sessao in sessoes:
        for caminho in sessao.projetos:
            chave_projeto = chave(caminho)
            nomes.setdefault(chave_projeto, caminho)
            if not caminho.startswith('cursor@'):
                por_slug[chave_cursor(caminho)].add(chave_projeto)
    for sessao in sessoes:
        for caminho in sessao.projetos:
            destino = chave(caminho)
            if caminho.startswith('cursor@') and len(por_slug.get(destino, ())) == 1:
                destino = next(iter(por_slug[destino]))
            if all(pista in norm(nomes[destino]) for pista in pistas):
                encontrados[destino].add(sessao.agente)
    blocos = []
    for indice in sorted(encontrados):
        agentes = ','.join(sorted(encontrados[indice]))
        endereco = json.dumps(mascarar(nomes[indice]), ensure_ascii=False)
        blocos.append(f'{endereco} agentes={agentes}')
    return pagina(f'MEMORIA projetos={len(blocos)} pagina={opcoes.pagina}', blocos, opcoes.pagina)


def localizar(opcoes):
    referencia, _, linha = opcoes.ref.rpartition(':')
    formato = r'(?:bd|db)?[0-9]+' if referencia.startswith('agy:') else r'[1-9][0-9]*'
    if not re.fullmatch(formato, linha):
        raise ValueError('use agente:sessao:linha')
    candidatas = list(fontes(opcoes, referencia))
    if len(candidatas) > 1:
        raise ValueError('referência ambígua; especifique --projeto')
    return (candidatas[0] if candidatas else None), linha


def referencia_banco(sessao, linha):
    if sessao.agente != 'agy' or not linha.isdigit() or sessao.arquivo == sessao.banco:
        return ''
    if not sessao.banco.is_file():
        return ''
    evento = next((item for _, item in linhas(sessao.arquivo, alvo=int(linha))), {})
    passo = evento.get('step_index')
    if isinstance(passo, int) and passo >= 0:
        return f' consultar_banco={sessao.ref}:db{passo}'
    return ''


def parte_registro(ref, bruto, inicio, detalhes):
    if inicio < 0 or inicio > len(bruto) or (inicio < len(bruto) and bruto[inicio] & 0xc0 == 0x80):
        raise ValueError('copie o deslocamento em bytes indicado na continuação')

    def cabecalho(fim):
        return f'{ref} bytes={inicio}-{fim} de {len(bruto)} {detalhes}\n'

    proxima = f'\ncontinua: abrir {ref} '
    reserva = tam(cabecalho(len(bruto)) + proxima + str(len(bruto)) + avisos())
    espaco = TETO_ABRIR - reserva
    if espaco < 4:
        raise ValueError('referência excede o limite de saída')
    parte = bruto[inicio:inicio + espaco].decode(errors='ignore')
    fim = inicio + tam(parte)
    if fim == inicio and inicio < len(bruto):
        raise ValueError('referência excede o limite de saída')
    rodape = proxima + str(fim) if fim < len(bruto) else ''
    return cabecalho(fim) + parte + rodape + avisos()


def abrir(opcoes):
    sessao, linha = localizar(opcoes)
    if not sessao:
        return 'referencia nao encontrada no escopo' + avisos()
    itens = list(registros(sessao, alvo=linha))
    if not itens:
        return 'registro indisponivel' + avisos()
    bruto = '\n'.join(f'[{item.papel}] {mascarar(item.conteudo)}' for item in itens).encode()
    truncada = any(item.papel == 'resultado' and re.search(r'(?m)^Warning: truncated output\b', item.conteudo)
                   for item in itens)
    estado = 'truncada' if truncada else 'desconhecida'
    detalhes = f'{descricao(itens[0])} {sessao.rotulo} completude_da_saida_original={estado}'
    detalhes += referencia_banco(sessao, linha)
    return parte_registro(opcoes.ref, bruto, opcoes.inicio, detalhes)


def id_operacao(registro):
    if registro.papel not in ('comando', 'resultado'):
        return None
    codigo = re.match(r'^(?:\S+ )?id=([^\s]+)', registro.conteudo)
    if codigo and codigo[1] not in ('None', 'null'):
        return codigo[1]
    return None


def resolver_pares(centro, comandos):
    resultados_centro = {id_operacao(item) for item in centro if item.papel == 'resultado'} - {None}
    comandos_centro = {id_operacao(item) for item in centro if item.papel == 'comando'} - {None}
    pares = [comandos[cid] for cid in resultados_centro - comandos_centro if cid in comandos]
    return pares, comandos_centro - resultados_centro


def vizinhos(sessao, linha):
    anteriores = deque(maxlen=2)
    comandos, centro, pares, posteriores = {}, [], [], []
    pendentes = set()
    estado = 0
    for item in registros(sessao):
        if item.linha == linha:
            estado = 1
            centro.append(item)
            continue
        if estado == 0:
            anteriores.append(item)
            if item.papel == 'comando' and (cid := id_operacao(item)):
                comandos[cid] = item
            continue
        if estado == 1:
            estado = 2
            pares, pendentes = resolver_pares(centro, comandos)
        cid = id_operacao(item)
        if cid and cid in pendentes:
            pares.append(item)
            pendentes.discard(cid)
        elif len(posteriores) < 3:
            posteriores.append(item)
        if len(posteriores) == 3 and not pendentes:
            break
    if not centro:
        return []
    if estado == 1:
        pares, _ = resolver_pares(centro, comandos)
    return list(dict.fromkeys([*centro, *pares, *posteriores, *reversed(anteriores)]))


def ordem_linha(item):
    return item.linha.startswith('bd'), numero_linha(item.linha)


def formatar_contexto(sessao, linha, itens):
    cabecalho = f'MEMORIA contexto={sessao.ref} {sessao.rotulo} alvo={linha}'
    aviso_corte = f'(+99 omitidos; use abrir {sessao.ref}:{linha})'
    restante = TETO - tam(cabecalho) - tam(aviso_corte) - tam(avisos()) - 55
    blocos = {}
    for item in itens:
        limite = 270 if item.linha == linha else 145
        conteudo = trecho(mascarar(item.conteudo), limite)
        bloco = f'[:{item.linha} {descricao(item)}] {conteudo}'
        restante -= tam(bloco) + 1
        if restante < 0:
            break
        blocos[item] = bloco
    ordenados = [blocos[item] for item in sorted(blocos, key=ordem_linha)]
    omitidos = len(itens) - len(blocos)
    if omitidos:
        ordenados.append(f'(+{omitidos} omitidos; use abrir {sessao.ref}:{linha})')
    return '\n'.join([cabecalho, *ordenados]) + avisos()


def contexto(opcoes):
    sessao, linha = localizar(opcoes)
    if not sessao:
        return 'referencia nao encontrada no escopo' + avisos()
    if linha.startswith('db'):
        return 'para o banco, use abrir ' + opcoes.ref
    itens = vizinhos(sessao, linha)
    if not itens:
        return 'registro indisponivel' + avisos()
    return formatar_contexto(sessao, linha, itens)


def possivel_fala(bruto):
    return b'"user' in bruto or b'"assistant' in bruto or b'\\u00' in bruto


def resumo_sessao(sessao):
    primeiro, usuario, ultimo, revisao = None, None, None, None
    for item in registros(sessao, filtro=possivel_fala):
        if item.papel not in ('usuario', 'agente'):
            continue
        if item.papel == 'usuario':
            primeiro = primeiro or item
            if usuario and usuario != primeiro and REVISAO.search(norm(usuario.conteudo)):
                revisao = usuario
            usuario = item
        ultimo = item
    if not primeiro:
        return None
    quando = instante(ultimo.quando or usuario.quando)
    if quando.year == 1 and sessao.mtime > 0:
        quando = datetime.fromtimestamp(sessao.mtime, timezone.utc)
    return (quando, sessao.ref), sessao, (primeiro, revisao, usuario, ultimo)


def formatar_resumo(sessao, itens):
    linhas_resumo = [f'[{sessao.ref} {sessao.rotulo}]']
    for item in dict.fromkeys(itens):
        if item is None:
            continue
        marca = 'revisao? ' if item == itens[1] else ''
        conteudo = trecho(mascarar(item.conteudo), 155)
        linhas_resumo.append(f'[:{item.linha} {marca}{descricao(item)}] {conteudo}')
    return '\n'.join(linhas_resumo)


def limite_recentes(sessoes, antes):
    if not antes:
        return None
    for sessao in sessoes:
        if sessao.ref == antes:
            resumo = resumo_sessao(sessao)
            if resumo:
                return resumo[0]
            return datetime.fromtimestamp(sessao.mtime, timezone.utc), antes
    data = instante(antes)
    if data.year == 1:
        raise ValueError('use uma data ISO ou agente:sessao em --antes')
    return data, ''


def epoch_seguro(data):
    return 0.0 if data.year < 1971 else data.timestamp()


def montar_recentes(escopo_nome, total, formatados):
    cabecalho = f'MEMORIA escopo={escopo_nome} sessoes={total}'
    reserva = tam(avisos()) + 75
    blocos, ultimo_ref, mais_antiga = [cabecalho], '', None
    usados = tam(cabecalho)
    cheia = False
    for ordem, bloco in formatados:
        tamanho = tam(bloco) + 1
        if len(blocos) > 1 and usados + tamanho + reserva > TETO:
            blocos.append('continua: recentes --antes ' + ultimo_ref)
            cheia = True
            break
        blocos.append(bloco)
        usados += tamanho
        ultimo_ref = ordem[1]
        mais_antiga = epoch_seguro(ordem[0])
    return '\n'.join(blocos) + avisos(), cheia, mais_antiga


def recentes(opcoes):
    sessoes = list(fontes(opcoes))
    sessoes.sort(key=lambda sessao: (sessao.mtime, sessao.ref), reverse=True)
    limite = limite_recentes(sessoes, opcoes.antes)
    formatados, limite_parada = [], None
    nome_escopo = escopo(opcoes)
    for sessao in sessoes:
        if sessao.ref == opcoes.antes:
            continue
        if limite_parada is not None and sessao.mtime + 60 < limite_parada:
            break
        resumo = resumo_sessao(sessao)
        if not resumo or (limite and resumo[0] >= limite):
            continue
        formatados.append((resumo[0], formatar_resumo(resumo[1], resumo[2])))
        formatados.sort(reverse=True, key=lambda item: item[0])
        _, cheia, mais_antiga = montar_recentes(nome_escopo, len(sessoes), formatados)
        if cheia:
            limite_parada = mais_antiga
    saida, _, _ = montar_recentes(nome_escopo, len(sessoes), formatados)
    return saida
