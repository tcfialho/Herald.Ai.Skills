"""Create alpha review composites without changing a production image."""
import argparse
import json
from pathlib import Path
from PIL import Image


def inspect(source, output_directory):
    source = source.resolve()
    output_directory = output_directory.resolve()
    output_directory.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as opened:
        had_alpha = opened.mode in ("RGBA", "LA") or "transparency" in opened.info
        rgba = opened.convert("RGBA")
    alpha = rgba.getchannel("A")
    histogram = alpha.histogram()
    pixels = rgba.width * rgba.height
    composites = []
    for label, colour in (("light", (235, 235, 230, 255)), ("dark", (43, 57, 72, 255))):
        composite = Image.alpha_composite(Image.new("RGBA", rgba.size, colour), rgba).convert("RGB")
        composite.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
        destination = output_directory / f"{source.stem}-{label}.png"
        if destination == source:
            raise ValueError("Review output must not replace the production source.")
        composite.save(destination)
        composites.append(str(destination))
    report = {
        "source": str(source), "size": list(rgba.size), "source_had_alpha": had_alpha,
        "alpha_range": list(alpha.getextrema()),
        "fully_transparent_pixels": histogram[0],
        "fully_transparent_fraction": histogram[0] / pixels,
        "nearly_opaque_fraction": sum(histogram[250:]) / pixels,
        "nonzero_alpha_bounds": alpha.getbbox(), "composites": composites,
        "production_source_modified": False,
    }
    destination = output_directory / f"{source.stem}-alpha.json"
    destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path(".temp/art-review"))
    arguments = parser.parse_args()
    print(json.dumps(inspect(arguments.source, arguments.output_dir), indent=2))
