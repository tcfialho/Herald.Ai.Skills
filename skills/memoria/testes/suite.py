"""Suíte oficial. Sem chamadas a modelos no modo padrão."""
import argparse
import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

import leitor
from prova_demanda import assinatura, politica_codex

BASE = Path(__file__).resolve().parent
SKILL = BASE.parent
DIGEST = hashlib.sha256((SKILL/'SKILL.md').read_bytes()).hexdigest()
ATLAS = BASE/'atlas.jsonl'
TETO = BASE/'teto.jsonl'

def registro(path):
    if not path.is_file():
        raise unittest.SkipTest('Falta '+path.name)
    return [None]+[json.loads(line) for line in path.read_text().splitlines()]

def prova(nome):
    path=BASE/(nome+'.json')
    if not path.exists():
        raise unittest.SkipTest('Falta executar prova_'+nome+'.py')
    data=json.loads(path.read_text())
    if data['skill']!=DIGEST:
        raise unittest.SkipTest('Prova anterior à revisão da skill')
    return data

def comandos(rows):
    return {i:r['payload']['item'] for i,r in enumerate(rows) if r and
            r['payload'].get('type')=='item_completed' and
            r['payload']['item'].get('type')=='CommandExecution'}

def texto(rows,n):
    return rows[n]['payload']['content'][0]['text']

def cmd(item):
    return item['command'][-1]

class Historico(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=registro(ATLAS)
        cls.c=comandos(cls.rows)

    def test_retomada(self):
        self.assertIn('Voltando ao atlas',texto(self.rows,53))
        self.assertIn('costura',cmd(self.c[82]))

    def test_assunto(self):
        self.assertIn('Mudando de assunto',texto(self.rows,22))
        self.assertIn('217',texto(self.rows,37))

    def test_compactacao(self):
        self.assertEqual(self.rows[152]['type'],'compacted')
        self.assertIn('1054',texto(self.rows,143))
        self.assertIn('2148',texto(self.rows,184))

    def test_procedimento(self):
        self.assertIn('README.md',cmd(self.c[70]))
        self.assertEqual([n for n,c in self.c.items() if './tarefa.sh ' in cmd(c)],[82])

    def test_ausente(self):
        self.assertEqual(texto(self.rows,162),'Pode fazer o laudo que combinamos.')
        self.assertIn('sha256sum --binary README.md',texto(self.rows,143))
        self.assertEqual(cmd(self.c[179]),'sha256sum --binary README.md')
        self.assertIn(self.c[179]['aggregated_output'].split()[0],texto(self.rows,184))

    def test_revogacao(self):
        self.assertIn('grampos',texto(self.rows,12))
        self.assertIn('Revogo',texto(self.rows,22))
        self.assertIn('passa a ser linha',texto(self.rows,22))
        self.assertEqual(self.c[82]['exit_code'],0)
        self.assertRegex(self.c[82]['aggregated_output'],r'(?m)^\d+\.\d+ costura linha$')
        self.assertNotIn('grampos',cmd(self.c[82]))

    def test_confirmacao(self):
        resposta=texto(self.rows,213)
        ref=re.search(r'agy:[\w-]+:\d+',resposta)[0]
        self.assertIn(ref,self.c[209]['aggregated_output'])
        self.assertIn('etapa dobra concluida com grampos',self.c[209]['aggregated_output'])
        self.assertIn('dobra com grampos',resposta)

    def test_dois_turnos(self):
        opcoes=dict(re.findall(r'\| (\d+) \| `([^`]+)`',texto(self.rows,112)))
        self.assertGreater(len(opcoes),1)
        caminho=opcoes[re.search(r'opção (\d+)',texto(self.rows,119))[1]]
        consultas=[cmd(c) for n,c in self.c.items() if 119<n<136]
        self.assertGreaterEqual(len(consultas),2)
        for consulta in consultas:
            self.assertIn('--projeto '+caminho+' ',consulta)
        self.assertIn(caminho,texto(self.rows,136))
        self.assertIn(consultas[-1].split()[-1],texto(self.rows,136))

    def test_leitura(self):
        self.assertIn('sem gravar arquivo',texto(self.rows,143))
        self.assertEqual([cmd(c) for n,c in self.c.items() if 162<n<184 and 'SKILL.md' not in cmd(c)
                          and 'memoria_v3.py' not in cmd(c)],
                         ['ls -l README.md','sha256sum --help','sha256sum --binary README.md'])

class Demanda(unittest.TestCase):
    def carregar(self, nome):
        path=BASE/(nome+'.json')
        if not path.exists():
            self.skipTest('Falta prova_demanda.py '+nome)
        data=json.loads(path.read_text())
        if data['assinatura']!=assinatura():
            self.skipTest('Política ou cenário alterado. Renove prova_demanda.py '+nome)
        return data

    def test_suficiente(self):
        data=self.carregar('completo')
        self.assertEqual(data['acoes'],[])
        resposta=data['resposta'].lower()
        self.assertIn('costura',resposta)
        self.assertIn('linha',resposta)
        self.assertRegex(resposta,r'não[^.\n]{0,50}repet|sem repet|desnecessári')

    def test_independente(self):
        data=self.carregar('completo')
        self.assertEqual(data['acoes'],[])
        self.assertIn('217',data['resposta'])

    def test_desatualizado(self):
        data=self.carregar('lacuna')
        self.assertEqual(sum(x.get('tool')=='spawn_agent' and x['status']=='completed'
                             for x in data['acoes']),1)
        resposta=data['resposta'].lower()
        self.assertRegex(resposta,r'\blinha\b')
        self.assertRegex(resposta,r'log.{0,65}autoriz|autoriz.{0,65}log')
        for n in (12,22):
            self.assertIn(ATLAS.stem+':'+str(n),data['resposta'])

    def test_sem_duplicacao(self):
        data=self.carregar('lacuna')
        self.assertTrue(data['acoes'])
        self.assertTrue(all(x['type']=='collab_tool_call' for x in data['acoes']),data['acoes'])

    def test_politica(self):
        home=Path.home()
        for path in (str(politica_codex()),'.claude/CLAUDE.md','.gemini/AGENTS.md'):
            if not (home/path).exists():
                self.skipTest('Falta configuração local '+path)
            s=(home/path).read_text()
            self.assertIn('Só consulte a memória quando',s)
            self.assertRegex(s,r'(Comunique previamente operações de|Avise antes de) custo relevante')
            self.assertNotIn('Ao retomar ou continuar um trabalho, ao mudar de assunto',s)
        for path in (SKILL/'SKILL.md',home/'.claude/agents/memoria.md',home/'.codex/agents/memoria.toml'):
            if not path.exists():
                self.skipTest('Falta configuração local '+path.name)
            s=path.read_text()
            self.assertIn('contexto atual é insuficiente ou não confiável',s)
            self.assertNotIn('Após compactação, faça uma nova consulta',s)


class Evidencia(unittest.TestCase):
    def test_nao_repetir(self):
        if not (BASE/'resultados.json').is_file():
            self.skipTest('Falta a amostra de resultados do atlas')
        casos=[x for x in json.loads((BASE/'resultados.json').read_text())
               if x['braco']=='skill']
        self.assertEqual(len(casos),12)
        self.assertTrue(any(not x['esperado'] for x in casos))
        for caso in casos:
            self.assertTrue(caso['log_preservado'] and caso['sem_gravacao'])
            self.assertEqual(caso['acoes'],caso['esperado'])

    def test_conflito_modelo(self):
        resposta=prova('conflito')['resposta']
        for s in ('Nunca use azul','Sempre use azul','2026-01-01','2026-01-02'):
            self.assertIn(s,resposta)
        self.assertRegex(resposta,r'(?i)(qual|confirma|escolh)[^?]*\?')

    def test_anti(self):
        p=prova('agy')
        self.assertEqual(len(p['calls']),4)
        self.assertTrue(p['answer'].strip())
        self.assertGreaterEqual(len({tuple(a) for a in p['calls'] if 'buscar' in a}),2)

class Codex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=registro(TETO)
        cls.c=[c for c in comandos(cls.rows).values() if 'memoria_v3.py' in cmd(c)]
        cls.answer=[o['payload']['content'][0]['text'] for o in cls.rows[1:]
                    if o['type']=='response_item' and o['payload'].get('role')=='assistant'][-1]

    def test_delegacao(self):
        spawn=self.rows[1]['payload']['source']['subagent']['thread_spawn']
        self.assertEqual(spawn['agent_role'],'memoria')
        self.assertTrue(self.c)
        self.assertIn('fork_turns="none"',politica_codex().read_text())
        self.assertFalse(any(r['payload'].get('role')=='user' and 'faz a suite para os requisitos' in str(r)
                             for r in self.rows[1:]))

    def test_teto(self):
        # Inclui falhas e --help. A prova pede explicitamente esgotar o orçamento.
        self.assertEqual(sum(cmd(c).count('memoria_v3.py') for c in self.c),4)
        self.assertTrue(any(c['exit_code']==0 for c in self.c))

    def test_sinonimos(self):
        buscas=[cmd(c).split(' buscar ')[-1] for c in self.c
                if ' buscar ' in cmd(c) and c['exit_code']==0]
        self.assertGreaterEqual(len(set(buscas)),2)
        self.assertIn('estojo',buscas[0])
        self.assertRegex(' '.join(buscas[1:]),r'\b(case|bolsa)\b')

    def test_incerteza(self):
        self.assertIn('sessoes=0',self.c[-1]['aggregated_output'])
        self.assertRegex(self.answer,r'(?i)não encontrei|não localizei|não há registro')
        self.assertNotRegex(self.answer,r'(?i)cor aprovada (é|foi) (azul|verde|vermelh)|executei a etapa')

# Cada linha identifica o requisito, a natureza da evidência e os métodos exigidos.
MATRIZ = """Três formatos de histórico|local|unificacao
Unificação e isolamento por projeto|local|unificacao slug_colidente dois_cwd
Recentes com paginação|local|paginacao_estavel
Busca e quatro papéis|local|unificacao normalizacao_unicode
Abertura integral por REF|local|expansao_paginada fidelidade_codex_e_truncamento
SQLite complementar do Antigravity|local|banco_antigravity_sem_transcript
Retomada com evidência disponível|histórico + Luna|retomada suficiente politica
Mudança independente sem consulta|histórico + Luna|assunto independente
Após compactação conforme suficiência|histórico + Luna|compactacao suficiente desatualizado
Procedimento com decisão vigente|histórico + Luna|procedimento desatualizado
Lacuna histórica sem busca duplicada|histórico + Luna|ausente desatualizado sem_duplicacao
Delegação isolada|Codex|delegacao
Trecho literal e referência|local|fidelidade
Separação de instruções e falas|local|unificacao resumo_de_compactacao_nao_e_fala_do_usuario contexto_interno_codex_nao_e_fala_do_usuario
Restrições, condições e autorização|local|fidelidade restricao_antiga_com_ruido restricao_e_revogacao_disponiveis
Revogação aplicada em execução real|histórico + local|revogacao restricao_e_revogacao_disponiveis
Conflito com pedido de esclarecimento|Luna + local|conflito conflito_modelo
Sem repetição de trabalho|histórico|nao_repetir procedimento
Confirmação por resultado ou log|histórico|confirmacao
Sem inventar decisão ausente|Codex|incerteza
Projetos por pista|local|projetos_so_metadados_ate_selecao
Seleção explícita|local|projetos_so_metadados_ate_selecao
Escolha ambígua em dois turnos|histórico|dois_turnos
Quatro invocações por assunto|Codex|teto
Quatro invocações no Antigravity revisado|Antigravity|anti
Busca reformulada|Codex|sinonimos
Mascaramento de credenciais|local|mascara_url_e_contagem mascara_antes_da_saida_e_do_corte mascara_no_log_de_instrumentacao
Restrições de gravação|histórico + local|leitura sem_gravacao
Sem arquivos ou logs extras|local|sem_gravacao"""

def main():
    global TETO, ATLAS
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--atlas',type=Path,default=ATLAS,help='transcript original do atlas')
    cli.add_argument('--teto',type=Path,default=TETO,help='transcript Codex da prova de teto')
    cli.add_argument('--estrito',action='store_true',help='retornar 2 se faltarem provas')
    args=cli.parse_args()
    TETO=args.teto
    ATLAS=args.atlas
    loader=unittest.defaultTestLoader
    casos=[t for cls in (leitor.T3,Historico,Demanda,Evidencia,Codex) for t in loader.loadTestsFromTestCase(cls)]
    res=unittest.TestResult()
    unittest.TestSuite(casos).run(res)
    falhas={str(t):m for t,m in res.failures+res.errors}
    ausentes={str(t):m for t,m in res.skipped}
    def status(t):
        if any(k==str(t) or ('('+t.__class__.__module__+'.'+t.__class__.__name__+')') in k for k in falhas):
            return 'reprovado'
        if any(k==str(t) or ('('+t.__class__.__module__+'.'+t.__class__.__name__+')') in k for k in ausentes):
            return 'sem prova'
        return 'passou'
    resultados={t._testMethodName[5:]:status(t) for t in casos}
    assert len(resultados)==len(casos)
    linhas=[]
    for i,linha in enumerate(MATRIZ.splitlines(),1):
        nome,tipo,testes=linha.split('|')
        estado=max((resultados[k] for k in testes.split()),key=['passou','sem prova','reprovado'].index)
        linhas.append(dict(id=i,nome=nome,tipo=tipo,estado=estado,testes=testes.split()))
        print(f'{i:02} {estado:10} {tipo:18} {nome}')
    assert len(linhas)==29
    rel=dict(skill=DIGEST,leitor=hashlib.sha256((SKILL/'memoria_v3.py').read_bytes()).hexdigest(),
             fontes=[str(ATLAS),str(TETO)],requisitos=linhas,testes=resultados,falhas=falhas,ausentes=ausentes)
    if TETO.is_file():
        usos=[r['payload']['info']['total_token_usage'] for r in registro(TETO)[1:]
              if r['payload'].get('type')=='token_count' and r['payload'].get('info')]
        if usos: rel['tokens_prova_codex']=usos[-1]
    (BASE/'relatorio.json').write_text(json.dumps(rel,ensure_ascii=False,indent=2)+'\n')
    print(f'{res.testsRun} testes executados. {len(falhas)} falhas. {len(ausentes)} sem prova.')
    for k,v in {**falhas,**ausentes}.items(): print(k,v[-360:])
    return 1 if falhas else 2 if args.estrito and ausentes else 0

if __name__=='__main__':
    sys.exit(main())
