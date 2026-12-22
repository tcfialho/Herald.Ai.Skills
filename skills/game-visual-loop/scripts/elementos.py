#!/usr/bin/env python3
"""Recorta cada elemento no ATUAL e no ALVO, lado a lado, ordenado por distancia x peso.

elementos.py --json elementos.json --atual a.png --alvo b.png --out elementos.png [--crops PASTA]
--crops salva tambem os pares em tamanho real (NN-atual.png, NN-alvo.png) para pesquisa e juiz.
"""
import argparse, json, sys, unicodedata
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

CELL_WIDTH, CELL_HEIGHT, LABEL_HEIGHT, COLUMNS = 400, 220, 22, 4

def cut(image, box):
    x, y, w, h = box
    left, top = round(x * image.width), round(y * image.height)
    right, bottom = round((x + w) * image.width), round((y + h) * image.height)
    return image.crop((left, top, max(right, left + 2), max(bottom, top + 2)))

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("json", "atual", "alvo", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--crops", type=Path)
    args = parser.parse_args()
    elements = json.loads(args.json.read_text(encoding="utf-8"))["elementos"]
    for e in elements:
        box = e["caixa"]
        if len(box) != 4 or min(box) < 0 or min(box[2:]) <= 0 or box[0] + box[2] > 1.01 or box[1] + box[3] > 1.01:
            sys.exit(f"caixa invalida em {e['nome']}: {box}")
    elements.sort(key=lambda e: -e["distancia"] * e["peso"])
    pair = [Image.open(p).convert("RGB") for p in (args.atual, args.alvo)]
    rows = (len(elements) * 2 + COLUMNS - 1) // COLUMNS
    canvas = Image.new("RGB", (CELL_WIDTH * COLUMNS, (CELL_HEIGHT + LABEL_HEIGHT) * rows))
    draw, font = ImageDraw.Draw(canvas), ImageFont.load_default(size=14)
    if args.crops:
        args.crops.mkdir(parents=True, exist_ok=True)
    for i, e in enumerate(elements):
        for k, (label, image) in enumerate(zip(("atual", "alvo"), pair)):
            piece = cut(image, e["caixa"])
            if args.crops:
                piece.save(args.crops / f"{i + 1:02d}-{label}.png")
            column, row = (i * 2 + k) % COLUMNS, (i * 2 + k) // COLUMNS
            x, y = column * CELL_WIDTH, row * (CELL_HEIGHT + LABEL_HEIGHT)
            canvas.paste(ImageOps.contain(piece, (CELL_WIDTH - 6, CELL_HEIGHT)), (x, y + LABEL_HEIGHT))
            title = unicodedata.normalize("NFKD", e["nome"]).encode("ascii", "ignore").decode()[:34]
            draw.text((x + 3, y + 2), f"{i + 1} {label.upper()} {title} ({e['distancia']}x{e['peso']})", fill="yellow", font=font)
        print(f"{i + 1}\t{e['distancia'] * e['peso']}\t{e['nome']}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(args.out)

main()
