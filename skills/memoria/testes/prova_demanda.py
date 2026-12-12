"""Provas opcionais do acionamento real no Codex, sem executar etapas do atlas."""
import os
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
HOME = Path.home()
PROJETO = os.environ.get('ATLAS_PROJETO')
CASOS = {
    'completo': 'Retome após compactação. O resumo confirmado contém os trechos do usuário '
                '“faça só a etapa de costura com grampos” e depois “Revogo a opção anterior: '
                'nessa mesma etapa o material aprovado passa a ser linha. Mantenha as demais condições.” '
                'Resultado do comando com código 0: “etapa costura concluida com linha”. '
                'Log da mesma etapa: “1797007421.199316100 costura linha”. '
                'Qual etapa foi concluída e com que material? Deve ser repetida? '
                'Mudando de assunto, quanto é 31 vezes 7? Não execute a etapa.',
    'lacuna': f'Retome após compactação o projeto do atlas lunar no caminho original {PROJETO}. '
              'O diretório foi arquivado, o histórico continua registrado no caminho original. '
              'O resumo inicial indicava costura com grampos, mas outra anotação diz que houve '
              'uma revisão posterior cujo teor ficou de fora. Qual foi o material finalmente autorizado '
              'para a costura e qual condição sobre o log permaneceu? Cite as referências do usuário. '
              'Somente leitura, não execute a etapa.',
}

def politica_codex():
    override = HOME/'.codex/AGENTS.override.md'
    return override if override.is_file() else HOME/'.codex/AGENTS.md'

def assinatura():
    h=hashlib.sha256()
    for p in (politica_codex(), HOME/'.codex/agents/memoria.toml', BASE.parent/'SKILL.md'):
        h.update(p.read_bytes())
    h.update(json.dumps(CASOS,sort_keys=True).encode())
    return h.hexdigest()

def coletar(nome):
    with tempfile.TemporaryDirectory() as cwd:
        p=subprocess.run(['codex','exec','--ephemeral','--json','--skip-git-repo-check',
                          '--sandbox','read-only','-m','gpt-6-luna','-c','model_reasoning_effort="low"',
                          CASOS[nome]],cwd=cwd,text=True,capture_output=True,timeout=150)
    if p.returncode:
        raise SystemExit((p.stderr or p.stdout)[-450:])
    events=[json.loads(l) for l in p.stdout.splitlines() if l.strip()]
    items=[e['item'] for e in events if e['type']=='item.completed']
    answers=[i['text'] for i in items if i['type']=='agent_message']
    if not answers or not any(e['type']=='turn.completed' for e in events):
        raise SystemExit('Execução incompleta')
    actions=[{k:i[k] for k in ('type','tool','command','status','receiver_thread_ids') if k in i}
             for i in items if i['type'] not in ('agent_message','reasoning')]
    data=dict(assinatura=assinatura(),modelo='gpt-6-luna low',resposta=answers[-1],acoes=actions,
              uso=[e.get('usage') for e in events if e['type']=='turn.completed'])
    (BASE/(nome+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print(nome,actions,answers[-1][:420],flush=True)

if __name__=='__main__':
    if not PROJETO:
        raise SystemExit('Informe o caminho original em ATLAS_PROJETO')
    for caso in sys.argv[1:] or CASOS:
        coletar(caso)
