"""Render publication figures from the archived plotting inputs."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/figures"
STEMS = ("2A", "2B", "3", "4A", "4B", "5A", "5B", "6A", "6B", "6C", "7A", "7B", "7C")


def call(script, *flags):
    subprocess.run([sys.executable, str(script), *map(str,flags)], cwd=ROOT, check=True)


def reproduce(out):
    out.mkdir(parents=True)
    for ext in ("pdf","png"):
        name = f"Figure_01.{ext}"
        shutil.copyfile(ROOT/"figures"/name, out/name)
    temporary = out/"plotting"
    temporary.mkdir()
    for n in range(2,8):
        switch = "--outdir" if n in (6,7) else "--output"
        call(SCRIPTS/f"draw_figure{n}.py",switch,temporary)
    for i, stem in enumerate(STEMS,2):
        source = temporary/f"Figure_{stem}"
        target = out/f"Figure_{i:02d}"
        for extension in (".pdf",".svg",".tiff"):
            shutil.copyfile(source.with_suffix(extension),target.with_suffix(extension))
        with Image.open(source.with_suffix(".tiff")) as im:
            im.convert("RGB").save(target.with_suffix(".png"),dpi=(600,600))
    call(ROOT/"scripts/draw_supplement_202610.py",
         "--validation", ROOT/"results/validation", "--figure7", temporary,
         "--style", ROOT/"src/plotting/visualization", "--output", out/"supplementary")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="A new output directory")
    reproduce(parser.parse_args().output.resolve())

