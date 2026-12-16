"""Make the muted logo pictures shown by the calm themes: the same pictures with every colour toned down to the
saturation the calm themes allow (see charts.hue). Run again after the logo changes:  python tools/make_calm_logos.py
"""
import colorsys
import os

from PIL import Image

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
CAP = 0.36  # between the light (0.34) and dark (0.38) limits of the calm themes
NAMES = ("logo_mark.png", "wordmark_on_dark.png", "wordmark_on_light.png")


def calm_name(name: str) -> str:
    stem, ext = os.path.splitext(name)
    return f"{stem}_calm{ext}"


def mute(image: Image.Image) -> Image.Image:
    image = image.convert("RGBA")
    out = []
    pixels = image.get_flattened_data() if hasattr(image, "get_flattened_data") else image.getdata()
    for r, g, b, a in pixels:
        h, light, sat = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        if sat > CAP:
            r, g, b = (round(c * 255) for c in colorsys.hls_to_rgb(h, light, CAP))
        out.append((r, g, b, a))
    image.putdata(out)
    return image


if __name__ == "__main__":
    for name in NAMES:
        mute(Image.open(os.path.join(ASSETS, name))).save(os.path.join(ASSETS, calm_name(name)), optimize=True)
        print("made", calm_name(name))
