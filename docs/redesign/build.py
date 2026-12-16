"""Writes every mockup page and its picture. Run from this folder: python build.py [name ...]

Pictures are made with Microsoft Edge in headless mode (the fonts load from Google Fonts, so it needs a connection).
"""
import subprocess
import sys
from pathlib import Path

from kit import *  # noqa: F401,F403
import phone_pages

HERE = Path(__file__).resolve().parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def shot(name, width, height):
    html = HERE / f"{name}.html"
    png = HERE / f"{name}.png"
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                    f"--window-size={width},{height}", "--virtual-time-budget=6000", f"--screenshot={png}", html.as_uri()],
                   check=True, capture_output=True, timeout=120)


ORIGINALS = [("today", "Today", 390, 844), ("money", "Money · Spending", 390, 844), ("add-sheet", "Add · Expense", 390, 844)]


def write_index(pages):
    """overview.html: every screen on one page, phone first, then PC."""
    def figure(name, title, w, h):
        return (f'<a href="{name}.html" style="text-decoration: none; color: inherit; display: flex; flex-direction: column; gap: 8px">'
                f'<img src="{name}.png" alt="{title}" style="width: {w // 2 if w < 1000 else 640}px; border-radius: 14px; box-shadow: 0 2px 12px rgba(28,27,25,0.12)">'
                f'<span style="font-size: 14px; font-weight: 600">{title}</span></a>')
    phone = [(n, t, 390, 844) for n, t, w, h, _ in pages if w == 390]
    pc = [(n, t, w, h) for n, t, w, h, _ in pages if w > 1000]
    def block(heading, items):
        return (f'<h2 style="font-family: Space Grotesk, Inter, sans-serif; font-size: 22px; margin: 36px 0 14px">{heading}</h2>'
                f'<div style="display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-start">{"".join(figure(*i) for i in items)}</div>')
    html = (HEAD.format(title="All screens").replace("</style>", "</style>") +
            '<div style="max-width: 1500px; margin: 0 auto; padding: 32px 28px 60px; font-family: Inter, system-ui, sans-serif; color: #1C1B19">'
            '<h1 style="font-family: Space Grotesk, Inter, sans-serif; font-size: 30px; margin: 0">Daylo · calm ledger concept</h1>'
            '<p style="color: #6B6860; margin: 6px 0 0">Every screen of the app in the proposed look. A concept only; the numbers are made up. Click a picture for its page.</p>'
            + block("Phone", ORIGINALS and [(n, t, w, h) for n, t, w, h in ORIGINALS] + phone) + block("PC", pc) + "</div></body></html>")
    (HERE / "overview.html").write_text(html, encoding="utf8", newline="\n")


def main(only):
    pages = []
    for make in phone_pages.PHONE_PAGES:
        name, title, html = make()
        pages.append((name, title, 390, 844, html))
    try:
        import pc_pages
        for make in pc_pages.PC_PAGES:
            name, title, html = make()
            pages.append((name, title, 1440, 900, html))
    except ImportError:
        pass
    if not only:
        write_index(pages)
    for name, title, w, h, html in pages:
        if only and name not in only:
            continue
        (HERE / f"{name}.html").write_text(html, encoding="utf8", newline="\n")
        shot(name, w, h)
        print("done", name)


if __name__ == "__main__":
    main(set(sys.argv[1:]))
