import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from memoria_filtro import selecionar
from memoria_fontes import Sessao, fontes
from memoria_registros import Registro, registros
from memoria_texto import (
    REGRA, REVISAO, TETO, avisar, avisos, corta, instante, mascarar_texto, norm, tam, trecho,
)

PESOS = {'usuario': 4, 'agente': 3, 'resultado': 2, 'comando': 1}
LEITOR = re.compile(r'(?:^|[^\w])memoria(?:_v3)?\.py\b')
ECO = re.compile(r'\bMEMORIA (?:projetos?|escopo|contexto|sessoes)=|\b(?:cursor|codex|claude|agy|copilot):\S+ bytes=')
ECO_PEDIDO = re.compile(r'^\s*/memoria(?:\s|$)')
SIGLA = re.compile(r'[A-Z]{2}')


def peso_pista(termo):
    return len(termo.pista) + (8 if termo.sensivel else 0), termo.sensivel


def expressao(valor, parcial):
    literal = re.escape(valor)
    if parcial:
        return re.compile(literal)
    inicio = r'(?<!\w)' if re.match(r'\w', valor) else ''
    fim = r'(?!\w)' if re.search(r'\w$', valor) else ''
    return re.compile(inicio + literal + fim)


class Termo:
    def __init__(self, termo, opcoes):
        self.parcial = opcoes.parcial
        self.sensivel = opcoes.exato or bool(SIGLA.fullmatch(termo))
        self.valor = termo if self.sensivel else norm(termo)
        if not self.valor.strip():
            raise ValueError('termo vazio')
        self.padrao = expressao(self.valor, opcoes.parcial)
        self.pista = max(re.findall(r'[a-zA-Z0-9_]+', self.valor), key=len, default='').encode()
        fim = rb'(?!\w)' if not opcoes.parcial and self.pista == self.valor.encode() else b''
        self.rapido = re.compile(re.escape(self.pista) + fim)

    def posicao(self, original, normalizado):
        texto = original if self.sensivel else normalizado
        if self.valor not in texto:
            return None
        match = self.padrao.search(texto)
        return match.start() if match else None

    def candidata(self, bruto, minusculas=None):
        if not self.pista:
            return True
        if self.sensivel:
            return bool(self.rapido.search(bruto) or b'\\u' in bruto)
        if not bruto.isascii() or b'\\u' in bruto:
            return True
        return self.pista in (bruto.lower() if minusculas is None else minusculas)


class Consulta:
    def __init__(self, opcoes):
        self.regras = opcoes.comando == 'restricoes'
        self.papel = 'usuario' if self.regras else opcoes.papel
        self.termos = [Termo(termo, opcoes) for termo in dict.fromkeys(getattr(opcoes, 'termos', []))]
        if not self.regras and not self.termos and not getattr(opcoes, 'sessao', None):
            raise ValueError('informe termos ou --sessao')
        self.na_sessao = getattr(opcoes, 'na_sessao', False)
        self.todos = not (getattr(opcoes, 'qualquer', False) or self.na_sessao)
        self.normalizar = any(not termo.sensivel for termo in self.termos)
        self.pista = max(self.termos, key=peso_pista, default=None)
        self.preselecionar = self.na_sessao and len(self.termos) > 1 and bool(self.pista and self.pista.pista)

    def candidata(self, bruto):
        if self.papel == 'usuario' and b'"user' not in bruto and b'\\u00' not in bruto:
            return False
        if self.regras or not self.termos:
            return True
        if self.todos:
            return self.pista.candidata(bruto)
        minusculas = bruto.lower() if self.normalizar and bruto.isascii() else None
        return any(termo.candidata(bruto, minusculas) for termo in self.termos)

    def localizar(self, conteudo):
        if self.regras:
            match = REGRA.search(norm(conteudo))
            return {0: match.start()} if match else {}
        if not self.termos:
            return {0: 0}
        normalizado = norm(conteudo) if self.normalizar else ''
        posicoes = {}
        for indice, termo in enumerate(self.termos):
            posicao = termo.posicao(conteudo, normalizado)
            if posicao is not None:
                posicoes[indice] = posicao
            elif self.todos:
                return {}
        return posicoes

    def elegivel(self, registro):
        conteudo = registro.conteudo
        if registro.papel == 'comando' and 'memoria' in conteudo and LEITOR.search(conteudo):
            return False
        if registro.papel == 'resultado' and ('MEMORIA ' in conteudo or ' bytes=' in conteudo) and ECO.search(conteudo):
            return False
        return self.regras or registro.papel != 'usuario' or not ECO_PEDIDO.match(conteudo)

    def contem_pista(self, sessao, posicoes):
        def possibilidade(bruto):
            if not self.candidata(bruto):
                return False
            if self.pista.sensivel:
                return bool(self.pista.rapido.search(bruto) or b'\\u' in bruto)
            return not bruto.isascii() or self.pista.pista in bruto.lower() or b'\\u' in bruto

        for item in registros(sessao, possibilidade, posicoes=posicoes):
            if self.papel and self.papel != item.papel:
                continue
            normalizado = '' if self.pista.sensivel else norm(item.conteudo)
            if self.pista.posicao(item.conteudo, normalizado) is not None and self.elegivel(item):
                return True
        return False

    def encontrar(self, registro, melhores):
        if self.papel and self.papel != registro.papel:
            return None
        conteudo = registro.conteudo
        posicoes = self.localizar(conteudo)
        if not posicoes or not self.elegivel(registro):
            return None
        candidato = pontuar(registro, posicoes, self.regras)
        if melhores and all(indice in melhores and melhores[indice].ordem() >= candidato.ordem() for indice in posicoes):
            return None
        limpo, mascarados = mascarar_texto(conteudo)
        if limpo != conteudo:
            posicoes = self.localizar(limpo)
        if not posicoes:
            return None
        seguro = registro._replace(conteudo=limpo)
        return pontuar(seguro, posicoes, self.regras, mascarados).resumir(posicoes)


@dataclass(frozen=True)
class Ocorrencia:
    registro: Registro
    termos: frozenset
    revisao: bool
    qualidade: tuple
    mascarados: int = 0

    def ordem(self):
        return (self.revisao, len(self.termos), PESOS[self.registro.papel], self.qualidade,
                instante(self.registro.quando), self.registro.linha.startswith('bd'),
                int(self.registro.linha.lstrip('bd')))

    def resumir(self, posicoes):
        inicio, fim = min(posicoes.values()), max(posicoes.values())
        corpo = self.registro.conteudo
        resumo = trecho(corpo, posicao=inicio)
        if fim - inicio > 100:
            resumo = trecho(corpo, 85, inicio) + ' ' + trecho(corpo, 85, fim)
        compacto = self.registro._replace(conteudo=resumo)
        return Ocorrencia(compacto, self.termos, self.revisao, self.qualidade, self.mascarados)


def pontuar(registro, posicoes, regras, mascarados=0):
    revisao = regras and bool(REVISAO.search(norm(registro.conteudo)))
    distancia = max(posicoes.values()) - min(posicoes.values())
    qualidade = (len(registro.conteudo) <= 400, -min(200, distancia))
    return Ocorrencia(registro, frozenset(posicoes), revisao, qualidade, mascarados)


def descricao(registro):
    quando = instante(registro.quando)
    marca = quando.strftime('%Y-%m-%dT%H:%MZ') if quando.year > 1 else 's/data'
    return f'{registro.papel} {marca}'


@dataclass
class Grupo:
    sessao: Sessao
    melhores: list

    def ordem(self, atual):
        ordem = self.melhores[0].ordem()
        quando = ordem[4]
        if quando.year == 1 and self.sessao.mtime > 0:
            quando = datetime.fromtimestamp(self.sessao.mtime, timezone.utc)
        return ordem[:4] + (self.sessao.pertence(atual), quando) + ordem[5:] + (self.sessao.ref,)

    def formatar(self, compacta):
        principal = self.melhores[0].registro
        if compacta:
            return f'[:{principal.linha} {descricao(principal)}] {principal.conteudo}'
        cabecalho = f'[{self.sessao.ref}:{principal.linha} {descricao(principal)} {self.sessao.rotulo}]'
        bloco = f'{cabecalho} {principal.conteudo}'
        for outro in self.melhores[1:3]:
            registro = outro.registro
            bloco += f'\n  [:{registro.linha} {descricao(registro)}] {registro.conteudo}'
        return bloco


def candidatos(sessao, consulta, posicoes):
    if posicoes is None and consulta.preselecionar:
        if not consulta.contem_pista(sessao, None):
            return
    yield from registros(sessao, consulta.candidata, posicoes=posicoes)


def agrupar(sessao, consulta, opcoes, posicoes):
    melhores = {}
    individuais = []
    separar = opcoes.sessao or consulta.regras
    for registro in candidatos(sessao, consulta, posicoes):
        item = consulta.encontrar(registro, None if separar else melhores)
        if not item:
            continue
        if separar:
            individuais.append(Grupo(sessao, [item]))
        for indice in item.termos:
            if indice not in melhores or item.ordem() > melhores[indice].ordem():
                melhores[indice] = item
    if not melhores or (consulta.na_sessao and consulta.termos and len(melhores) != len(consulta.termos)):
        return []
    selecao = sorted(set(melhores.values()), key=Ocorrencia.ordem, reverse=True)
    escolhidos = [grupo.melhores[0] for grupo in individuais] if individuais else selecao
    mascarados = sum(item.mascarados for item in escolhidos)
    if mascarados:
        avisar('trechos_mascarados', mascarados)
    return individuais or [Grupo(sessao, selecao)]


def pagina(cabecalho, blocos, numero):
    limite = TETO - tam(cabecalho) + len(str(numero)) - 58 - tam(avisos())
    atual, usados = 1, 0
    linhas = []
    for bloco in blocos:
        compacto = corta(bloco, limite - 1)
        tamanho = tam(compacto) + 1
        if usados + tamanho > limite:
            if atual == numero:
                linhas.append(f'continua: --pagina {numero + 1}')
                break
            atual += 1
            usados = 0
        usados += tamanho
        if atual == numero:
            linhas.append(compacto)
    return '\n'.join([cabecalho, *linhas]) + avisos()


def escopo(opcoes):
    if getattr(opcoes, 'sessao', None):
        return 'sessao'
    if opcoes.projeto:
        return 'projeto'
    return 'global'


def apresentar(opcoes, sessoes, grupos):
    tipo = 'achados' if opcoes.sessao else 'conversas'
    if opcoes.comando == 'restricoes':
        tipo = 'possiveis-restricoes'
    origem = f'sessoes={len(sessoes)}'
    if opcoes.sessao and grupos:
        origem = f'{opcoes.sessao} {grupos[0].sessao.rotulo}'
    cabecalho = f'MEMORIA escopo={escopo(opcoes)} {origem} {tipo}={len(grupos)} pagina={opcoes.pagina}'
    blocos = (grupo.formatar(opcoes.sessao) for grupo in grupos)
    return pagina(cabecalho, blocos, opcoes.pagina)


def buscar(opcoes):
    consulta = Consulta(opcoes)
    grupos = []
    sessoes = list(fontes(opcoes))
    if opcoes.sessao and len(sessoes) > 1:
        raise ValueError('referência ambígua; especifique --projeto')
    indices = selecionar(sessoes, consulta)
    for sessao in sessoes:
        grupos.extend(agrupar(sessao, consulta, opcoes, indices.get(sessao.arquivo)))
    atual = (os.getcwd(),)
    if opcoes.sessao and not consulta.regras:
        grupos.sort(key=lambda grupo: grupo.melhores[0].ordem()[-2:], reverse=True)
    else:
        grupos.sort(key=lambda grupo: grupo.ordem(atual), reverse=True)
    return apresentar(opcoes, sessoes, grupos)
