from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SIZES = ((16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256))
SOURCE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def find_source(explicit: str | None = None) -> Path:
    if explicit:
        path = Path(explicit)
        if not path.is_absolute():
            path = ROOT / path
        if path.is_file():
            return path
        raise FileNotFoundError(f"图标源文件不存在: {path}")

    for suffix in SOURCE_SUFFIXES:
        candidate = ASSETS / f"logo{suffix}"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("未找到 assets/logo.png、logo.jpg、logo.jpeg、logo.webp 或 logo.bmp")


def _is_opaque_white(image: Image.Image) -> bool:
    alpha = image.getchannel("A")
    if alpha.getextrema()[0] < 250:
        return False
    rgb = image.convert("RGB")
    width, height = rgb.size
    border = max(2, min(width, height) // 40)
    samples = []
    for x in range(0, width, max(1, border)):
        samples.extend((rgb.getpixel((x, 0)), rgb.getpixel((x, height - 1))))
    for y in range(0, height, max(1, border)):
        samples.extend((rgb.getpixel((0, y)), rgb.getpixel((width - 1, y))))
    if not samples:
        return False
    white = sum(1 for r, g, b in samples if r >= 245 and g >= 245 and b >= 245)
    return white / len(samples) >= 0.9


def _trim_and_square(image: Image.Image) -> Image.Image:
    alpha = image.getchannel("A")
    if alpha.getextrema()[0] < 250:
        bbox = alpha.getbbox()
    else:
        rgb = image.convert("RGB")
        background = Image.new("RGB", rgb.size, "white")
        diff = ImageChops.difference(rgb, background).convert("L")
        bbox = diff.point(lambda value: 255 if value > 10 else 0).getbbox()

    if bbox:
        image = image.crop(bbox)

    side = max(image.width, image.height)
    margin = max(8, round(side * 0.055))
    canvas_side = side + margin * 2
    canvas = Image.new("RGBA", (canvas_side, canvas_side), (0, 0, 0, 0))
    canvas.alpha_composite(
        image, ((canvas_side - image.width) // 2, (canvas_side - image.height) // 2)
    )
    return canvas


def _white_rounded(image: Image.Image) -> Image.Image:
    """Give an opaque white-background logo a subtle transparent rounded mask."""
    side = image.width
    radius = max(8, round(side * 0.18))
    mask = Image.new("L", (side, side), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, side - 1, side - 1), radius=radius, fill=255)
    result = image.convert("RGBA")
    result.putalpha(mask)
    return result


def make_icon(source: Path, output: Path) -> None:
    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGBA")

    white_background = _is_opaque_white(image)
    image = _trim_and_square(image)
    if white_background:
        image = _white_rounded(image)

    if image.width > 1024:
        image = image.resize((1024, 1024), Image.Resampling.LANCZOS)

    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, format="ICO", sizes=SIZES)
    print(f"source: {source}")
    print(f"output: {output}")
    print(f"sizes: {', '.join(str(size[0]) for size in SIZES)}")
    print(f"white rounded mask: {white_background}")


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 assets/app.ico")
    parser.add_argument("--source", help="指定 logo 源文件，默认自动查找 assets/logo.*")
    parser.add_argument("--output", default=str(ASSETS / "app.ico"))
    args = parser.parse_args()
    make_icon(find_source(args.source), Path(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
