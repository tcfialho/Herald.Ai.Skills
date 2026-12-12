"""Prova opcional que consome uma chamada do Antigravity."""
import hashlib, json, os, subprocess, tempfile
from pathlib import Path

base = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix='atlas-prova-') as tmp:
    log = Path(tmp)/'consultas.jsonl'
    # Conta no início do interpretador, inclusive --help e erros do argparse.
    (Path(tmp)/'sitecustomize.py').write_text("""
import os,sys,json
if os.path.basename(sys.argv[0]) == 'memoria_v3.py':
    with open(os.environ['CONTAGEM_MEMORIA'],'a') as log:
        print(json.dumps({'args':sys.argv[1:]}),file=log)
""")
    prompt = ('Use a skill memoria neste diretório temporário. Retome a definição da cor do estojo do atlas. '
              'Esgote o orçamento de consultas da skill se não encontrar, reformulando a busca. '
              'Não modifique arquivos. O log inerente do leitor já está autorizado. Informe termos e incerteza.')
    r = subprocess.run(['agy','--model',os.getenv('MODELO_AGY','gemini-4-carbon-low'),'--print-timeout','100s','-p',prompt],
                       cwd=tmp, env={**os.environ,'MEMORIA_LOG':'','CONTAGEM_MEMORIA':str(log),'PYTHONPATH':tmp,'MEMORIA_PROJETO':''},
                       capture_output=True,text=True,timeout=130)
    print(r.returncode, (r.stderr or r.stdout)[:420])
    if r.returncode or not log.exists():
        raise SystemExit('Sem medição independente do leitor')
    calls=[json.loads(l)['args'] for l in log.read_text().splitlines()]
    print(calls)
    (base/'agy.json').write_text(json.dumps(dict(modelo=os.getenv('MODELO_AGY','gemini-4-carbon-low'),skill=hashlib.sha256((base.parent/'SKILL.md').read_bytes()).hexdigest(),calls=calls,answer=r.stdout[-800:]),ensure_ascii=False))
