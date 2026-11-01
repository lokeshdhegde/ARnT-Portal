"""
Real-world copies of sample certificates: what a phone camera and a flatbed scanner do to a page. A photo is held at
an angle (perspective), lit unevenly by a room light, soft where the camera did not focus, grainy and JPEG-compressed;
a scan is greyscale, a little crooked, soft and grainy. Each output has its own seed, so the files come out
identical on every run. They are written next to their originals in samples/<platform>/ as photo-*.jpg / scan-*.jpg.

Usage (with the API's Python environment, which has Pillow and PyMuPDF):
  python scripts/make_degraded_samples.py
"""
import io
from pathlib import Path
from random import Random

import pymupdf
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
DESK = (58, 56, 54)  # what the page is photographed against; fills the corners the perspective leaves empty

# original, kinds of copy to make
ORIGINALS = {
    "first-party/degree-valid.png": ("photo", "scan"),
    "coursera/genuine-JJ6KNU4CKGFZ.pdf": ("photo", "scan"),
    "coursera/genuine-2FY58LXXNU4P.jpg": ("photo",),
    "udemy/genuine-UC-10b21f28-b3f4-47ed-b524-14ec859806da.jpg": ("photo", "scan"),
    "nptel/genuine-NPTEL22CS45S2353526902096776.jpg": ("photo", "scan"),
    "credly/genuine-2c1c9aa7.pdf": ("photo",),
}


def page(path: Path) -> Image.Image:
    if path.suffix.lower() == ".pdf":
        with pymupdf.open(path) as doc:
            return Image.open(io.BytesIO(doc[0].get_pixmap(dpi=200).tobytes("png"))).convert("RGB")
    return Image.open(path).convert("RGB")


def grain(image: Image.Image, rng: Random, strength: float) -> Image.Image:
    """Sensor and paper noise: uniform noise, blurred once so it reads as grain, mixed in at strength."""
    noise = Image.frombytes("L", image.size, rng.randbytes(image.width * image.height))
    return Image.blend(image, noise.filter(ImageFilter.GaussianBlur(0.6)).convert(image.mode), strength)


def solve(rows: list, values: list) -> list:
    """Gauss-Jordan elimination on the 8x8 system of a perspective transform."""
    system = [row + [value] for row, value in zip(rows, values)]
    for column in range(len(system)):
        pivot = max(range(column, len(system)), key=lambda r: abs(system[r][column]))
        system[column], system[pivot] = system[pivot], system[column]
        system[column] = [cell / system[column][column] for cell in system[column]]
        for index, row in enumerate(system):
            if index != column:
                system[index] = [cell - row[column] * ref for cell, ref in zip(row, system[column])]
    return [row[-1] for row in system]


def keystone(image: Image.Image, tilt: float, turn: float) -> Image.Image:
    """The page seen from above and to one side: the far edge shorter than the near one, the sheet turned a little."""
    w, h = image.size
    near, far = w * tilt, w * tilt * 0.35
    corners = [(far + turn * w, h * tilt * 0.5), (w - far + turn * w, 0), (w - near, h - h * tilt * 0.25), (near, h)]
    rows, values = [], []
    for (x, y), (u, v) in zip(corners, [(0, 0), (w, 0), (w, h), (0, h)]):  # each output pixel maps back into the page
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        values += [u, v]
    return image.transform((w, h), Image.Transform.PERSPECTIVE, solve(rows, values), Image.Resampling.BICUBIC, fillcolor=DESK)


def lighting(image: Image.Image, rng: Random) -> Image.Image:
    """Room light: darker at the corners than in the middle, with one soft highlight where the window is."""
    w, h = image.size
    edges = Image.radial_gradient("L").resize((w, h), Image.Resampling.BILINEAR)
    lit = ImageChops.multiply(image, ImageChops.invert(edges).point(lambda v: 120 + v * 135 // 255).convert("RGB"))
    highlight = Image.new("L", (w, h), 0)
    patch = ImageChops.invert(edges).resize((w // 2, h // 2), Image.Resampling.BILINEAR)
    highlight.paste(patch.point(lambda v: v // 3), (rng.randrange(w // 3), rng.randrange(h // 4)))
    return ImageChops.screen(lit, highlight.convert("RGB"))


def photographed(image: Image.Image, rng: Random) -> Image.Image:
    """A phone photo: at an angle, lit from one side, soft at the edges the camera did not focus on, grainy."""
    shot = lighting(keystone(image, tilt=0.055, turn=0.012), rng).filter(ImageFilter.GaussianBlur(1.3))
    shot = grain(shot, rng, 0.06)
    shot.thumbnail((2000, 2000))  # a phone photo sent through a chat app
    return shot


def scanned(image: Image.Image, rng: Random) -> Image.Image:
    """A flatbed scan: greyscale, a degree or so out of square, soft from the optics, grainy."""
    turned = image.convert("L").rotate(1.4, Image.Resampling.BICUBIC, fillcolor=246).filter(ImageFilter.GaussianBlur(1.0))
    return ImageEnhance.Contrast(grain(turned, rng, 0.10)).enhance(0.94)


def main() -> None:
    for seed, (original, kinds) in enumerate(ORIGINALS.items()):
        source = SAMPLES / original
        stem = source.stem.removeprefix("genuine-")
        for kind in kinds:
            copy = (photographed if kind == "photo" else scanned)(page(source), Random(seed * 10 + len(kind)))
            target = source.with_name(f"{kind}-{stem}.jpg")
            copy.save(target, "JPEG", quality=74 if kind == "photo" else 82)
            print(f"    - {target.relative_to(SAMPLES.parent)}")


if __name__ == "__main__":
    main()
