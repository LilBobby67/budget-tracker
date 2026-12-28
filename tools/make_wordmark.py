"""Draws the "Quillo" wordmark pictures in assets/. Needs Pillow and numpy.

    python tools/make_wordmark.py            # writes into assets/
    python tools/make_wordmark.py some/dir   # writes somewhere else, to try a change

The letters are drawn here, not taken from a font. Light themes get deeper colours than dark themes, so the
word does not fade into a pale background.
"""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

S, W, H = 4, 720, 290          # drawn S times larger, then scaled down
CURVE = 48                     # segments per half circle
CORNERS = 7                    # how much the outside corners are rounded

#        violet (left), teal (right), coral (bottom middle), strength of the facets
THEMES = {
    "on_dark": ((132, 70, 255), (0, 210, 196), (255, 90, 104), 0.5),
    "on_light": ((108, 44, 232), (0, 148, 142), (228, 52, 92), 0.38),
}


def gradient(violet, teal, coral):
    y, x = np.mgrid[0:H * S, 0:W * S].astype(np.float32)
    x, y = x / (W * S), y / (H * S)

    def mix(a, b, t):
        return np.array(a, np.float32) * (1 - t[..., None]) + np.array(b, np.float32) * t[..., None]

    top = mix(violet, teal, np.clip((x - 0.1) / 0.75, 0, 1))
    t = np.clip((y - 0.45) / 0.45, 0, 1) * np.clip(0.25 + x, 0, 1)
    t = t * (1 - np.clip((x - 0.68) / 0.16, 0, 1))  # the o stays clean teal
    return top * (1 - t[..., None]) + np.array(coral, np.float32) * t[..., None]


def arc(cx, cy, r, start, end, per_half):
    n = max(1, round(per_half * abs(end - start) / 180))
    return [(cx + r * math.cos(math.radians(start + (end - start) * i / n)),
             cy + r * math.sin(math.radians(start + (end - start) * i / n))) for i in range(n + 1)]


def letters():
    """Each letter: left edge, parts to add, parts to cut out, middle of its facets."""
    q_out = arc(95, 115, 95, -90, 270, 2 * CURVE)
    q_in = arc(95, 115, 53, -90, 270, 2 * CURVE)
    q_tail = [(137, 125), (216, 204), (181, 239), (102, 160)]  # rounded on its own, so it joins the ring cleanly
    u_add = [(0, 80), (134, 80), (134, 145), *arc(67, 145, 67, 0, 180, CURVE), (0, 145)]
    u_cut = [(44, 60), (90, 60), (90, 145), *arc(67, 145, 23, 0, 180, CURVE), (44, 145)]
    i_stem = [(0, 80), (44, 80), (44, 212), (0, 212)]
    i_dot = arc(22, 36, 25, 0, 360, CURVE)
    el = [(0, 40), (44, 20), (44, 212), (0, 212)]
    o_out = arc(67, 145, 67, -90, 270, 2 * CURVE)
    o_in = [(67, 107), (101, 166), (33, 166)]  # the triangle, after the logo
    return [(10, [q_out], [q_in], (95, 115)), (10, [q_tail], [q_in], (95, 115)),
            (228, [u_add], [u_cut], (67, 145)), (380, [i_stem, i_dot], [], (22, 146)),
            (442, [el], [], (22, 115)), (504, [el], [], (22, 115)), (566, [o_out], [o_in], (67, 145))]


def draw(violet, teal, coral, strength):
    size = (W * S, H * S)
    mask = Image.new("L", size, 0)
    facets = np.zeros((H * S, W * S), np.float32)
    shades = (44, -16, 12, -28, 52, -6, 22, -20)
    for dx, add, cut, (mx, my) in letters():
        def moved(points):
            return [((x + dx) * S, y * S) for x, y in points]

        one = Image.new("L", size, 0)
        pen = ImageDraw.Draw(one)
        for part in add:
            pen.polygon(moved(part), fill=255)
        # round the outside corners; the cut-outs keep their shape
        one = one.filter(ImageFilter.GaussianBlur(CORNERS * S)).point(lambda v: 255 if v > 127 else 0)
        pen = ImageDraw.Draw(one)
        for part in cut:
            pen.polygon(moved(part), fill=0)
        mask = ImageChops.lighter(mask, one)
        # folded-paper shading: a fan of triangles around the middle of the letter
        layer = Image.new("L", size, 128)
        fan = ImageDraw.Draw(layer)
        ring = moved(arc(mx, my, 260, -112.5, 247.5, 4))
        middle = moved([(mx, my)])[0]
        for i in range(8):
            fan.polygon([middle, ring[i], ring[i + 1]], fill=128 + shades[i])
        facets = np.where(np.array(one) > 0, np.array(layer, np.float32) - 128, facets)
    rgb = np.clip(gradient(violet, teal, coral) + facets[..., None] * strength, 0, 255)
    big = Image.fromarray(np.dstack([rgb, np.array(mask, np.float32)]).astype(np.uint8), "RGBA")
    return big.convert("RGBa").resize((W, H), Image.LANCZOS).convert("RGBA")


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "assets"
    for name, colours in THEMES.items():
        draw(*colours).save(out / f"wordmark_{name}.png")
        print(out / f"wordmark_{name}.png")
