"""Replay actual local searches and measure saved Codex transcripts without a model call."""
import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
HOME = Path.home()
EXPECTED = {str(HOME / p) for p in (
    ".agents/skills/memoria/SKILL.md", ".codex/agents/memoria.toml",
    ".claude/agents/memoria.md", ".claude/skills/memoria",
    ".gemini/antigravity-cli/skills/memoria", ".agents/AGENTS.md",
    ".codex/AGENTS.md", ".claude/CLAUDE.md", ".gemini/AGENTS.md",
    ".gemini/config/AGENTS.md", "CLAUDE.md")}
ALIASES = [".claude/skills/memoria",".gemini/antigravity-cli/skills/memoria",".agents/AGENTS.md"]


def accuracy(paths, expected):
    return dict(expected=len(expected), found=len(paths & expected),
                precision=len(paths & expected)/max(len(paths),1),
                recall=len(paths & expected)/len(expected),
                missing=sorted(expected-paths), extra=sorted(paths-expected))


def measure(path):
    commands = []
    times = {}
    answer = ""
    usage = None
    for line in path.read_text().splitlines():
        record = json.loads(line)
        p = record["payload"]
        kind = p.get("type")
        if kind in ("task_started","task_complete"):
            times[kind] = datetime.fromisoformat(record["timestamp"].replace("Z","+00:00"))
        if kind == "task_complete":
            answer = p.get("last_agent_message") or ""
        if kind == "item_completed" and p["item"]["type"] == "CommandExecution":
            commands.append(p["item"]["aggregated_output"])
        if kind == "token_count" and p.get("info"):
            usage = p["info"]["total_token_usage"]
    if not usage or not commands or not answer:
        raise ValueError(f"Incomplete trace: {path}")
    result = dict(trace=path.name, shell_calls=len(commands), shell_chars=sum(map(len,commands)),
                  seconds=(times["task_complete"]-times["task_started"]).total_seconds(),
                  input=usage["input_tokens"], cached=usage["cached_input_tokens"],
                  uncached=usage["input_tokens"]-usage["cached_input_tokens"],
                  output=usage["output_tokens"])
    # The original answer was sent via send_message and is encrypted in the trace.
    paths = set(re.findall(r'`(/[^`\n]+)`',answer))
    if paths:
        targets = {str(HOME/".agents/skills/memoria")}
        result["answer"] = accuracy(paths-targets,EXPECTED)
    return result


def run(args, expected):
    start = perf_counter()
    p = subprocess.run([sys.executable,"-B",str(HERE.parent/"scripts/search.py"),*args],
                       text=True,capture_output=True,check=True,timeout=15)
    if p.stderr:
        raise ValueError(p.stderr)
    lines = p.stdout.splitlines()
    if args[0] == "--config":
        lines = lines[1:]
        for rel in ALIASES:
            link = HOME / rel
            if not link.is_symlink() or f"{link} -> {link.resolve(strict=True)}" not in lines:
                raise AssertionError(f"Incorrect symlink: {link}")
    paths = {line.split(" -> ")[0].split(":")[0] for line in lines}
    return dict(ms=round((perf_counter()-start)*1000,2), chars=len(p.stdout),
                **accuracy(paths,expected))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--before",type=Path,required=True)
    cli.add_argument("--after",type=Path,required=True)
    args = cli.parse_args()
    before,after = measure(args.before),measure(args.after)
    configs = run(["--config","memoria"],EXPECTED)
    agents = run(["-p",str(HOME/".codex/agents"),"-p",str(HOME/".claude/agents"),
                  "-n","memoria","--metadata","-m","0"],
                 {str(HOME/".codex/agents/memoria.toml"),str(HOME/".claude/agents/memoria.md")})
    report = dict(before=before, after=after, local=dict(configs=configs, agents=agents))
    (HERE/"benchmark.json").write_text(json.dumps(report,indent=2)+"\n")
    for label,values in report.items():
        print(label,values)
    if any(r["precision"]!=1 or r["recall"]!=1 for r in (configs,agents,after["answer"])):
        sys.exit("Check expected paths and transcript")
