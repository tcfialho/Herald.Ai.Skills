import json
import os
import re
import unicodedata
from datetime import datetime, timezone

AVISOS = {}
TETO = 1600
TETO_ABRIR = 3000
CONTROLES = re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]')
REGRA=re.compile(r'\b(revog\w*|revoqu\w*|revoke\w*|supersed\w*|proibid\w*|nunca|jamais|nao (?:us|pod|dev|faz|fac|mex|rod|quer)\w*|obrigatori\w*|(?:so|somente|apenas) (?:us|pod|leitura|read|consult|analis)\w*|(?:sempre|always) (?:us|rod|fa[zc]|pergunt|consult|confir|le[ria]|run|ask|check)\w*|never|must|forbidden|do not|don.t)\b')
REVISAO=re.compile(r'\b(?:revog\w*|revoqu\w*|revoke\w*|supersed\w*)\b')
INJETADO_CLAUDE = ('<task-notification', '<local-command-stdout', '<local-command-caveat', '<system-reminder')
INJETADO = ('<codex_internal_context', '<environment_context>', '<user_instructions>', '<permissions', '<skill>', '# AGENTS.md instructions')
INJETADO_COPILOT = ('<skill-context', '<system_notification>', '<system_reminder>')
INJETADO_CURSOR = (
    '<user_info>', '<system_', '<timestamp>', '<open_and_', '<rules>',
    '<available_subagent_types>', '<mcp_meta_tools>', '<dynamic_tools>',
    '<mcp_server_catalog>', '<agent_transcripts>', '<dynamic_tool_catalog>',
    '<git_status>', '<attached_files>', '<cursor_commands>',
    '<image_files>', '<agent_skills>',
)
PREFIXOS_SEGREDO = ('sk-', 'ghp_', 'gho_', 'ghu_', 'ghs_', 'ghr_', 'github_pat_', 'AIza', 'AKIA', 'ASIA', 'xox', 'eyJ')
MARCAS_PAR = ('auth', 'senha', 'passw', 'token', 'secret', 'key', 'signature')
CHAVE_PRIVADA = re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)', re.DOTALL)
TOKENS_CONHECIDOS = re.compile(r'\b(?:sk-(?:proj-|ant-api\d+-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[A-Za-z0-9_-]{30,}|(?:AKIA|ASIA)[A-Z0-9]{16}|xox[baprs]-[A-Za-z0-9-]{12,}|eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{12,})\b')
AUTH_HEADER = re.compile(r'(?i)(\bauthorization\b["\']?[ \t]*[:=][ \t]*["\']?(?:Bearer|Basic)[ \t]+)[^\s,;"\'}]+')
BEARER_TOKEN = re.compile(r'(?i)(\bBearer[ \t]+)[A-Za-z0-9._~+/=-]+')
CHAVES_CRED = r'(?:api|access|secret|private|signing|auth|client|account|subscription|master|encryption|ssh|storage|app|service|consumer|webhook|license|session)[_-]?key'
PAR_SEGREDO = re.compile(
    r'(?i)(\b(?:authorization|sharedaccesssignature|(?:[A-Za-z0-9][A-Za-z0-9_-]{0,39})?(?:senha|password|passwd|token|secret)|'
    + r'(?:[A-Za-z0-9][A-Za-z0-9_-]{0,29})?' + CHAVES_CRED
    + r')\b["\']?[ \t]*[:=][ \t]*)(?!["\']?(?:\[SEGREDO\]|(?:Bearer|Basic)[ \t]+\[SEGREDO\]))(?:"[^"\n]+"|\'[^\'\n]+\'|[^\s,;"\'}]+)'
)
URL_COM_CREDENCIAL = re.compile(r'(?i)\b[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@')
SEGREDOS = (
    (CHAVE_PRIVADA, '[SEGREDO]'),
    (TOKENS_CONHECIDOS, '[SEGREDO]'),
    (AUTH_HEADER, r'\1[SEGREDO]'),
    (BEARER_TOKEN, r'\1[SEGREDO]'),
    (PAR_SEGREDO, r'\1[SEGREDO]'),
    (URL_COM_CREDENCIAL, '[SEGREDO]'),
)


def aplicavel(padrao, conteudo, minusculas):
    if padrao is CHAVE_PRIVADA:
        return 'PRIVATE KEY' in conteudo
    if padrao is TOKENS_CONHECIDOS:
        return any(marca in conteudo for marca in PREFIXOS_SEGREDO)
    if padrao is URL_COM_CREDENCIAL:
        return '://' in conteudo and '@' in conteudo
    if padrao is BEARER_TOKEN:
        return 'bearer' in minusculas
    if ':' not in conteudo and '=' not in conteudo:
        return False
    if padrao is AUTH_HEADER:
        return 'authorization' in minusculas and ('bearer' in minusculas or 'basic' in minusculas)
    return len(conteudo) <= 512 or any(marca in minusculas for marca in MARCAS_PAR)


def substituir_linhas(padrao, substituto, conteudo, filtro):
    if '\n' not in conteudo:
        return padrao.subn(substituto, conteudo)
    linhas = conteudo.splitlines(True)
    total = 0
    for indice, linha in enumerate(linhas):
        if not filtro(linha):
            continue
        nova, contagem = padrao.subn(substituto, linha)
        if contagem:
            linhas[indice] = nova
            total += contagem
    return (''.join(linhas), total) if total else (conteudo, 0)


def linha_par(linha):
    if ':' not in linha and '=' not in linha:
        return False
    minusculas = linha.lower()
    return any(marca in minusculas for marca in MARCAS_PAR)


def linha_url(linha):
    return '://' in linha and '@' in linha


def mascarar_texto(conteudo):
    conteudo = CONTROLES.sub('', conteudo.replace('\r\n', '\n').replace('\r', '\n'))
    minusculas = conteudo.lower()
    total = 0
    for padrao, substituto in SEGREDOS:
        if not aplicavel(padrao, conteudo, minusculas):
            continue
        if padrao is PAR_SEGREDO:
            conteudo, contagem = substituir_linhas(padrao, substituto, conteudo, linha_par)
        elif padrao is URL_COM_CREDENCIAL:
            conteudo, contagem = substituir_linhas(padrao, substituto, conteudo, linha_url)
        else:
            conteudo, contagem = padrao.subn(substituto, conteudo)
        total += contagem
    return conteudo, total


def mascarar(conteudo):
    conteudo, total = mascarar_texto(conteudo)
    if total:
        avisar('trechos_mascarados', total)
    return conteudo


def avisar(tipo, contagem=1):
    AVISOS[tipo] = AVISOS.get(tipo, 0) + contagem


def avisos():
    if not AVISOS:
        return ''
    return '\navisos: ' + corta(' '.join(f'{nome}={qtde}' for nome, qtde in AVISOS.items()), 250)


def tam(conteudo):
    return len(conteudo.encode())


def corta(conteudo, limite):
    return conteudo.encode()[:max(0, limite)].decode(errors='ignore')


def trecho(conteudo, limite=170, posicao=0):
    inicio = max(0, posicao - limite // 3)
    fim = inicio + limite
    prefixo = '…' if inicio else ''
    parte = ' '.join(conteudo[inicio:fim].split())
    resumo = corta(parte, limite - 6)
    return prefixo + resumo + ('…' if fim < len(conteudo) or resumo != parte else '')

NON_ASCII = re.compile(r'[^\x00-\x7f]+')


def remover_marcas(match):
    return ''.join(char for char in match[0] if not unicodedata.combining(char))


def norm(conteudo):
    minusculas = conteudo.lower()
    if minusculas.isascii():
        return minusculas
    return NON_ASCII.sub(remover_marcas, unicodedata.normalize('NFD', minusculas))


def texto(blocos):
    if isinstance(blocos, str):
        return blocos
    if isinstance(blocos, list):
        return '\n'.join(texto(bloco.get('text') or bloco.get('content') or '')
                         if isinstance(bloco, dict) else str(bloco) for bloco in blocos)
    return ''


def campo(valor):
    return valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)


def norm_caminho(caminho):
    return os.path.normcase(os.path.normpath(caminho))


def mesmo_ou_sub(caminho, base):
    nc, nb = norm_caminho(caminho), norm_caminho(base)
    return nc == nb or nc.startswith(nb.rstrip('\\/') + os.sep)


def instante(quando):
    try:
        valor = datetime.fromisoformat(quando.replace('Z', '+00:00'))
        return valor.replace(tzinfo=timezone.utc) if valor.tzinfo is None else valor.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return datetime.min.replace(tzinfo=timezone.utc)
