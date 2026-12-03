from __future__ import annotations

from PIL import Image, ImageDraw

from tools.make_icon import make_icon


def test_make_icon_handles_white_background(tmp_path) -> None:
    source = tmp_path / "logo.png"
    image = Image.new("RGB", (600, 400), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((160, 60, 440, 340), fill=(0, 174, 236))
    image.save(source)

    output = tmp_path / "app.ico"
    make_icon(source, output)
    assert output.is_file()

    with Image.open(output) as icon:
        assert icon.ico.sizes() == {
            (16, 16),
            (24, 24),
            (32, 32),
            (48, 48),
            (64, 64),
            (128, 128),
            (256, 256),
        }
        icon.size = (256, 256)
        rgba = icon.convert("RGBA")
        assert rgba.getpixel((0, 0))[3] == 0
        assert rgba.getpixel((128, 128))[3] == 255
