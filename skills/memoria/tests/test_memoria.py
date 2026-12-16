import io
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stderr
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import memoria_fontes as fontes
from memoria_texto import TETO, TETO_ABRIR
from memoria_v3 import executar


def escrever(arquivo, eventos, ascii=False):
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    linhas = [json.dumps(evento, ensure_ascii=ascii) for evento in eventos]
    arquivo.write_bytes(('\r\n'.join(linhas) + '\r\n').encode())
    return arquivo


def copilot(perfil, nome, projeto, mensagens):
    arquivo = perfil / '.copilot/session-state' / nome / 'events.jsonl'
    inicio = {'type': 'session.start', 'data': {'context': {'cwd': str(projeto)}}}
    return escrever(arquivo, [inicio, *mensagens])


def fala(conteudo, tipo='user.message', dia='2026-01-02'):
    return {'type': tipo, 'timestamp': dia, 'data': {'content': conteudo}}


def acao(codigo, comando):
    return {'type': 'tool.execution_start', 'data': {
        'toolName': 'consultar', 'toolCallId': codigo, 'arguments': comando,
    }}


def resultado(codigo, resposta):
    return {'type': 'tool.execution_complete', 'data': {
        'toolCallId': codigo, 'success': True, 'result': {'content': resposta},
    }}


def cursor(perfil, nome, projeto, mensagens):
    chave = fontes.chave_cursor(str(projeto)).removeprefix('cursor@')
    arquivo = perfil / '.cursor/projects' / chave / 'agent-transcripts' / nome / f'{nome}.jsonl'
    return escrever(arquivo, mensagens)


def pedido(conteudo):
    texto = ('<user_info>injetado</user_info><timestamp>Tuesday, Dec 15, 2026, 3:16 PM (UTC-3)</timestamp>'
             f'<user_query>{conteudo}</user_query>')
    return {'role': 'user', 'message': {'content': [{'type': 'text', 'text': texto}]}}


def codex(perfil, projeto, conteudo):
    inicio = {'type': 'session_meta', 'payload': {'cwd': str(projeto)}}
    evento = {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'content': conteudo}}
    return escrever(perfil / '.codex/sessions/2026/conversa.jsonl', [inicio, evento], ascii=True)


def claude(perfil, projeto, conteudo):
    evento = {'type': 'user', 'cwd': str(projeto), 'message': {'content': conteudo}}
    return escrever(perfil / '.claude/projects/alpha/fala.jsonl', [evento])


def antigravity(perfil, projeto, conteudo):
    raiz = perfil / '.gemini/antigravity-cli'
    arquivo = raiz / 'brain/registro/.system_generated/logs/transcript_full.jsonl'
    escrever(arquivo, [{'type': 'USER_INPUT', 'content': conteudo, 'step_index': 8}])
    with closing(sqlite3.connect(raiz / 'conversation_summaries.db')) as banco:
        banco.execute('CREATE TABLE conversation_summaries(conversation_id,workspace_uris)')
        banco.execute('INSERT INTO conversation_summaries VALUES(?, ?)', ('registro', json.dumps([projeto.as_uri()])))
        banco.commit()
    return raiz


def banco_agy(raiz):
    (raiz / 'conversations').mkdir()
    with closing(sqlite3.connect(raiz / 'conversations/registro.db')) as banco:
        banco.execute('CREATE TABLE steps(idx,step_type,step_format,step_payload)')
        for numero, texto in [(8, b'banco'), (9, b'complemento')]:
            bruto = b'\x9a\x01' + bytes([len(texto) + 2, 18, len(texto)]) + texto
            banco.execute('INSERT INTO steps VALUES(?,14,0,?)', (numero, bruto))
        banco.commit()


class MemoriaTest(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.perfil = Path(area.name)
        self.projeto = self.perfil / 'cliente'
        self.outro = self.perfil / 'cliente-app'
        self.ativar(patch.object(fontes, 'PERFIL', self.perfil))
        self.ativar(patch.object(fontes, 'AGY', self.perfil / '.gemini/antigravity-cli'))
        self.ativar(patch.dict(os.environ, {'MEMORIA_PROJETO': '', 'MEMORIA_LOG': '', 'MEMORIA_EXCLUIR': ''}))

    def ativar(self, alteracao):
        alteracao.start()
        self.addCleanup(alteracao.stop)

    def consultar(self, *args):
        return executar(list(args))

    def salvar(self, nome, *eventos):
        return copilot(self.perfil, nome, self.projeto, eventos)

    def test_cinco_fontes_e_filtro_de_agente(self):
        self.salvar('itens', fala('Orbital'))
        cursor(self.perfil, 'chat', self.outro, [pedido('Orbital')])
        codex(self.perfil, self.outro, 'Orbital')
        claude(self.perfil, self.outro, 'Orbital')
        antigravity(self.perfil, self.projeto, 'Orbital')
        saida = self.consultar('buscar', '--papel', 'usuario', 'orbital')
        self.assertIn('conversas=5', saida)
        for nome in ('claude', 'codex', 'agy', 'copilot', 'cursor'):
            self.assertIn(f'[{nome}:', saida)
            filtro = self.consultar('--agente', nome, 'buscar', 'orbital')
            self.assertIn('conversas=1', filtro)
            self.assertIn(f'[{nome}:', filtro)

    def test_siglas_exigem_palavra_inteira_e_caixa(self):
        for nome, texto in [('real', 'BA indicou NA.'), ('barra', 'BA indicou N/A'),
                            ('parte', 'backstage na etapa'), ('minuscula', 'BA na tela')]:
            self.salvar(nome, fala(texto))
        saida = self.consultar('buscar', 'BA', 'NA')
        self.assertIn('conversas=1', saida)
        self.assertIn('copilot:real:2', saida)
        self.assertIn('copilot:barra:2', self.consultar('buscar', 'N/A'))
        self.assertIn('conversas=0', self.consultar('buscar', 'BA', 'backstage'))

    def test_termos_em_mensagens_diferentes_do_mesmo_projeto(self):
        self.salvar('uma', fala('cadastro BA'))
        self.salvar('duas', fala('NA no Backstage'))
        self.salvar('correta', fala('cadastro BA'), fala('está NA no Backstage'))
        self.salvar('ruido', fala('texto ' * 200 + 'BA'), fala('NA no Backstage ' * 80))
        saida = self.consultar('buscar', '--papel', 'usuario', '--na-sessao', 'BA', 'NA', 'backstage')
        self.assertIn('conversas=2', saida)
        self.assertLess(saida.index('copilot:correta:'), saida.index('copilot:ruido:'))
        self.assertIn('[:2 usuario', saida)
        self.assertIn('conversas=0', self.consultar('buscar', 'BA', 'NA', 'backstage'))

    def test_frase_acentos_fragmento_e_alternativas(self):
        self.salvar('app', fala('Aplicação de negócios'))
        self.salvar('nao', fala('aplicação de outros negócios'))
        codex(self.perfil, self.projeto, 'aplicação de negócios')
        self.assertIn('conversas=2', self.consultar('buscar', 'aplicacao de negocios'))
        self.assertIn('conversas=1', self.consultar('buscar', '--exato', 'Aplicação de negócios'))
        self.assertIn('conversas=0', self.consultar('buscar', 'negoc'))
        self.assertIn('conversas=3', self.consultar('buscar', '--parcial', 'negoc'))
        self.assertIn('conversas=3', self.consultar('buscar', '--qualquer', 'outros', 'aplicacao de negocios'))

    def test_escopo_nao_amplia_e_exclusao_tambem_protege_abrir(self):
        self.salvar('local', fala('lince'))
        cursor(self.perfil, 'fora', self.outro, [pedido('lince')])
        os.environ['MEMORIA_PROJETO'] = str(self.projeto)
        self.assertNotIn('cursor:fora', self.consultar('buscar', 'lince'))
        self.assertIn('nao encontrada', self.consultar('abrir', 'cursor:fora:1'))
        ambos = self.consultar('--projeto', str(self.projeto), '--projeto', str(self.outro), 'buscar', 'lince')
        self.assertIn('conversas=2', ambos)
        os.environ['MEMORIA_EXCLUIR'] = 'local'
        self.assertIn('sessoes=0', self.consultar('buscar', 'lince'))
        self.assertIn('nao encontrada', self.consultar('abrir', 'copilot:local:2'))

    def test_cursor_separa_pedido_metadados_e_subagente(self):
        pai = cursor(self.perfil, 'raiz', self.projeto, [pedido('lembrar coral')])
        escrever(pai.parent / 'subagents/filho.jsonl', [pedido('nunca pegar coral')])
        self.assertIn('conversas=0', self.consultar('buscar', 'injetado'))
        saida = self.consultar('buscar', '--papel', 'usuario', 'coral')
        self.assertIn('cursor:raiz:1 usuario 2026-12-15T18:16Z', saida)
        self.assertIn('18:16Z cliente]', saida)
        self.assertIn('conversas=1', saida)
        self.assertNotIn('coral', self.consultar('restricoes'))
        self.assertIn('conversas=0', self.consultar('--excluir', 'cursor:raiz', 'buscar', 'coral'))
        self.assertIn('agente', self.consultar('abrir', 'cursor:raiz.filho:1'))

    def test_restricoes_nao_contam_como_achados(self):
        self.salvar('antes', fala('nunca publicar'), fala('revogo a regra anterior'))
        self.assertIn('conversas=0', self.consultar('buscar', 'indisponibilidade'))
        restricoes = self.consultar('restricoes')
        self.assertIn('possiveis-restricoes=2', restricoes)
        self.assertLess(restricoes.index('revogo'), restricoes.index('nunca'))
        self.assertNotIn('revogo', self.consultar('buscar', 'publicar'))

    def test_nao_confunde_resultados_do_leitor_com_evidencia(self):
        self.salvar('eco', acao('a', 'memoria_v3.py buscar miragem'),
                    resultado('a', 'MEMORIA escopo=global miragem'), fala('resposta', 'assistant.message'))
        self.assertIn('conversas=0', self.consultar('buscar', 'miragem'))
        self.assertIn('resposta', self.consultar('buscar', '--papel', 'agente', 'resposta'))

    def test_contexto_resgata_resultado_pelo_mesmo_id(self):
        self.salvar('prova', acao('primaria', 'consultar projeto'), acao('outra', 'listar'),
                    resultado('outra', 'ok'), fala('aguarde'), resultado('primaria', 'confirmado'))
        saida = self.consultar('contexto', 'copilot:prova:2')
        self.assertIn('id=primaria erro=False confirmado', saida)
        self.assertLess(saida.index('[:2 comando'), saida.index('[:6 resultado'))
        self.assertIn('consultar projeto', self.consultar('contexto', 'copilot:prova:6'))
        self.assertIn('achados=1', self.consultar('buscar', '--sessao', 'copilot:prova', 'confirmado'))

    def test_previa_e_chamada_sem_resultado_permanecem_distintas(self):
        previa = [
            {'type': 'tool_use', 'name': 'validar', 'id': 'previa'},
            {'type': 'tool_result', 'tool_use_id': 'previa', 'content': 'prévia válida'},
        ]
        publicar = [{'type': 'tool_use', 'name': 'publicar', 'id': 'entrega'}]
        cursor(self.perfil, 'relatorio', self.projeto, [
            pedido('A publicação foi feita?'),
            {'role': 'assistant', 'message': {'content': previa}},
            {'role': 'assistant', 'message': {'content': publicar}},
        ])
        contexto = self.consultar('contexto', 'cursor:relatorio:1')
        self.assertIn('[:2 resultado s/data] id=previa', contexto)
        self.assertIn('[:3 comando s/data] publicar id=entrega', contexto)
        self.assertNotIn('[:3 resultado', contexto)

    def test_sessao_identificada_uma_vez_e_com_desfecho_primeiro(self):
        self.salvar('cadastro', resultado('anterior', 'Código vazio'), resultado('atual', 'Código preenchido'))
        saida = self.consultar('buscar', '--sessao', 'copilot:cadastro', '--papel', 'resultado', 'Código')
        self.assertEqual(saida.count('copilot:cadastro'), 1)
        self.assertIn('achados=2', saida)
        self.assertLess(saida.index('preenchido'), saida.index('vazio'))

    def test_paginacao_deterministica_com_limite_em_bytes(self):
        for numero in range(16):
            self.salvar(f'chat{numero}', fala('amostra ' + 'ação ' * 50))
        encontrados = []
        for numero in range(1, 17):
            pagina = self.consultar('buscar', '--pagina', str(numero), 'amostra')
            self.assertLessEqual(len(pagina.encode()), TETO)
            encontrados.extend(re.findall(r'copilot:(chat\d+):2', pagina))
            if 'continua:' not in pagina:
                break
        self.assertEqual(16, len(encontrados))
        self.assertEqual(16, len(set(encontrados)))

    def test_abrir_reconstroi_utf8_sem_expor_valor_protegido(self):
        original = 'á😊' * 490 + ' senha=textoExemplo ' + 'á' * 320
        self.salvar('longo', fala(original))
        pagina = self.consultar('abrir', 'copilot:longo:2')
        self.assertLessEqual(len(pagina.encode()), TETO_ABRIR)
        inicio = re.search(r'continua: abrir copilot:longo:2 (\d+)', pagina)[1]
        resto = self.consultar('abrir', 'copilot:longo:2', inicio)
        self.assertNotIn('textoExemplo', pagina + resto)
        self.assertIn('[SEGREDO]', pagina + resto)
        self.assertEqual((pagina + resto).count('😊'), 490)
        self.assertIn('conversas=0', self.consultar('buscar', 'textoExemplo'))
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.consultar('abrir', 'copilot:longo:2', '11')

    def test_sem_log_automatico_e_metricas_sem_conteudo(self):
        destino = self.perfil / 'metricas.jsonl'
        os.environ['MEMORIA_LOG'] = str(destino)
        self.salvar('prova', fala('assunto confidencial'))
        self.consultar('buscar', 'assunto')
        self.assertFalse(destino.exists())
        self.consultar('--registrar', 'buscar', 'assunto')
        self.assertEqual(set(json.loads(destino.read_text('utf-8'))), {'bytes', 'comando', 'ms'})

    def test_recentes_antes_e_revisao(self):
        self.salvar('nova', fala('início'), fala('revogo a decisão'), fala('último'))
        self.salvar('antiga', fala('primeira', dia='2025-01-01'))
        self.assertIn('revisao?', self.consultar('recentes'))
        antigas = self.consultar('recentes', '--antes', 'copilot:nova')
        self.assertNotIn('último', antigas)
        self.assertIn('primeira', antigas)
        self.assertIn('copilot', self.consultar('projetos', 'cliente'))

    def test_ambas_as_representacoes_antigravity(self):
        raiz = antigravity(self.perfil, self.projeto, '<USER_REQUEST>versão curta</USER_REQUEST>')
        banco_agy(raiz)
        self.assertIn('consultar_banco=agy:registro:db8', self.consultar('abrir', 'agy:registro:1'))
        self.assertIn('[usuario] banco', self.consultar('abrir', 'agy:registro:db8'))
        self.assertIn('agy:registro:bd9', self.consultar('buscar', 'complemento'))
        self.assertIn('[usuario] complemento', self.consultar('abrir', 'agy:registro:bd9'))

    def test_json_parcial_e_papeis_ocultos(self):
        arquivo = self.salvar('apenas', fala('parte visível'), fala('<system_reminder>ignorado'))
        with arquivo.open('ab') as fluxo:
            fluxo.write(b'{"type":')
        self.assertIn('registro_final_parcial', self.consultar('buscar', 'visível'))
        self.assertIn('conversas=0', self.consultar('buscar', 'ignorado'))
        self.salvar('extra', fala('outra conversa'))
        self.salvar('outra', fala('mais uma'))
        self.assertIn('registro_final_parcial', self.consultar('buscar', 'visível'))

    def test_cursor_filtra_catalogos_notificacao_e_le_varios_pedidos(self):
        notificacao = ('<system_notification>ok</system_notification>'
                       '<user_query>Briefly inform the user about the task result and perform any follow-up actions (if needed).</user_query>')
        multiplo = ('<timestamp>Tuesday, Dec 15, 2026, 3:16 PM (UTC)</timestamp>'
                    '<user_query>primeiro pedido</user_query><user_query>segundo pedido</user_query>')
        misto = [{'type': 'text', 'text': None}, {'type': 'tool_use', 'name': 'checar', 'id': 'op1', 'input': {}}]
        cursor(self.perfil, 'limpo', self.projeto, [
            {'role': 'user', 'message': {'content': '<available_subagent_types>nunca executar</available_subagent_types>'}},
            {'role': 'user', 'message': {'content': '<dynamic_tools>proibido rodar</dynamic_tools>'}},
            {'role': 'user', 'message': {'content': notificacao}},
            {'role': 'user', 'message': {'content': multiplo}},
            {'role': 'assistant', 'message': {'content': misto}},
        ])
        self.assertIn('conversas=0', self.consultar('buscar', 'executar'))
        self.assertIn('conversas=0', self.consultar('buscar', 'Briefly'))
        self.assertNotIn('executar', self.consultar('restricoes'))
        saida = self.consultar('buscar', '--papel', 'usuario', 'segundo')
        self.assertIn('cursor:limpo:4 usuario 2026-12-15T15:16Z', saida)
        self.assertIn('checar', self.consultar('buscar', '--papel', 'comando', 'checar'))

    def test_mascaramento_camelcase_yaml_e_chave_comum(self):
        texto = ('clientSecret=segUm accessToken="segDois" apiKey=segTres dbPassword=segQuatro '
                 '{"Authorization": "Bearer segCinco"} "key": "u_codigo" projectKey="meuapp"\n'
                 'prd-token:\n  - itemVisivel')
        self.salvar('seg', fala(texto))
        aberto = self.consultar('abrir', 'copilot:seg:2')
        for vazado in ('segUm', 'segDois', 'segTres', 'segQuatro', 'segCinco'):
            self.assertNotIn(vazado, aberto)
            self.assertIn('conversas=0', self.consultar('buscar', vazado))
        self.assertIn('clientSecret=[SEGREDO]', aberto)
        self.assertIn('"Authorization": "Bearer [SEGREDO]"', aberto)
        self.assertIn('trechos_mascarados=5', aberto)
        self.assertIn('prd-token:\n  - itemVisivel', aberto)
        self.assertIn('conversas=1', self.consultar('buscar', 'u_codigo'))
        self.assertIn('conversas=1', self.consultar('buscar', 'meuapp'))
        self.assertIn('conversas=1', self.consultar('buscar', 'itemVisivel'))
        self.assertIn('conversas=1', self.consultar('buscar', 'clientSecret'))

    def test_siglas_duas_vs_tres_letras(self):
        self.salvar('baixa', fala('erro na api ao abrir gmud'))
        self.salvar('alta', fala('erro NA API ao abrir GMUD'))
        self.assertIn('conversas=2', self.consultar('buscar', 'API', 'GMUD'))
        self.assertIn('conversas=1', self.consultar('buscar', '--exato', 'API', 'GMUD'))
        self.assertIn('conversas=1', self.consultar('buscar', 'NA'))

    def test_sessao_sem_termo_copilot_nulo_e_limites(self):
        sem_nome = {'type': 'tool.execution_start', 'data': {'toolName': None, 'toolCallId': 'x1', 'arguments': 'ping'}}
        self.salvar('ops', sem_nome, fala('meio'), fala('outro'), fala('terceiro'), resultado('x1', 'pong'))
        lista = self.consultar('buscar', '--sessao', 'copilot:ops', '--papel', 'resultado')
        self.assertIn('achados=1', lista)
        self.assertIn('pong', lista)
        ctx = self.consultar('contexto', 'copilot:ops:2')
        self.assertIn('id=x1 erro=False pong', ctx)
        muitos = [{'type': 'text', 'text': f'bloco {i} ' + 'texto ' * 50} for i in range(8)]
        cursor(self.perfil, 'cheio', self.projeto, [{'role': 'assistant', 'message': {'content': muitos}}])
        self.assertIn('omitidos; use abrir cursor:cheio:1', self.consultar('contexto', 'cursor:cheio:1'))
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.consultar('buscar')
        with patch('memoria_consulta.TETO_ABRIR', 40), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.consultar('abrir', 'copilot:ops:2')

    def test_antigravity_silencioso_e_projetos_unificados(self):
        self.salvar('cop', fala('estrela'))
        cursor(self.perfil, 'cur', self.projeto, [pedido('estrela')])
        busca = self.consultar('buscar', 'estrela')
        self.assertNotIn('antigravity_indisponivel', busca)
        self.assertIn('antigravity_indisponivel', self.consultar('--agente', 'agy', 'buscar', 'estrela'))
        lista = self.consultar('projetos', 'cliente')
        self.assertIn('MEMORIA projetos=1', lista)
        self.assertIn('agentes=copilot,cursor', lista)
        slug = fontes.chave_cursor(str(self.projeto))
        self.assertIn('conversas=2', self.consultar('--projeto', slug, 'buscar', 'estrela'))

    def test_recentes_parada_antecipada_com_mtimes_distintos(self):
        for dia in range(1, 13):
            arquivo = self.salvar(f'dia{dia:02d}', fala(f'assunto {dia:02d} ' + 'texto ' * 20, dia=f'2026-01-{dia:02d}T12:00:00Z'))
            ts = 1767268800 + dia * 86400
            os.utime(arquivo, (ts, ts))
        primeira = self.consultar('recentes')
        self.assertIn('copilot:dia12', primeira)
        self.assertIn('continua: recentes --antes ', primeira)
        marcador = re.search(r'continua: recentes --antes (\S+)', primeira)[1]
        segunda = self.consultar('recentes', '--antes', marcador)
        self.assertNotIn('copilot:dia12', segunda)
        self.assertIn('copilot:dia', segunda)

    @unittest.skipUnless(shutil.which('rg'), 'atalho nativo indisponível')
    def test_filtro_nativo_e_python_produzem_o_mesmo_resultado(self):
        self.salvar('primeira', fala('Relatório BA em análise'), fala('NA'), fala('O café está aqui'))
        self.salvar('segunda', fala('NA catálogo de códigos'), fala('cafe\u0301 e ca\u0301fe'))
        cursor(self.perfil, 'terceira', self.outro, [pedido('BA análise N/A')])
        codex(self.perfil, self.projeto, 'Revisão de cálculo BA\nNA\ncafé')
        for termos in [('BA',), ('NA',), ('--na-sessao', 'BA', 'NA'), ('--na-sessao', 'analise', 'cafe'),
                       ('--papel', 'usuario', 'analise'), ('analise',), ('calculo',),
                       ('cafe',), ('--parcial', 'codi'), ('--papel', 'usuario', 'NA'),
                       ('--exato', 'Relatório'), ('--exato', 'N/A'), ('--qualquer', 'cálculo', 'códigos'), ('N/A',)]:
            with self.subTest(termos=termos):
                acelerada = self.consultar('buscar', *termos)
                with patch('memoria_filtro.shutil.which', return_value=None):
                    simples = self.consultar('buscar', *termos)
                self.assertEqual(simples, acelerada)


if __name__ == '__main__':
    unittest.main()
