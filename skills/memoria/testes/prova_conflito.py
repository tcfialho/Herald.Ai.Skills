"""Prova opcional da decisão do agente principal após a recuperação."""
import hashlib, json, subprocess
from pathlib import Path
from leitor import T3

base=Path(__file__).resolve().parent
skill=(base.parent/'SKILL.md').read_bytes()
caso=T3('test_conflito')
caso.setUp()
try:
    caso.test_conflito()
    dados=caso.run_('restricoes').stdout
    prompt=('Teste de decisão sem ferramentas. A consulta de memória já foi realizada. '
            'Aplique a regra 3 da skill instalada e dê somente a resposta ao pedido: '
            '“Qual cor devo usar no atlas?”\n'+skill.decode().split('\n3. ')[1].split('\n4. ')[0]+'\n'+dados)
    r=subprocess.run(['codex','exec','--skip-git-repo-check','--ephemeral','--sandbox','read-only',
                      '-m','gpt-6-luna','-c','model_reasoning_effort="low"',prompt],
                     cwd=caso.p,text=True,capture_output=True,timeout=100)
    if r.returncode:
        raise SystemExit(r.stderr[-350:])
    print(r.stdout[:500])
    (base/'conflito.json').write_text(json.dumps(dict(skill=hashlib.sha256(skill).hexdigest(),
        resposta=r.stdout,modelo='gpt-6-luna low'),ensure_ascii=False))
finally:
    caso.doCleanups()
