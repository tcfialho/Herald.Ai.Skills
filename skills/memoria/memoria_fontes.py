import json
import os
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlsplit

from memoria_registros import LEITORES, linhas
from memoria_texto import avisar, mascarar, norm_caminho, trecho

PERFIL = Path.home()
AGY = PERFIL / '.gemini/antigravity-cli'
PADROES = {
    'claude': ('.claude/projects/**/*.jsonl',),
    'codex': ('.codex/sessions/**/*.jsonl', '.codex/archived_sessions/*.jsonl'),
    'copilot': ('.copilot/session-state/*/events.jsonl',),
    'cursor': ('.cursor/projects/*/agent-transcripts/**/*.jsonl',),
}
IDENTIFICADOR = re.compile(r'[A-Za-z0-9_.-]{1,170}')


def chave(projeto):
    if projeto.startswith('cursor@'):
        return projeto.casefold()
    return norm_caminho(projeto)


def chave_cursor(caminho):
    rotulo = re.sub('[^a-zA-Z0-9]+', '-', caminho).strip('-')
    return 'cursor@' + rotulo.casefold()


@dataclass
class Sessao:
    agente: str
    arquivo: Path
    codigo: str
    _projetos: tuple | None = field(default=None, repr=False, compare=False)
    _mtime: float | None = field(default=None, repr=False, compare=False)

    @property
    def projetos(self):
        if self._projetos is None:
            self._projetos = resolver_projetos(self.agente, self.arquivo)
        return self._projetos

    @property
    def mtime(self):
        if self._mtime is None:
            try:
                self._mtime = self.arquivo.stat().st_mtime
            except OSError:
                self._mtime = 0.0
        return self._mtime

    @property
    def ref(self):
        return f'{self.agente}:{self.codigo}'

    @property
    def filha(self):
        return self.agente == 'cursor' and self.arquivo.parent.name == 'subagents'

    @property
    def banco(self):
        return AGY / 'conversations' / f'{self.codigo}.db'

    @property
    def rotulo(self):
        if not self.projetos:
            return '?'
        nome = mascarar(self.projetos[0])
        if nome.startswith('cursor@'):
            prefixo = chave_cursor(str(PERFIL)) + '-'
            nome = nome[len(prefixo):] if nome.casefold().startswith(prefixo) else nome.removeprefix('cursor@')
        else:
            nome = nome.rstrip('\\/').replace('\\', '/').split('/')[-1]
        return trecho(nome[-55:], 60) + ('+' if len(self.projetos) > 1 else '')

    def pertence(self, projetos):
        if not projetos:
            return True
        candidatas = {chave(projeto) for projeto in self.projetos}
        if self.agente == 'cursor':
            return any(chave_cursor(projeto) in candidatas or chave(projeto) in candidatas for projeto in projetos)
        slugs = {chave_cursor(projeto) for projeto in self.projetos}
        return any(chave(projeto) in candidatas or chave(projeto) in slugs for projeto in projetos)


def projeto_claude(arquivo):
    for _, registro in linhas(arquivo):
        caminho = registro.get('cwd')
        if isinstance(caminho, str) and caminho:
            return caminho


def cabecalho(arquivo):
    return next((evento for _, evento in linhas(arquivo, alvo=1)), {})


def projeto_codex(arquivo):
    registro = cabecalho(arquivo)
    if registro.get('type') == 'session_meta':
        return registro['payload'].get('cwd')


def projeto_copilot(arquivo):
    registro = cabecalho(arquivo)
    if registro.get('type') == 'session.start':
        contexto = registro.get('data', {}).get('context') or {}
        if isinstance(contexto, dict) and contexto.get('cwd'):
            return contexto['cwd']
    workspace = arquivo.with_name('workspace.yaml')
    if workspace.is_file():
        with workspace.open(encoding='utf-8', errors='replace') as fluxo:
            for linha in fluxo:
                if linha.startswith('cwd:'):
                    return linha[4:].strip().strip('"\'')


def projeto_cursor(arquivo):
    pasta = next(pasta for pasta in arquivo.parents if pasta.name == 'agent-transcripts')
    return 'cursor@' + pasta.parent.name


PROJETOS = {
    'claude': projeto_claude,
    'codex': projeto_codex,
    'copilot': projeto_copilot,
    'cursor': projeto_cursor,
}


def diretorios_agy(bruto):
    uris = json.loads(bruto or '[]')
    if not isinstance(uris, list):
        raise ValueError('lista de projetos inválida')
    diretorios = set()
    for endereco in uris:
        if not isinstance(endereco, str):
            continue
        uri = urlsplit(endereco)
        if uri.scheme != 'file' or uri.netloc not in ('', 'localhost') or not uri.path.startswith('/'):
            continue
        caminho = unquote(uri.path)
        if os.name == 'nt' and re.match(r'^/[a-zA-Z]:/', caminho):
            caminho = caminho[1:]
        diretorios.add(os.path.normpath(caminho))
    return tuple(sorted(diretorios))


def fontes_agy(explicito=False):
    resumo = AGY / 'conversation_summaries.db'
    if not resumo.exists() and not AGY.exists() and not explicito:
        return
    uri = resumo.as_uri() + '?mode=ro'
    try:
        with closing(sqlite3.connect(uri, uri=True)) as conexao:
            consultas = conexao.execute('select conversation_id,workspace_uris from conversation_summaries').fetchall()
    except sqlite3.Error:
        avisar('antigravity_indisponivel')
        return
    for codigo, bruto in consultas:
        if not isinstance(codigo, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,170}', codigo):
            avisar('antigravity_projeto_ilegivel')
            continue
        try:
            transcript = AGY / 'brain' / codigo / '.system_generated/logs/transcript_full.jsonl'
            banco = AGY / 'conversations' / f'{codigo}.db'
            caminho = transcript if transcript.is_file() else banco
            yield Sessao('agy', caminho, codigo, diretorios_agy(bruto))
        except (TypeError, ValueError, RecursionError):
            avisar('antigravity_projeto_ilegivel')


def identidade(agente, arquivo):
    if agente == 'copilot':
        return arquivo.parent.name
    if agente == 'cursor' and arquivo.parent.name == 'subagents':
        return f'{arquivo.parents[1].name}.{arquivo.stem}'
    return arquivo.stem


def resolver_projetos(agente, arquivo):
    try:
        projeto = PROJETOS[agente](arquivo)
    except (OSError, KeyError, AttributeError, TypeError, ValueError):
        projeto = None
    if isinstance(projeto, str) and projeto:
        return (projeto,)
    avisar(f'{agente}_sem_projeto')
    return ()


def excluida(agente, codigo, filha, excluidas):
    if not excluidas:
        return False
    pai = codigo.partition('.')[0] if filha else codigo
    return bool({codigo, f'{agente}:{codigo}', pai, f'{agente}:{pai}'} & excluidas)


def disponiveis(agente, referencia, excluidas, explicito=False):
    if agente == 'agy':
        yield from fontes_agy(explicito)
        return
    for padrao in PADROES[agente]:
        for arquivo in PERFIL.glob(padrao):
            codigo = identidade(agente, arquivo)
            if referencia and referencia != f'{agente}:{codigo}':
                continue
            if not IDENTIFICADOR.fullmatch(codigo):
                continue
            filha = agente == 'cursor' and arquivo.parent.name == 'subagents'
            if excluida(agente, codigo, filha, excluidas):
                continue
            yield Sessao(agente, arquivo, codigo)


def validar_sessao(referencia):
    agente, _, codigo = referencia.partition(':')
    if agente not in LEITORES or not IDENTIFICADOR.fullmatch(codigo):
        raise ValueError('use agente:sessao')
    return agente


def fontes(opcoes, referencia=None):
    referencia = referencia or getattr(opcoes, 'sessao', None)
    solicitado = validar_sessao(referencia) if referencia else None
    explicito = bool(opcoes.agente or solicitado)
    excluidas = set(filter(None, os.environ.get('MEMORIA_EXCLUIR', '').split(',')))
    excluidas.update(opcoes.excluir or ())
    for agente in dict.fromkeys(opcoes.agente or LEITORES):
        if solicitado and solicitado != agente:
            continue
        for sessao in disponiveis(agente, referencia, excluidas, explicito):
            if referencia and referencia != sessao.ref:
                continue
            if excluida(agente, sessao.codigo, sessao.filha, excluidas):
                continue
            if sessao.pertence(opcoes.projeto):
                yield sessao
