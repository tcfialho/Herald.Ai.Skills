#!/usr/bin/env python3
"""Gera imagens-alvo a partir de capturas do jogo, em paralelo, pelo agy.

alvo.py --out-dir DIR --base base.txt [--style teto.png] [--identity PASTA_ORIG] NOME=captura.png[:extra.txt] ...
base.txt = prompt comum; extra.txt = o que muda nesta cena (material, clima, hora).
--identity: pasta com a captura original de mesmo nome de arquivo (alvos a partir da segunda volta).
Saida: JSON por alvo. Nunca sobrescreve um alvo existente.
"""
import argparse, json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image

DELEGATE = Path("~/.claude/skills/delegate-to-agy/scripts/delegate.sh").expanduser()
STYLE_RULE = ("IMAGE 2 is a style reference ONLY for light, shadow and materials: match that rendering quality, "
              "do not copy its objects, characters or text.")
IDENTITY_RULE = ("IMAGE {n} is the original game, an identity reference ONLY: preserve its objects, shapes and color families; "
                 "do not copy its old lighting or materials.")
MAX_RATIO_DRIFT = 0.03

def generate(job):
    name, shot, prompt, references, folder, timeout = job
    out = folder / f"{name}.png"
    if out.exists():
        return {"nome": name, "ok": False, "erro": f"ja existe: {out}"}
    images = [str(shot), *map(str, references)]
    task = (f"Use o subagente image-generator (generate_image) para gerar UMA imagem na proporcao mais proxima da captura, "
            f"com ImagePaths = {json.dumps(images)} nessa ordem. Use este prompt literalmente, sem acrescentar nem reescrever: "
            f"<<<{prompt}>>> Salve em {out}, sem redimensionar. Nao edite mais nada. Responda so o caminho; "
            f"se faltar cota ou ferramenta, diga exatamente isso.")
    folders = [x for p in {folder, *(Path(i).parent for i in images)} for x in ("--dir", str(p))]
    done = subprocess.run([str(DELEGATE), "--raw", "--timeout", str(timeout), *folders, "--", task],
                          capture_output=True, text=True, errors="replace")
    if not out.is_file():
        return {"nome": name, "ok": False, "erro": (done.stdout + done.stderr).strip()[-400:]}
    with Image.open(shot) as a, Image.open(out) as b:
        drift = abs(a.width / a.height - b.width / b.height) / (a.width / a.height)
    result = {"nome": name, "ok": True, "arquivo": str(out)}
    if drift > MAX_RATIO_DRIFT:
        result["aviso"] = "proporcao diferente da captura"
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--style", type=Path)
    parser.add_argument("--identity", type=Path)
    parser.add_argument("--timeout", type=int, default=400)
    parser.add_argument("shots", nargs="+")
    args = parser.parse_args()
    folder = args.out_dir.expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    base = args.base.read_text(encoding="utf-8").strip()
    style = args.style.expanduser().resolve() if args.style else None
    identity = args.identity.expanduser().resolve() if args.identity else None
    if style and not style.is_file():
        sys.exit(f"arquivo ausente: {style}")
    jobs = []
    for item in args.shots:
        name, separator, rest = item.partition("=")
        shot, _, extra = rest.partition(":")
        if not separator or not Path(shot).expanduser().is_file() or (extra and not Path(extra).expanduser().is_file()):
            sys.exit(f"invalido ou arquivo ausente: {item}")
        references, rules = [], []
        if style:
            references.append(style)
            rules.append(STYLE_RULE)
        if identity:
            original = identity / Path(shot).name
            if not original.is_file():
                sys.exit(f"arquivo ausente: {original}")
            references.append(original)
            rules.append(IDENTITY_RULE.format(n=len(references) + 1))
        parts = [base, *rules, Path(extra).expanduser().read_text(encoding="utf-8").strip() if extra else ""]
        prompt = " ".join(p for p in parts if p)
        if not (folder / f"{name}.png").exists():
            (folder / f"{name}.prompt.txt").write_text(prompt + "\n", encoding="utf-8")
        jobs.append((name, Path(shot).expanduser().resolve(), prompt, references, folder, args.timeout))
    with ThreadPoolExecutor(len(jobs)) as pool:
        results = list(pool.map(generate, jobs))
    print(json.dumps(results, ensure_ascii=False, indent=1))
    sys.exit(0 if all(r["ok"] for r in results) else 1)

main()
