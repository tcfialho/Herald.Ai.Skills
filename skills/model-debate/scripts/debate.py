#!/usr/bin/env python3
"""Run one debate round: Codex and agy answer the same prompt in parallel, read-only.

Exit codes: 0 everyone voted · 1 absent, without a vote, or files changed · 2 the round is not allowed to start.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REVIEWERS = ("codex", "agy")
FIRST_ROUND_WITH_NEW_DATA = 3
MIN_ANSWER_CHARS = 200
MIN_NEW_DATA_CHARS = 80
DELEGATE = Path(os.environ.get("DEBATE_AGY_DELEGATE", "~/.claude/skills/delegate-to-agy/scripts/delegate.py")).expanduser()
CODEX = os.environ.get("DEBATE_CODEX_BIN", "codex")
VERDICT_RE = re.compile(r"^[\s*#>`-]*VEREDITO\W+(CONCORDO COM RESSALVA|CONCORDO|DISCORDO)[\s*`._]*$", re.M | re.I)

RULES = """

Regras desta revisao:
- Somente leitura: nao crie, altere nem apague arquivos.
- Separe FATO (com arquivo:linha ou horario) de INFERENCIA.
- Diga o que os dados NAO permitem concluir.
- Responda em portugues, denso."""
VERDICT_RULES = """
- Termine com uma linha exatamente neste formato, uma vez: VEREDITO: CONCORDO | CONCORDO COM RESSALVA | DISCORDO
- Na linha seguinte: DADO QUE MUDARIA MINHA OPINIAO: <teste ou dado concreto>"""


def refuse(message: str) -> None:
    print(json.dumps({"status": "refused", "reason": message}, ensure_ascii=False))
    sys.exit(2)


def build_prompt(root: Path, number: int) -> str:
    folder = root / f"rodada{number}"
    prompt_file = folder / "prompt.md"
    if not prompt_file.is_file() or not prompt_file.read_text(encoding="utf-8").strip():
        refuse(f"falta {prompt_file}")
    prompt = prompt_file.read_text(encoding="utf-8").strip()
    if number > 1:
        previous = [p for p in (root / f"rodada{number - 1}" / f"{r}.md" for r in REVIEWERS) if p.is_file()]
        if not previous:
            refuse(f"a rodada {number - 1} nao tem nenhuma resposta")
        if number >= FIRST_ROUND_WITH_NEW_DATA:
            data = folder / "novos_dados.md"
            text = data.read_text(encoding="utf-8").strip() if data.is_file() else ""
            if len(text) < MIN_NEW_DATA_CHARS:
                refuse(f"a rodada {number} exige {data} com o resultado dos testes pedidos pelos revisores")
            older = root / f"rodada{number - 1}" / "novos_dados.md"
            repeated = older.is_file() and older.read_text(encoding="utf-8").strip() == text
            if repeated or data.stat().st_mtime <= max(p.stat().st_mtime for p in previous):
                refuse(f"{data} repete ou antecede a rodada {number - 1}: nao e dado novo")
            prompt += "\n\n## Dados novos desde a rodada anterior\n" + text
    return prompt + RULES + (VERDICT_RULES if number > 1 else "")


def fingerprint(folders: list[Path]) -> dict[str, tuple[int, int]]:
    """Size and mtime of every file; enough to notice a reviewer that wrote something."""
    seen = {}
    for folder in folders:
        for current, subfolders, names in os.walk(folder):
            subfolders[:] = [s for s in subfolders if s != ".git"]
            for name in names:
                path = Path(current, name)
                try:
                    info = path.lstat()
                except FileNotFoundError:
                    continue
                seen[str(path)] = (info.st_size, info.st_mtime_ns)
    return seen


def ask(reviewer: str, prompt: str, prompt_file: Path, root: Path, extra: list[Path], timeout: int) -> tuple[str, str]:
    """Return (answer, error)."""
    if reviewer == "codex":
        command = [CODEX, "exec", "--sandbox", "read-only", "--skip-git-repo-check",
                   "-c", "model_reasoning_effort=high", "-C", str(root), "-"]
        stdin = prompt
    else:
        command = [sys.executable, str(DELEGATE), "--raw", "--timeout", str(timeout)]
        for folder in (root, *extra):
            command += ["--dir", str(folder)]
        # One argv entry is limited to 128 KiB on Linux, so agy reads the prompt from disk.
        command += ["--", f"Leia o arquivo {prompt_file} inteiro e cumpra a tarefa descrita nele. A resposta final e o seu parecer completo."]
        stdin = ""
    try:
        done = subprocess.run(command, input=stdin, text=True, encoding="utf-8", errors="replace",
                              capture_output=True, timeout=timeout + 60)
    except subprocess.TimeoutExpired:
        return "", f"sem resposta em {timeout + 60} s"
    except OSError as exc:
        return "", str(exc)
    answer = done.stdout.strip()
    if done.returncode != 0:
        return "", f"saida {done.returncode}: {(done.stderr.strip() or answer)[-400:]}"
    if len(answer) < MIN_ANSWER_CHARS:
        return "", f"resposta curta demais ({len(answer)} caracteres)"
    return answer, ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, type=Path)
    parser.add_argument("--round", required=True, type=int, dest="number")
    parser.add_argument("--extra-dir", action="append", default=[], type=Path)
    parser.add_argument("--only", choices=REVIEWERS, help="repeat a single absent reviewer")
    parser.add_argument("--overwrite", action="store_true", help="replace answers already saved in this round")
    parser.add_argument("--timeout", type=int, default=1500)
    args = parser.parse_args()

    if os.environ.get("AGY_CALLED_BY_AI"):
        refuse("um revisor nao pode abrir outro debate")
    root = args.dir.expanduser().resolve()
    if args.number < 1 or not root.is_dir():
        refuse("--round comeca em 1 e --dir precisa existir")
    prompt = build_prompt(root, args.number)
    extra = [p.expanduser().resolve() for p in args.extra_dir]
    if missing := [str(p) for p in extra if not p.is_dir()]:
        refuse(f"--extra-dir inexistente: {', '.join(missing)}")
    if extra:
        prompt += "\n- Codigo adicional para consultar: " + ", ".join(map(str, extra))

    reviewers = (args.only,) if args.only else REVIEWERS
    folder = root / f"rodada{args.number}"
    if not args.overwrite and (saved := [r for r in reviewers if (folder / f"{r}.md").exists()]):
        refuse(f"rodada {args.number} ja tem resposta de {', '.join(saved)}; use --overwrite para refazer")
    for reviewer in reviewers:
        (folder / f"{reviewer}.md").unlink(missing_ok=True)
    prompt_file = folder / "prompt_final.md"
    prompt_file.write_text(prompt, encoding="utf-8")
    before = fingerprint([root, *extra])
    with ThreadPoolExecutor(len(reviewers)) as pool:
        answers = list(pool.map(lambda r: ask(r, prompt, prompt_file, root, extra, args.timeout), reviewers))
    after = fingerprint([root, *extra])

    result = {"status": "ok", "round": args.number, "reviewers": {}}
    for reviewer, (answer, error) in zip(reviewers, answers):
        if error:
            result["reviewers"][reviewer] = {"present": False, "error": error}
            continue
        path = folder / f"{reviewer}.md"
        path.write_text(answer + "\n", encoding="utf-8")
        entry = {"present": True, "file": str(path), "chars": len(answer)}
        if args.number > 1:
            verdicts = VERDICT_RE.findall(answer)
            entry["verdict"] = verdicts[0].upper() if len(verdicts) == 1 else None
        result["reviewers"][reviewer] = entry
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    if changed:
        result["changed_by_reviewers"] = changed
    voters = [r for r, v in result["reviewers"].items() if v["present"] and v.get("verdict", "") is not None]
    if len(voters) < len(reviewers):
        result["status"] = "incomplete"
    if changed:
        result["status"] = "files_changed"
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
