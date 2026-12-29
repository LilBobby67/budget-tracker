"""TEMPORARY, test branch only: does the real Android build shrink and turn task photos?"""
import io
import os


def run(folder: str) -> None:
    lines = []
    try:
        import PIL
        from PIL import Image

        from budget_data_manager import shrink_photo

        lines.append(f"Pillow {PIL.__version__}")

        def made(kind, size, mode="RGB", **extra):
            out = io.BytesIO()
            Image.effect_noise(size, 40).convert(mode).save(out, kind, **extra)
            return out.getvalue()

        def check(name, raw, ext, size):
            got = shrink_photo(raw)
            seen = (got[1], Image.open(io.BytesIO(got[0])).size) if got else None
            good = seen == (ext, size)
            lines.append(f"{'ok' if good else 'BAD'} {name}: {len(raw)} -> {len(got[0]) if got else 0} bytes, {seen}")
            return good

        turned = Image.Exif()
        turned[0x0112] = 6  # "rotate a quarter turn", as phone cameras write it
        results = [
            check("camera JPEG, turned", made("JPEG", (4000, 3000), exif=turned.tobytes()), "jpg", (1200, 1600)),
            check("PNG with transparency", made("PNG", (2000, 1000), "RGBA"), "png", (1600, 800)),
            check("WebP", made("WEBP", (2000, 1000)), "jpg", (1600, 800)),
            check("GIF", made("GIF", (2000, 1000)), "jpg", (1600, 800)),
        ]
        lines.append("PHOTO_CHECK " + ("OK" if all(results) else "FAIL"))
    except Exception as err:
        lines.append(f"PHOTO_CHECK FAIL {err!r}")
    text = "\n".join(lines)
    print(text, flush=True)
    with open(os.path.join(folder, "photo_check.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
