"""Draw the small status-bar icon for Android notifications from the app logo.

    python tools/make_notification_icon.py

Android shows this icon as a flat shape: only its transparency counts, so it is a white silhouette of the
logo on a transparent background. The files go to ``android_res`` (see ``tool.flet.android.res_dir`` in
``pyproject.toml``) and are named ``ic_stat_notify``, which ``reminders.py`` asks for.
"""
import os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SIZES = {"mdpi": 24, "hdpi": 36, "xhdpi": 48, "xxhdpi": 72, "xxxhdpi": 96}  # a 24 dp icon in each density
NAME = "ic_stat_notify"


def silhouette(source: Image.Image) -> Image.Image:
    """White where the logo has colour; the white gaps inside the logo become transparent."""
    rgba = source.convert("RGBA")
    mask = Image.new("L", rgba.size, 0)
    pixels, out = rgba.load(), mask.load()
    for y in range(rgba.height):
        for x in range(rgba.width):
            r, g, b, a = pixels[x, y]
            out[x, y] = min(a, max(0, min(255, (250 - min(r, g, b)) * 6)))  # soft edge, not a hard cut
    box = mask.getbbox()
    mask = mask.crop(box)
    side = max(mask.size)
    square = Image.new("L", (side, side), 0)
    square.paste(mask, ((side - mask.width) // 2, (side - mask.height) // 2))
    white = Image.new("RGBA", square.size, (255, 255, 255, 255))
    white.putalpha(square)
    return white


def main() -> None:
    base = silhouette(Image.open(os.path.join(ROOT, "assets", "icon.png")))
    for density, px in SIZES.items():
        folder = os.path.join(ROOT, "android_res", f"drawable-{density}")
        os.makedirs(folder, exist_ok=True)
        pad = max(1, round(px * 0.04))  # a hair of room so the corners are not clipped
        icon = base.resize((px - 2 * pad, px - 2 * pad), Image.LANCZOS)
        canvas = Image.new("RGBA", (px, px), (255, 255, 255, 0))
        canvas.paste(icon, (pad, pad), icon)
        canvas.save(os.path.join(folder, f"{NAME}.png"))
    print("wrote", len(SIZES), "icons")


if __name__ == "__main__":
    main()
