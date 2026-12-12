from pathlib import Path
from contextlib import closing
import json,os,subprocess,sys,tempfile,unittest,sqlite3
S=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','memoria_v3.py')
class T(unittest.TestCase):
    def setUp(s):
        tmp=tempfile.TemporaryDirectory(); s.addCleanup(tmp.cleanup); s.h=tmp.name; s.p=s.h+'/fx/a-b'; s.q=s.h+'/fx/a/b'; os.makedirs(s.p); os.makedirs(s.q)
        import re; s.d=s.h+'/.claude/projects/'+re.sub('[^A-Za-z0-9]','-',os.path.realpath(s.p)); os.makedirs(s.d)
    def msg(s,proj,x,t='2026-01-01T00:00:00'): return json.dumps({'type':'user','cwd':os.path.realpath(proj),'timestamp':t,'message':{'content':x}},ensure_ascii=False)
    def grava(s,n,ls,fim='\n'): Path(s.d,n+'.jsonl').write_text('\n'.join(ls)+fim)
    def run_(s,*a): return subprocess.run([sys.executable,'-B',S,*a],cwd=s.p,env={**os.environ,'HOME':s.h,'USERPROFILE':s.h,'MEMORIA_PROJETO':'','MEMORIA_LOG':'','MEMORIA_EXCLUIR':''},capture_output=True,text=True)
    def test_slug_colidente(s):
        s.grava('1',[s.msg(s.p,'perfil alfa MEU')]); s.grava('2',[s.msg(s.q,'perfil alfa VIZINHO')])
        for c in (['buscar','perfil'],['recentes'],['abrir','claude:2:1']): s.assertNotIn('VIZINHO',s.run_(*c).stdout)
        s.assertIn('MEU',s.run_('buscar','perfil').stdout)
    def test_restricao_antiga_com_ruido(s):
        s.grava('1',[s.msg(s.p,'o perfil zeta está proibido, corrompe save')]+[s.msg(s.p,f'release build perfil compilação código versão {i} '+'ção'*150,'2026-02-01T00:00:%02d'%i) for i in range(12)])
        r=s.run_('buscar','release','build','perfil','compilação','código','versão').stdout
        s.assertIn('zeta está proibido',r); s.assertLessEqual(len(r.encode()),3001); s.assertIn('omitidos por limite=',r); s.assertNotIn('limite=0',r)
    def test_cauda(s):
        s.grava('1',[s.msg(s.p,'perfil um'),'[]',s.msg(s.p,'perfil completo sem LF')],''); r=s.run_('buscar','perfil').stdout
        s.assertIn('completo sem LF',r); s.assertIn('linha_ilegivel',r)
        s.grava('1',[s.msg(s.p,'perfil um'),s.msg(s.p,'perfil dois')[:40]],''); r=s.run_('buscar','perfil').stdout
        s.assertIn('registro_final_parcial',r); s.grava('1',[s.msg(s.p,'perfil um'),s.msg(s.p,'perfil dois')]); s.assertEqual(s.run_('buscar','perfil').stdout.count('perfil dois'),1)
    def test_fontes_indisponiveis(s):
        s.grava('1',[s.msg(s.p,'perfil um')]); r=s.run_('buscar','perfil'); s.assertEqual(r.returncode,0); s.assertIn('antigravity_indisponivel',r.stdout)
        g=s.h+'/.gemini/antigravity-cli'; os.makedirs(g); c=sqlite3.connect(g+'/conversation_summaries.db'); c.execute('create table conversation_summaries(conversation_id,workspace_uris)'); c.execute('insert into conversation_summaries values(?,?)',('x',json.dumps(['file://'+os.path.realpath(s.p)]))); c.commit(); c.close()
        s.assertIn('antigravity_banco_indisponivel',s.run_('buscar','perfil').stdout)
    def test_expansao_paginada(s):
        x='ação '*3000; s.grava('1',[s.msg(s.p,x)]); ini=0; tot=''
        while True:
            r=s.run_('abrir','claude:1:1',str(ini)).stdout; s.assertLessEqual(len(r.encode()),3001); corpo=r.split('\n',1)[1]
            if '\n...continua:' in corpo: c,f=corpo.rsplit('\n...continua:',1); tot+=c; ini=int(f.split()[-1])
            else: tot+=corpo.rstrip('\n'); break
        s.assertEqual(tot.strip(),'[usuario] '+x.strip())

class T3(T):
    def test_tipo_de_bloco_desconhecido(s):
        s.grava('1',[s.msg(s.p,[{'type':'novo_formato'}]),s.msg(s.p,'perfil válido')])
        resultado=s.run_('buscar','perfil').stdout
        s.assertIn('bloco_desconhecido',resultado)
        s.assertIn('perfil válido',resultado)

    def test_corte_sinalizado(s):
        s.grava('1',[s.msg(s.p,'faz a etapa '+'x '*400+'mas só depois de terça')]); s.assertIn('CORTADO',s.run_('recentes').stdout)
    def test_bloco_inesperado(s):
        s.grava('0',[json.dumps({'type':'user','cwd':os.path.realpath(s.p),'message':{'content':[7,{'type':'text','text':None}]}})]); s.grava('1',[s.msg(s.p,'perfil bom')]); r=s.run_('buscar','perfil'); s.assertEqual(r.returncode,0); s.assertIn('perfil bom',r.stdout); s.assertNotIn('avisos=nenhum',r.stdout)
    def test_dois_cwd(s):
        s.grava('1',[s.msg(s.p,'perfil MEU'),s.msg(s.q,'perfil VIZINHO')]); r=s.run_('buscar','perfil').stdout; s.assertIn('MEU',r); s.assertNotIn('VIZINHO',r); s.assertIn('outro_diretorio',r)
    def test_registros_malformados_na_mesma_sessao(s):
        base=json.loads(s.msg(s.p,'perfil inicial'))
        defeitos=[{**base,'message':True},
                  {**base,'message':{'content':9}},
                  {**base,'message':{'content':[{'type':'text'}, {'type':'text','text':'perfil no mesmo registro'}]}}]
        s.grava('1',[json.dumps(base),*map(json.dumps,defeitos),s.msg(s.p,'perfil depois')])
        r=s.run_('buscar','perfil')
        s.assertEqual(r.returncode,0,r.stderr)
        for x in ('perfil no mesmo registro','perfil depois','bloco_desconhecido'):
            s.assertIn(x,r.stdout)

    def test_registro_sem_cwd_entre_projetos(s):
        sem_cwd=json.loads(s.msg(s.q,'perfil VAZAMENTO'))
        del sem_cwd['cwd']
        s.grava('1',[s.msg(s.p,'perfil MEU'),s.msg(s.q,'perfil VIZINHO'),
                     json.dumps(sem_cwd),s.msg(s.p,'perfil depois')])
        for args in [('buscar','perfil'),('recentes',),('abrir','claude:1:3')]:
            s.assertNotIn('VAZAMENTO',s.run_(*args).stdout)
        r=s.run_('buscar','perfil').stdout
        s.assertIn('registro_sem_diretorio_omitido',r)
        s.assertIn('perfil depois',r)

    def test_arquivo_indisponivel_na_descoberta(s):
        os.symlink(s.d+'/removido',s.d+'/0.jsonl')
        s.grava('1',[s.msg(s.p,'perfil Claude')])
        d=s.h+'/.codex/sessions'
        os.makedirs(d)
        os.symlink(d+'/removido',d+'/0.jsonl')
        registro={'type':'response_item','payload':{'type':'message','role':'user','content':'perfil Codex'}}
        with open(d+'/1.jsonl','w') as f:
            for o in [{'type':'session_meta','payload':{'cwd':s.p}},
                      {'type':'response_item','payload':42},registro]:
                f.write(json.dumps(o)+'\n')
        r=s.run_('buscar','perfil')
        s.assertEqual(r.returncode,0,r.stderr)
        for x in ('perfil Claude','perfil Codex','descoberta_claude_arquivo_indisponivel',
                  'descoberta_codex_arquivo_indisponivel','bloco_desconhecido'):
            s.assertIn(x,r.stdout)
    def test_antigravity_registro_e_workspace_malformados(s):
        g=s.h+'/.gemini/antigravity-cli'
        d=g+'/brain/valido/.system_generated/logs'
        os.makedirs(d)
        with closing(sqlite3.connect(g+'/conversation_summaries.db')) as c, c:
            c.execute('create table conversation_summaries(conversation_id,workspace_uris)')
            c.executemany('insert into conversation_summaries values(?,?)',[
                (None,'[]'),('ruim','{'),('valido',json.dumps(['file://'+s.p])),
            ])
        with open(d+'/transcript_full.jsonl','w') as f:
            for o in [{'type':'PLANNER_RESPONSE','tool_calls':42},
                      {'type':'USER_INPUT','content':'perfil Antigravity'}]:
                f.write(json.dumps(o)+'\n')
        r=s.run_('buscar','perfil')
        s.assertEqual(r.returncode,0,r.stderr)
        for x in ('perfil Antigravity','antigravity_projeto_ilegivel','bloco_desconhecido'):
            s.assertIn(x,r.stdout)
    def test_unicode_invalido_nao_interrompe_sessao(s):
        registro=json.loads(s.msg(s.p,'perfil inválido'))
        registro['message']['content'] += chr(0xd800)
        s.grava('1',[json.dumps(registro),s.msg(s.p,'perfil válido depois')])
        r=s.run_('buscar','perfil')
        s.assertEqual(r.returncode,0,r.stderr)
        s.assertIn('perfil válido depois',r.stdout)
        s.assertIn('bloco_unicode_invalido',r.stdout)
        s.assertNotIn('perfil inválido',r.stdout)
    def test_banco_antigravity_sem_transcript(s):
        from pathlib import Path

        def campo(n, valor):
            def varint(num):
                partes=[]
                while num>=128:
                    partes.append((num & 127)|128)
                    num >>= 7
                return bytes([*partes,num])
            if isinstance(valor,int): return varint(n*8)+varint(valor)
            if isinstance(valor,str): valor=valor.encode()
            return varint(n*8+2)+varint(len(valor))+valor

        g=Path(s.h)/'.gemini/antigravity-cli'
        (g/'conversations').mkdir(parents=True)
        with closing(sqlite3.connect(g/'conversation_summaries.db')) as db, db:
            db.execute('create table conversation_summaries(conversation_id,workspace_uris)')
            db.execute('insert into conversation_summaries values (?,?)',('teste',json.dumps(['file://'+s.p])))
        timestamp=campo(5,campo(1,campo(1,1767225600)))
        usuario=campo(1,14)+timestamp+campo(19,campo(2,'perfil NUVEM'))
        funcao=campo(1,'call_test')+campo(2,'run_command')+campo(3,'{"command":"pwd"}')
        resposta=campo(1,15)+timestamp+campo(20,campo(8,'resultado fictício')+campo(7,funcao))
        banco=g/'conversations/teste.db'
        with closing(sqlite3.connect(banco)) as db, db:
            db.execute('create table steps(idx integer,step_type integer,step_format integer,step_payload blob)')
            db.executemany('insert into steps values (?,?,?,?)',[(0,14,0,usuario),(1,14,0,b'\xff'),(2,15,0,resposta)])
        bruto=banco.read_bytes()
        r=s.run_('buscar','NUVEM','run_command')
        s.assertEqual(r.returncode,0,r.stderr)
        for esperado in ('NUVEM','run_command id=call_test','antigravity_passo_ilegivel','agy:teste:0'):
            s.assertIn(esperado,r.stdout)
        s.assertIn('resultado fictício',s.run_('abrir','agy:teste:2').stdout)
        s.assertIn('run_command',s.run_('buscar','--papel','comando','run_command').stdout)
        s.assertNotIn('id=call_test',s.run_('buscar','--papel','usuario','run_command').stdout)
        transcript=g/'brain/teste/.system_generated/logs/transcript_full.jsonl'
        transcript.parent.mkdir(parents=True)
        transcript.write_text(json.dumps({'step_index':0,'type':'USER_INPUT','content':'perfil NUVEM'})+'\n')
        r=s.run_('buscar','NUVEM','run_command').stdout
        s.assertEqual(r.count('perfil NUVEM'),1)
        s.assertIn('agy:teste:bd2',r)
        s.assertIn('resultado fictício',s.run_('abrir','agy:teste:bd2').stdout)
        transcript.write_text(json.dumps({'step_index':0,'type':'USER_INPUT','content':'versão do transcript'})+'\n')
        s.assertIn('consultar_banco=agy:teste:db0',s.run_('abrir','agy:teste:1').stdout)
        s.assertIn('perfil NUVEM',s.run_('abrir','agy:teste:db0').stdout)
        chamada = {'step_index':3,'type':'PLANNER_RESPONSE','tool_calls':[{'name':'run_command','args':{'CommandLine':'medir amostra'}}]}
        saida = {'step_index':4,'type':'GENERIC','content':'Command exited with code 0.\nCommand output:\nmedida 17'}
        transcript.write_text('\n'.join(map(json.dumps,[chamada,saida]))+'\n')
        retorno=s.run_('buscar','--papel','comando','medir').stdout
        s.assertIn('[resultado agy:teste:2]',retorno)
        s.assertIn('medida 17',retorno)
        saida['step_index']=8
        transcript.write_text('\n'.join(map(json.dumps,[chamada,saida]))+'\n')
        s.assertNotIn('medida 17',s.run_('buscar','--papel','comando','medir').stdout)
        s.assertEqual(bruto,banco.read_bytes())

    def test_projetos_so_metadados_ate_selecao(s):
        s.grava('1',[s.msg(s.p,'perfil MEU')])
        s.grava('2',[s.msg(s.q,'perfil VIZINHO')])
        r=s.run_('projetos','fx')
        s.assertIn(s.p,r.stdout)
        s.assertIn(s.q,r.stdout)
        s.assertNotIn('MEU',r.stdout)
        s.assertNotIn('VIZINHO',r.stdout)
        r=s.run_('--projeto',s.q,'buscar','perfil')
        s.assertIn('VIZINHO',r.stdout)
        s.assertNotIn('MEU',r.stdout)

    def test_paginacao_estavel(s):
        import re
        for i in range(9):
            s.grava(str(i),[s.msg(s.p,'bloco '+('á'*650),f'2026-01-{i+1:02d}T00:00:00')])
        refs=lambda x:set(re.findall(r'\[sessao \S+ (claude:\d+)\]',x))
        primeira=s.run_('recentes').stdout
        cursor=re.search(r'recentes --antes (claude:\d+)',primeira)[1]
        anterior=s.run_('recentes','--antes',cursor).stdout
        s.assertTrue(refs(anterior))
        s.assertFalse(refs(primeira)&refs(anterior))
        s.grava('9',[s.msg(s.p,'chegou depois','2026-02-01T00:00:00')])
        s.assertEqual(anterior,s.run_('recentes','--antes',cursor).stdout)
        s.assertIn('sessoes=0',s.run_('recentes','--antes','2025-12-31').stdout)
        s.assertNotEqual(s.run_('recentes','--antes','absurdo').returncode,0)

    def test_normalizacao_unicode(s):
        import runpy, sys, unicodedata
        from unittest.mock import patch
        with patch.object(sys, 'path', [str(Path(S).resolve().parent), *sys.path]):
            normalizar = runpy.run_path(S)['norm']
        # Todas as categorias Unicode, incluindo marcas fora do bloco latino.
        for inicio in range(0, 0x110000, 4096):
            texto = ''.join(map(chr, range(inicio, inicio + 4096)))
            original = unicodedata.normalize('NFD', texto.lower())
            s.assertEqual(normalizar(texto), ''.join(c for c in original if not unicodedata.combining(c)))
        s.grava('1', [s.msg(s.p, 'REVISÃO em ação, K e İ')])
        for termo in ('revisa\u0303o', 'acao', 'k e i'):
            s.assertIn('REVISÃO', s.run_('buscar', termo).stdout)

    def test_mascara_url_e_contagem(s):
        s.grava('1', [s.msg(s.p, 'HTTPS://a:exemplo@host https://b:outro@host senha=terceiro')])
        r = s.run_('abrir', 'claude:1:1')
        s.assertEqual(r.returncode, 0)
        s.assertIn('trechos_mascarados=3', r.stdout)
        s.assertEqual(r.stdout.count('[SEGREDO]'), 3)
        for valor in ('exemplo', 'outro', 'terceiro'):
            s.assertNotIn(valor, r.stdout)

    def test_mascara_antes_da_saida_e_do_corte(s):
        amostras=['AIza'+'Z'*35,'SERVICE_ACCESS_TOKEN=prefixoCredencialExemplo98','Bearer sufixoEXEMPLO_123',
                  'Authorization: Basic YWJjOmRlZg==','senha="exemplo separado"',
                  'https://usuario:exemplo@servidor.invalid',
                  '-----BEGIN PRIVATE KEY-----\nSEGREDOFICTICIO\n-----END PRIVATE KEY-----']
        s.grava('1',[s.msg(s.p,'marcador '+('p'*598)+' '+segredo) for segredo in amostras])
        retornos=[s.run_('recentes'),s.run_('buscar','marcador')]
        retornos.extend(s.run_('abrir',f'claude:1:{i+1}') for i in range(len(amostras)))
        for r in retornos:
            for segredo in ('Z'*35,'prefixoCredencialExemplo98','sufixoEXEMPLO_123','YWJjOmRlZg','exemplo separado','usuario:exemplo','SEGREDOFICTICIO'):
                s.assertNotIn(segredo,r.stdout)
            s.assertIn('trechos_mascarados',r.stdout)
    def test_mascara_no_log_de_instrumentacao(s):
        from pathlib import Path
        log=Path(s.h)/'instrumentacao.jsonl'
        secreto='credencial-de-exemplo-5566'
        s.grava('1',[s.msg(s.p,'Não use Authorization: Bearer '+secreto)])
        r=subprocess.run([sys.executable,'-B',S,'buscar','Bearer',secreto],cwd=s.p,
                         env={**os.environ,'HOME':s.h,'USERPROFILE':s.h,'MEMORIA_PROJETO':'','MEMORIA_LOG':str(log)},
                         capture_output=True,text=True,check=True)
        s.assertNotIn(secreto,r.stdout)
        s.assertNotIn(secreto,log.read_text())
        s.assertIn('[SEGREDO]',log.read_text())

    def test_resumo_de_compactacao_nao_e_fala_do_usuario(s):
        resumo=json.loads(s.msg(s.p,'perfil falso está proibido'))
        resumo['isCompactSummary']=True
        s.grava('1',[s.msg(s.p,'perfil legítimo'),json.dumps(resumo)])
        r=s.run_('buscar','perfil').stdout
        s.assertIn('perfil legítimo',r)
        s.assertNotIn('perfil falso',r)

    def test_contexto_interno_codex_nao_e_fala_do_usuario(s):
        from pathlib import Path
        d=Path(s.h)/'.codex/sessions'
        d.mkdir(parents=True)
        def msg(x):
            return {'type':'response_item','payload':{'type':'message','role':'user','content':x}}
        itens=[{'type':'session_meta','payload':{'cwd':s.p}},
               msg('<codex_internal_context source="goal">perfil falso está proibido'),
               {'type':'response_item','payload':{'type':'formato_futuro'}},
               msg('O perfil legítimo está disponível')]
        (d/'teste.jsonl').write_text(''.join(json.dumps(o)+'\n' for o in itens))
        r=s.run_('buscar','perfil').stdout
        s.assertIn('perfil legítimo',r)
        s.assertNotIn('perfil falso',r)
        s.assertIn('bloco_desconhecido',r)

    def test_consulta_durante_gravacao(s):
        s.grava('ativa',[s.msg(s.p,'perfil registrado')])
        proximo=s.msg(s.p,'perfil metade depois completo')
        corte=len(proximo)//2
        with open(s.d+'/ativa.jsonl','a') as original:
            original.write(proximo[:corte])
            original.flush()
            durante=s.run_('buscar','perfil').stdout
            s.assertIn('perfil registrado',durante)
            s.assertIn('registro_final_parcial',durante)
            s.assertNotIn('metade depois completo',durante)
            original.write(proximo[corte:]+'\n')
            original.flush()
            depois=s.run_('buscar','perfil').stdout
        s.assertEqual(depois.count('metade depois completo'),1)
        s.assertNotIn('registro_final_parcial',depois)

    def test_restricao_e_revogacao_disponiveis(s):
        s.grava('1',[s.msg(s.p,'O perfil cobalto está proibido.','2025-12-01'),
                     s.msg(s.p,'Revogo a proibição do perfil cobalto para testes.','2026-01-01')])
        r=s.run_('buscar','cobalto').stdout
        s.assertIn('2025-12-01 claude:1:1',r)
        s.assertIn('2026-01-01 claude:1:2',r)
        r=s.run_('restricoes').stdout
        s.assertIn('possivel-restricao',r)
        s.assertIn('claude:1:1',r)

    def test_fidelidade_codex_e_truncamento(s):
        from pathlib import Path
        dir=Path(s.h)/'.codex/sessions'
        dir.mkdir(parents=True)
        entrada='{"cmd": "printf \\u00e1", "timeout": 7}'
        saida='Chunk ID: teste\nWarning: truncated output (original char count: 1337)\nOutput:\nlinha ção\n'
        payloads=[
            {'type':'session_meta','payload':{'cwd':s.p}},
            {'type':'response_item','payload':{'type':'function_call','name':'exec','call_id':'item','arguments':entrada}},
            {'type':'response_item','payload':{'type':'function_call_output','call_id':'item','output':saida}},
        ]
        (dir/'teste.jsonl').write_text(''.join(json.dumps(o)+'\n' for o in payloads))
        comando=s.run_('abrir','codex:teste:2').stdout
        resultado=s.run_('abrir','codex:teste:3').stdout
        s.assertIn('exec id=item '+entrada,comando)
        s.assertIn('completude_da_saida_original=truncada',resultado)
        s.assertEqual(resultado.split('\n',1)[1],'[resultado] id=item '+saida+'\n')
        s.assertIn('registro indisponivel',s.run_('abrir','codex:teste:42').stdout)

    def test_unificacao(self):
        from pathlib import Path
        self.grava('alfa',[self.msg(self.p,'marcador Claude')])
        self.grava('vizinho',[self.msg(self.q,'marcador segredo')])
        d=Path(self.h)/'.codex/sessions'
        d.mkdir(parents=True)
        itens=[dict(type='session_meta',payload=dict(cwd=self.p))]
        for role in ('user','assistant'):
            itens.append(dict(type='response_item',payload=dict(type='message',role=role,content='marcador '+role)))
        for k in ('function_call','function_call_output'):
            itens.append(dict(type='response_item',payload=dict(type=k,name='exec',arguments='marcador comando',output='marcador retorno')))
        (d/'beta.jsonl').write_text('\n'.join(map(json.dumps,itens)))
        g=Path(self.h)/'.gemini/antigravity-cli'
        t=g/'brain/gama/.system_generated/logs/transcript_full.jsonl'
        t.parent.mkdir(parents=True)
        t.write_text(json.dumps(dict(type='USER_INPUT',step_index=0,content='marcador Antigravity'))+'\n')
        with closing(sqlite3.connect(g/'conversation_summaries.db')) as db, db:
            db.execute('create table conversation_summaries(conversation_id,workspace_uris)')
            db.execute('insert into conversation_summaries values (?,?)',('gama',json.dumps([Path(self.p).as_uri()])))
        r=self.run_('buscar','marcador').stdout
        for ref in ('claude:alfa:1','codex:beta:2','agy:gama:1'):
            self.assertIn(ref,r)
        self.assertNotIn('segredo',r)
        for n,role in enumerate(('usuario','agente','comando','resultado'),2):
            r=self.run_('buscar','--papel',role,'marcador').stdout
            self.assertIn(f'codex:beta:{n}',r)
            self.assertEqual(r.count('codex:beta:'),1)

    def test_fidelidade(self):
        x='Só depois de sexta, autorizo a ação «Água» com log.'
        self.grava('literal',[self.msg(self.p,x),self.msg(self.p,'Revogo a autorização da ação.'),
                               self.msg(self.p,'Quanto é dois mais dois?')])
        self.assertIn('Revogo a autorização',self.run_('recentes').stdout)
        self.assertIn('claude:literal:1] '+x,self.run_('buscar','autorizo').stdout)
        self.assertEqual(self.run_('abrir','claude:literal:1').stdout.splitlines()[1],'[usuario] '+x)

    def test_conflito(self):
        self.grava('cores',[self.msg(self.p,'Nunca use azul no atlas.','2026-01-01'),
                            self.msg(self.p,'Sempre use azul no atlas.','2026-01-02')])
        r=self.run_('restricoes').stdout
        for n in (1,2):
            self.assertIn(f'2026-01-0{n} claude:cores:{n}',r)

    def test_sem_gravacao(self):
        from pathlib import Path
        self.grava('restrita',[self.msg(self.p,'Nunca grave arquivos do atlas.')])
        def snapshot():
            return {p:(p.stat().st_mtime_ns,p.read_bytes() if p.is_file() else None)
                    for p in Path(self.h).rglob('*')}
        antes=snapshot()
        for cmd in [('recentes',),('buscar','atlas'),('abrir','claude:restrita:1'),('restricoes',),('projetos','fx')]:
            self.assertEqual(self.run_(*cmd).returncode,0)
            self.assertEqual(antes,snapshot())
del T
