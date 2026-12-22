#!/usr/bin/env python3
"""Folhas de comparacao e guarda de regressao. Cada versao e uma pasta com PNG/JPG de mesmo nome por cena.

folha.py sheet --out f.png [--blind] [--width 480] ORIG=dir MELHOR=dir CAND=dir
folha.py diff dirA dirB          (% de pixels diferentes por cena; sai 1 se algo mudou)
"""
import argparse, json, random, string, sys
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageOps

FIXED_LABELS = ("ORIG", "ALVO")

def scenes(folder):
    return {p.name: p for p in sorted(Path(folder).iterdir()) if p.suffix.lower() in (".png", ".jpg", ".jpeg")}

def matched(folders):
    sets = [scenes(f) for f in folders]
    names = set(sets[0])
    if not names or any(set(s) != names for s in sets):
        sys.exit("cenas diferentes entre as pastas (ou pasta vazia): " + ", ".join(map(str, folders)))
    return sorted(names), sets

def crop(path, box):
    with Image.open(path) as image:
        image = image.convert("RGB")
    if not box:
        return image
    x, y, w, h = box
    return image.crop((round(x * image.width), round(y * image.height), round((x + w) * image.width), round((y + h) * image.height)))

def box(text):
    values = [float(v) for v in text.split(",")]
    if len(values) != 4 or min(values) < 0 or values[2] * values[3] == 0 or values[0] + values[2] > 1 or values[1] + values[3] > 1:
        raise argparse.ArgumentTypeError("use x,y,largura,altura em fracoes de 0 a 1")
    return values

def sheet(args):
    if any("=" not in v for v in args.versions):
        sys.exit("cada versao e ROTULO=pasta")
    pairs = [v.split("=", 1) for v in args.versions]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    if args.blind:
        fixed = [p for p in pairs if p[0] in FIXED_LABELS]
        others = [p for p in pairs if p[0] not in FIXED_LABELS]
        random.shuffle(others)
        key = {letter: name for letter, (name, _) in zip(string.ascii_uppercase, others)}
        pairs = fixed + [[letter, folder] for letter, (_, folder) in zip(key, others)]
        Path(args.out + ".key.json").write_text(json.dumps(key))
    names, sets = matched([folder for _, folder in pairs])
    with crop(sets[0][names[0]], args.crop) as first:
        args.width = args.width or (first.width if args.crop else 480)
        height = round(args.width * first.height / first.width)
    canvas = Image.new("RGB", (args.width * len(names), height * len(pairs)))
    draw = ImageDraw.Draw(canvas)
    for row, (label, _) in enumerate(pairs):
        for column, name in enumerate(names):
            x, y = column * args.width, row * height
            with crop(sets[row][name], args.crop) as image:
                fitted = ImageOps.contain(image, (args.width, height), Image.LANCZOS)
                canvas.paste(fitted, (x, y))
            text = f"{label} | {Path(name).stem}"
            draw.rectangle((x, y, x + draw.textlength(text) + 8, y + 16), fill="black")
            draw.text((x + 4, y + 2), text, fill="white")
    canvas.save(args.out)
    print(args.out)

def diff(args):
    names, (before, after) = matched([args.a, args.b])
    names = [name for name in names if Path(name).stem not in args.skip]
    has_change = False
    for name in names:
        with Image.open(before[name]) as a, Image.open(after[name]) as b:
            if a.size != b.size:
                percent = 100.0
            else:
                delta = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
                red, green, blue = delta.split()
                peak = ImageChops.lighter(ImageChops.lighter(red, green), blue)
                percent = 100 * (1 - peak.histogram()[0] / (a.width * a.height))
        has_change |= percent > 0
        print(f"{name}\t{percent:.3f}%")
    sys.exit(1 if has_change else 0)

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
commands = parser.add_subparsers(dest="command", required=True)
command = commands.add_parser("sheet")
command.add_argument("--out", required=True)
command.add_argument("--blind", action="store_true")
command.add_argument("--width", type=int, help="largura por cena; padrao 480, ou tamanho real com --crop")
command.add_argument("--crop", type=box, help="x,y,largura,altura em fracoes de 0 a 1")
command.add_argument("versions", nargs="+")
command.set_defaults(run=sheet)
command = commands.add_parser("diff")
command.add_argument("a")
command.add_argument("b")
command.add_argument("--skip", action="append", default=[], help="cena ruidosa a ignorar (nome sem extensao)")
command.set_defaults(run=diff)
arguments = parser.parse_args()
arguments.run(arguments)
