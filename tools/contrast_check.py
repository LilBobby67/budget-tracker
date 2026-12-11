"""Build every screen of both apps in every theme and list text that is hard to read.

    python tools/demo.py              once, to make the sample data (close the window again)
    python tools/contrast_check.py    takes several minutes; an optional number sets the limit (3.5)

Covers the screens and the windows that clickable things open. It does not measure text drawn inside
charts, icons, disabled or hovered controls, or toasts.
"""
import collections
import dataclasses
import inspect
import os
import shutil
import sys
import tempfile
from unittest.mock import MagicMock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.chdir(REPO)

import flet as ft  # noqa: E402

import budget_data_manager as bdm  # noqa: E402
import updater  # noqa: E402
import budget_desktop_ui  # noqa: E402
import flet_app  # noqa: E402

updater.check_latest = lambda *a, **k: dict(version="0.0.1")
LIMIT = float(sys.argv[1]) if len(sys.argv) > 1 else 3.5
SEED = os.path.join(tempfile.gettempdir(), "budget-demo4-pc")
WORK = os.path.join(tempfile.gettempdir(), "budget-contrast-check")
if not os.path.isdir(SEED):
    sys.exit("No sample data yet: run python tools/demo.py once first.")


def rgba(color):
    if not isinstance(color, str):
        color = getattr(color, "value", None)
    if not color:
        return None
    alpha = 1.0
    if "," in color:
        color, a = color.split(",")
        alpha = float(a)
    named = {"white": "#FFFFFF", "black": "#000000", "transparent": "#00000000"}
    color = named.get(color.lower(), color)
    if not color.startswith("#"):
        return None
    h = color[1:]
    if len(h) == 8:
        alpha *= int(h[:2], 16) / 255
        h = h[2:]
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def over(top, under):
    r, g, b, a = top
    return tuple(round(v * a + u * (1 - a)) for v, u in zip((r, g, b), under))


def lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def ratio(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def hexed(c):
    return "#%02X%02X%02X" % c[:3]


found = collections.defaultdict(set)  # (app, where, fg, bg) -> themes and sample texts


def audit(node, bg, fg, ctx, seen):
    """``bg``: colour behind; ``fg``: colour text inherits."""
    if isinstance(node, (list, tuple)):
        for item in node:
            audit(item, bg, fg, ctx, seen)
        return
    if not isinstance(node, ft.BaseControl) or id(node) in seen:
        return
    seen.add(id(node))
    if getattr(node, "visible", True) is False or getattr(node, "disabled", False) is True:
        return
    if (getattr(node, "opacity", 1.0) or 1.0) < 1:
        return
    name = type(node).__name__
    p = ctx["p"]
    own = rgba(getattr(node, "bgcolor", None))
    style = getattr(node, "style", None)
    if own is None and name.endswith("Button") and style is not None:
        own = rgba(style.bgcolor) if not isinstance(style.bgcolor, dict) else None
    if name == "FilledButton":
        own = own or rgba(p["primary"])
        fg = rgba(getattr(node, "color", None)) or rgba(bdm.contrast_text_for_bg(p["primary"]))
    elif name in ("OutlinedButton", "TextButton"):
        fg = rgba(getattr(node, "color", None)) or rgba(p["primary_text"])
    elif name == "FilledTonalButton":
        fg = rgba(p["text"])
        own = own or rgba(p["surface_alt"])
    if name.endswith("Button") and style is not None and style.color is not None and not isinstance(style.color, dict):
        fg = rgba(style.color)
    if own is not None and name not in ("ProgressBar", "ProgressRing", "NavigationBar", "Switch"):
        bg = over(own, bg)
    if name == "Text" and isinstance(node, ft.Text):
        value = node.value or ""
        color = rgba(node.color) or (rgba(node.style.color) if node.style and node.style.color else None) or fg
        if value.strip() and any(ch.isalnum() for ch in value):
            shown = over(color, bg)
            r = ratio(shown, bg)
            if r < LIMIT:
                key = (ctx["app"], ctx["where"].split(":")[0], hexed(shown), hexed(bg))
                found[key].add((ctx["theme"], value[:40], round(r, 2)))
    for field in dataclasses.fields(node):
        if field.name not in ("parent", "page"):
            audit(getattr(node, field.name, None), bg, fg, ctx, seen)


def walk(node, seen=None):
    seen = set() if seen is None else seen
    if isinstance(node, (list, tuple)):
        for item in node:
            yield from walk(item, seen)
    elif isinstance(node, ft.BaseControl) and id(node) not in seen:
        seen.add(id(node))
        yield node
        for field in dataclasses.fields(node):
            if field.name not in ("parent", "page"):
                yield from walk(getattr(node, field.name, None), seen)


def fake_page(platform):
    page = MagicMock()
    page.controls, page.services, page.overlay, page.dialogs = [], [], [], []
    page.platform = platform
    page.web = False
    page.width, page.height = (420, 860) if platform == ft.PagePlatform.ANDROID else (1380, 840)
    page.add = lambda *c: page.controls.extend(c)
    page.show_dialog = page.dialogs.append
    page.pop_dialog = lambda: page.dialogs.pop() if page.dialogs else None
    page._budget_fx_busy = False
    page.appbar = page.navigation_bar = page.floating_action_button = None
    return page


def call(control, handler):
    event = MagicMock()
    event.control = control
    try:
        if inspect.iscoroutinefunction(handler):
            return
        handler(event) if handler.__code__.co_argcount else handler()
    except Exception:  # a handler that needs a real window: nothing to look at
        pass


def look(page, ctx):
    p = ctx["p"]
    base, text = rgba(p["bg"])[:3], rgba(p["text"])
    seen = set()
    for part in (page.controls, page.appbar):
        audit(part, base, text, ctx, seen)
    for dialog in page.dialogs:
        under = over(rgba(getattr(dialog, "bgcolor", None)) or rgba(p["surface"]), base)
        audit(dialog, under, text, ctx, seen)


def dialogs_from(page, ctx, roots, depth, done):
    """Press everything pressable once, and read whatever window it opens."""
    for control in list(walk(roots())):
        handler = getattr(control, "on_click", None) or getattr(control, "on_tap", None)
        code = getattr(handler, "__code__", None)
        if not code:
            continue
        label = " ".join(str(c.value) for c in walk(control) if isinstance(c, ft.Text) and c.value)[:30]
        key = (code.co_filename, code.co_firstlineno, label if depth else "")
        if key in done or {"switch_section", "switch_tab"} & set(code.co_freevars):
            continue
        done.add(key)
        before = len(page.dialogs)
        call(control, handler)
        if len(page.dialogs) > before:
            look(page, ctx)
            if depth < 2:
                top = page.dialogs[-1]
                dialogs_from(page, ctx, lambda: [top], depth + 1, done)
            del page.dialogs[before:]


def run(app, platform, theme, dark):
    data = WORK
    shutil.rmtree(data, ignore_errors=True)
    shutil.copytree(SEED, data)
    bdm.resolve_storage_dir = lambda is_mobile=False: data
    manager = bdm.BudgetDataManager(base_dir=data)
    manager.set_color_theme(theme, appearance_mode="Dark" if dark else "Light")
    page = fake_page(platform)
    app.main(page)
    page.dialogs.clear()
    from ui_kit import refine_palette
    p = refine_palette(bdm.resolve_theme_palette(theme, dark))
    ctx = {"app": app.__name__, "theme": f"{theme}/{'dark' if dark else 'light'}", "p": p, "where": "start"}
    done = set()

    def handler_for(key):
        for c in walk([page.controls, page.appbar]):
            h = getattr(c, "on_click", None)
            code = getattr(h, "__code__", None)
            if code and "switch_section" in code.co_freevars and h.__defaults__ == (key,):
                return c, h
        return None

    screens = 0
    for section in ("finance", "todo", "food"):
        hit = handler_for(section)
        if hit:
            call(*hit)
        if platform == ft.PagePlatform.ANDROID:
            bar = page.navigation_bar
            count = len(bar.destinations) if bar else 1
            for index in range(count):
                if bar:
                    bar = page.navigation_bar
                    bar.selected_index = index
                    event = MagicMock()
                    event.control = bar
                    try:
                        bar.on_change(event)
                    except Exception:
                        pass
                ctx["where"] = f"{section} tab {index}"
                look(page, ctx)
                screens += 1
                dialogs_from(page, ctx, lambda: [page.controls, page.appbar, page.floating_action_button], 0, done)
        else:
            tabs = {}
            for c in walk([page.controls]):
                h = getattr(c, "on_click", None)
                code = getattr(h, "__code__", None)
                if code and "switch_tab" in code.co_freevars and h.__defaults__:
                    tabs[h.__defaults__[0]] = (c, h)
            for index, (c, h) in sorted(tabs.items()):
                call(c, h)
                ctx["where"] = f"{section} tab {index}"
                look(page, ctx)
                screens += 1
                dialogs_from(page, ctx, lambda: [page.controls], 0, done)
    return screens


combos = [(theme, dark) for theme in bdm.COLOR_THEME_ORDER for dark in (False, True)]
for app, platform in ((budget_desktop_ui, ft.PagePlatform.WINDOWS), (flet_app, ft.PagePlatform.ANDROID)):
    for theme, dark in combos:
        count = run(app, platform, theme, dark)
    print(app.__name__, "screens per theme:", count)

print(f"{len(found)} colour pairs under {LIMIT}:1")
grouped = collections.defaultdict(list)
for (app, where, fg, bg), hits in found.items():
    grouped[(app, where.split()[0])].append((min(h[2] for h in hits), fg, bg, len({h[0] for h in hits}), sorted({h[1] for h in hits})[:4]))
for key, rows in sorted(grouped.items()):
    # one line per set of words, with the worst case
    words = collections.defaultdict(list)
    for worst, fg, bg, themes, sample in rows:
        words[tuple(sample)[:2]].append((worst, fg, bg))
    print("\n##", *key)
    for sample, cases in sorted(words.items(), key=lambda kv: min(kv[1]))[:40]:
        worst, fg, bg = min(cases)
        print(f"  {worst:>4} {fg} on {bg} x{len(cases)}  {' | '.join(sample)}")

