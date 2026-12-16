"""Building blocks for the "calm ledger" mockups. Plain HTML strings, no dependencies.

The values are the ones in docs/REDESIGN.md. The numbers shown in the pages are made up.
"""

BG, CARD, INK, MUTED = "#F6F5F1", "#FFFFFF", "#1C1B19", "#6B6860"
GREEN, DARK, MINT = "#2F5D50", "#1F3B34", "#C9E4D9"
ORANGE, BLUE, LINE, TRACK, SOFT = "#B4541A", "#3C6E9E", "#DDD9D0", "#ECEAE4", "#E3ECE8"
AMBER = "#D08A4B"
NUM = "font-family: 'Space Grotesk', Inter, sans-serif"

# soft tile colours: background, icon colour
TONES = {
    "green": ("#E3ECE8", GREEN),
    "orange": ("#F6E4D8", ORANGE),
    "blue": ("#E0E8F1", BLUE),
    "grey": ("#ECEAE4", "#4A4740"),
    "amber": ("#F5E8D3", "#9A6320"),
}

_ICONS = {
    "home": '<path d="M3 10.5L12 3l9 7.5"></path><path d="M5 9.5V21h14V9.5"></path>',
    "card": '<rect x="3" y="6" width="18" height="13" rx="2.5"></rect><path d="M3 10h18"></path>',
    "plus": '<path d="M12 5v14M5 12h14"></path>',
    "tasks": '<path d="M9 6h11M9 12h11M9 18h11"></path><path d="M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2"></path>',
    "fork": '<path d="M7 3v8a3 3 0 0 0 6 0V3M10 3v18"></path><path d="M17 3c-1.5 2-2 4-2 7h4V3h-2zM19 10v11"></path>',
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"></path><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"></path>',
    "check": '<path d="M5 12l5 5L20 7"></path>',
    "cart": '<path d="M3 4h2l2.4 11h11l2-8H6.2"></path><circle cx="9" cy="19.5" r="1"></circle><circle cx="17" cy="19.5" r="1"></circle>',
    "coffee": '<path d="M4 8h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5V8z"></path><path d="M17 10h2a2 2 0 0 1 0 4h-2"></path>',
    "wifi": '<path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"></path><circle cx="12" cy="19" r="1"></circle>',
    "game": '<rect x="2" y="7" width="20" height="11" rx="4"></rect><path d="M7 12h4M9 10v4"></path><circle cx="16" cy="11.5" r="1"></circle><circle cx="18" cy="13.5" r="1"></circle>',
    "cal": '<rect x="4" y="5" width="16" height="15" rx="2"></rect><path d="M4 10h16M9 3v4M15 3v4"></path>',
    "down": '<path d="M6 9l6 6 6-6"></path>',
    "right": '<path d="M9 6l6 6-6 6"></path>',
    "left": '<path d="M15 6l-6 6 6 6"></path>',
    "close": '<path d="M6 6l12 12M18 6L6 18"></path>',
    "gear": '<circle cx="12" cy="12" r="3"></circle><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"></path>',
    "user": '<circle cx="12" cy="8" r="4"></circle><path d="M4 21a8 8 0 0 1 16 0"></path>',
    "users": '<circle cx="9" cy="8" r="3.5"></circle><path d="M2.5 20a6.5 6.5 0 0 1 13 0"></path><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5a6.5 6.5 0 0 1 3.5 5.5"></path>',
    "sync": '<path d="M20 11a8 8 0 0 0-14-4M4 4v4h4"></path><path d="M4 13a8 8 0 0 0 14 4M20 20v-4h-4"></path>',
    "globe": '<circle cx="12" cy="12" r="9"></circle><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"></path>',
    "palette": '<path d="M12 3a9 9 0 1 0 0 18c1.5 0 2-1 1.5-2.2-.6-1.4.3-2.8 1.9-2.8H18a3 3 0 0 0 3-3c0-5-4-10-9-10z"></path><circle cx="8" cy="11" r="1"></circle><circle cx="12" cy="7.5" r="1"></circle><circle cx="16" cy="11" r="1"></circle>',
    "download": '<path d="M12 4v11M7 11l5 5 5-5M4 20h16"></path>',
    "shield": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z"></path>',
    "piggy": '<path d="M5 11a7 6 0 0 1 13-2l3 1v4l-2 .5-1 3h-3l-.5-1.5h-4L9 17.5H6l-1-3C3.5 13.5 3 12.5 5 11z"></path><circle cx="15.5" cy="10.5" r=".6"></circle>',
    "heart": '<path d="M12 20s-8-5-8-11a4.5 4.5 0 0 1 8-2.5A4.5 4.5 0 0 1 20 9c0 6-8 11-8 11z"></path>',
    "scale": '<rect x="3" y="4" width="18" height="16" rx="3"></rect><path d="M8 9a4 4 0 0 1 8 0M12 9l2-2"></path>',
    "flame": '<path d="M12 21c-4 0-7-2.8-7-6.5 0-3 2-4.5 3-7 1.5 1 2 2 2.5 3 .5-3 2-5.5 4-7.5 1 4 4.5 6 4.5 11.5 0 3.7-3 6.5-7 6.5z"></path>',
    "run": '<circle cx="14" cy="4.5" r="1.8"></circle><path d="M9 21l3-6 3 2v4M12 15l-1-5 4 1 2 3M9 10l3-3"></path>',
    "search": '<circle cx="11" cy="11" r="6.5"></circle><path d="M20 20l-4-4"></path>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"></path>',
    "repeat": '<path d="M17 3l3 3-3 3M4 11V9a3 3 0 0 1 3-3h13M7 21l-3-3 3-3M20 13v2a3 3 0 0 1-3 3H4"></path>',
    "clock": '<circle cx="12" cy="12" r="9"></circle><path d="M12 7v5l3 2"></path>',
    "lock": '<rect x="5" y="11" width="14" height="9" rx="2"></rect><path d="M8 11V8a4 4 0 0 1 8 0v3"></path>',
    "star": '<path d="M12 3l2.7 5.6 6.1.8-4.5 4.2 1.1 6-5.4-3-5.4 3 1.1-6L3.2 9.4l6.1-.8L12 3z"></path>',
    "chart": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"></path>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"></path>',
    "note": '<path d="M6 3h9l4 4v14H6V3z"></path><path d="M9 12h7M9 16h5"></path>',
    "pin": '<path d="M12 21v-7M8 3h8l-1 6 3 4H6l3-4-1-6z"></path>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"></rect><path d="M5 11a7 7 0 0 0 14 0M12 18v3"></path>',
    "pill": '<rect x="3" y="9" width="18" height="6" rx="3" transform="rotate(-35 12 12)"></rect><path d="M9.5 8.5l6 6"></path>',
    "bus": '<rect x="4" y="4" width="16" height="13" rx="3"></rect><path d="M4 11h16M7 20v-3M17 20v-3"></path>',
    "bag": '<path d="M5 8h14l1 12H4L5 8z"></path><path d="M9 8a3 3 0 0 1 6 0"></path>',
    "bulb": '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.3 1 2.1h5c0-.8.4-1.6 1-2.1A6 6 0 0 0 12 3z"></path>',
    "film": '<rect x="3" y="4" width="18" height="16" rx="2"></rect><path d="M8 4v16M16 4v16M3 9h5M16 9h5M3 15h5M16 15h5"></path>',
    "dots": '<circle cx="5" cy="12" r="1.3"></circle><circle cx="12" cy="12" r="1.3"></circle><circle cx="19" cy="12" r="1.3"></circle>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16v4zM13 7l4 4"></path>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3A4 4 0 0 0 11 18.7l1-1"></path>',
}


def svg(name, size=20, color="currentColor", sw=1.8):
    return (f'<svg aria-hidden="true" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">{_ICONS[name]}</svg>')


HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Daylo — {title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap" rel="stylesheet">
<style>
html{{background:#D9D6CE}}
body{{margin:0}}
a{{color:#2F5D50}}a:hover{{color:#1F4238}}
button,input{{font-family:inherit}}
</style>
</head>
<body>
"""


def page(title, body, width=390, height=844, bg=BG, justify=""):
    frame = (f'<div style="width: {width}px; height: {height}px; box-sizing: border-box; background: {bg}; '
             f"font-family: Inter, system-ui, sans-serif; color: {INK}; display: flex; flex-direction: column; "
             f'position: relative; overflow: hidden{justify}">\n{body}\n</div>\n</body>\n</html>\n')
    return HEAD.format(title=title) + frame


# ---- bars and headers ----------------------------------------------------------------------------
def bell(count=3):
    badge = (f'<span style="position: absolute; top: 6px; right: 6px; min-width: 16px; height: 16px; border-radius: 8px; '
             f'background: {ORANGE}; color: #FFFFFF; font-size: 10px; font-weight: 700; display: flex; '
             f'align-items: center; justify-content: center">{count}</span>') if count else ""
    return (f'<button aria-label="Notifications" style="position: relative; width: 44px; height: 44px; border-radius: 22px; '
            f'border: none; background: #FFFFFF; display: flex; align-items: center; justify-content: center; '
            f'box-shadow: 0 1px 2px rgba(28,27,25,0.06)">{svg("bell")}{badge}</button>')


def avatar(letter="A", colour=BLUE):
    return (f'<button aria-label="Switch user" style="width: 44px; height: 44px; border-radius: 22px; border: none; '
            f'background: {colour}; color: #FFFFFF; font-weight: 700; font-size: 15px">{letter}</button>')


def header(title, sub="", right=""):
    sub_html = f'<div style="font-size: 13px; color: {MUTED}; font-weight: 500">{sub}</div>' if sub else ""
    return (f'<div style="padding: 20px 20px 0; display: flex; align-items: center; justify-content: space-between">'
            f'<div style="display: flex; flex-direction: column; gap: 2px">{sub_html}'
            f'<div style="{NUM}; font-size: 26px; font-weight: 700; letter-spacing: -0.5px">{title}</div></div>'
            f'<div style="display: flex; align-items: center; gap: 8px">{right}</div></div>')


def back_header(title, right=""):
    """Header of a page opened from somewhere else: back arrow, title."""
    return (f'<div style="padding: 16px 12px 0; display: flex; align-items: center; gap: 4px">'
            f'<button aria-label="Back" style="width: 44px; height: 44px; border-radius: 22px; border: none; '
            f'background: transparent; display: flex; align-items: center; justify-content: center">{svg("left", 22)}</button>'
            f'<div style="{NUM}; font-size: 22px; font-weight: 700; letter-spacing: -0.4px; flex: 1">{title}</div>{right}</div>')


def period_button(text="Dec 1 – Dec 31"):
    return (f'<button style="height: 44px; padding: 0 16px; border-radius: 22px; border: none; background: #FFFFFF; '
            f'font-size: 14px; font-weight: 600; color: {INK}; display: flex; align-items: center; gap: 6px; '
            f'box-shadow: 0 1px 2px rgba(28,27,25,0.06)">{text}{svg("down", 16)}</button>')


def pills(items, active):
    out = []
    for name in items:
        on = name == active
        style = (f"background: {INK}; color: {BG}; border: 1px solid {INK}; font-weight: 600" if on
                 else f"background: transparent; color: #4A4740; border: 1px solid {LINE}; font-weight: 500")
        out.append(f'<button style="height: 40px; padding: 0 18px; border-radius: 20px; font-size: 14px; flex: none; {style}">{name}</button>')
    return f'<div style="display: flex; gap: 8px; padding: 14px 16px 0; overflow: hidden">{"".join(out)}</div>'


def nav(active):
    def link(key, label, icon):
        on = key == active
        colour, weight, sw = (GREEN, 700, 2) if on else (MUTED, 500, 1.8)
        cur = ' aria-current="page"' if on else ""
        return (f'<a href="#"{cur} style="width: 56px; display: flex; flex-direction: column; align-items: center; gap: 3px; '
                f'text-decoration: none; color: {colour}; font-size: 11px; font-weight: {weight}">{svg(icon, 22, sw=sw)}{label}</a>')
    add = (f'<button aria-label="Add" style="width: 56px; height: 56px; border-radius: 20px; border: none; background: {GREEN}; '
           f'display: flex; align-items: center; justify-content: center; box-shadow: 0 6px 16px rgba(47,93,80,0.35)">'
           f'{svg("plus", 26, "#FFFFFF", 2.4)}</button>')
    return (f'<nav aria-label="Sections" style="height: 84px; box-sizing: border-box; padding: 8px 18px 22px; background: #FFFFFF; '
            f'border-top: 1px solid {TRACK}; display: flex; align-items: center; justify-content: space-between">'
            f'{link("today", "Today", "home")}{link("money", "Money", "card")}{add}'
            f'{link("tasks", "Tasks", "tasks")}{link("food", "Food", "fork")}</nav>')


def scroll(inner, gap=12, top=18):
    return (f'<div style="flex: 1; overflow: hidden; padding: {top}px 16px 0; display: flex; flex-direction: column; '
            f'gap: {gap}px">{inner}</div>')


# ---- cards and rows ------------------------------------------------------------------------------
def card(inner, pad="16px", gap=12, radius=22):
    return (f'<div style="background: #FFFFFF; border-radius: {radius}px; padding: {pad}; display: flex; '
            f'flex-direction: column; gap: {gap}px">{inner}</div>')


def title_row(title, link=""):
    right = f'<a href="#" style="font-size: 13px; font-weight: 600; text-decoration: none">{link}</a>' if link else ""
    return (f'<div style="display: flex; justify-content: space-between; align-items: center">'
            f'<div style="font-weight: 700; font-size: 15px">{title}</div>{right}</div>')


def hero(label, big, of="", status="", bar=None, left="", right="", big_size=52):
    top = (f'<div style="display: flex; justify-content: space-between; align-items: center">'
           f'<div style="font-size: 13px; font-weight: 500; color: #C9D8D2">{label}</div>')
    if status:
        top += (f'<div style="font-size: 12px; font-weight: 600; color: {DARK}; background: {MINT}; padding: 4px 10px; '
                f'border-radius: 999px">{status}</div>')
    top += "</div>"
    of_html = f'<div style="font-size: 14px; color: #C9D8D2">{of}</div>' if of else ""
    figure = (f'<div style="display: flex; align-items: baseline; gap: 8px"><div style="{NUM}; font-size: {big_size}px; '
              f'font-weight: 700; letter-spacing: -1.5px; line-height: 1">{big}</div>{of_html}</div>')
    bar_html = (f'<div style="height: 8px; border-radius: 4px; background: rgba(246,245,241,0.16); overflow: hidden">'
                f'<div style="width: {bar}%; height: 100%; background: #9FD3BE; border-radius: 4px"></div></div>') if bar is not None else ""
    foot = (f'<div style="display: flex; justify-content: space-between; font-size: 12.5px; color: #C9D8D2">'
            f'<span>{left}</span><span>{right}</span></div>') if (left or right) else ""
    return (f'<div style="background: {DARK}; color: {BG}; border-radius: 24px; padding: 20px; display: flex; '
            f'flex-direction: column; gap: 14px">{top}{figure}{bar_html}{foot}</div>')


def stat3(items):
    cells = "".join(
        f'<div style="background: #FFFFFF; border-radius: 18px; padding: 12px; display: flex; flex-direction: column; gap: 4px">'
        f'<div style="font-size: 11.5px; color: {MUTED}; font-weight: 500">{a}</div>'
        f'<div style="{NUM}; font-size: 18px; font-weight: 600">{b}</div></div>' for a, b in items)
    return f'<div style="display: grid; grid-template-columns: repeat({len(items)}, minmax(0, 1fr)); gap: 8px">{cells}</div>'


def tile(icon, tone="green", size=40):
    bg, fg = TONES[tone]
    return (f'<div style="width: {size}px; height: {size}px; border-radius: 14px; background: {bg}; color: {fg}; '
            f'display: flex; align-items: center; justify-content: center; flex: none">{svg(icon, 20)}</div>')


def item(icon, tone, title, sub, right, right_sub="", right_colour=INK):
    rs = f'<div style="font-size: 11.5px; color: {MUTED}">{right_sub}</div>' if right_sub else ""
    return (f'<div style="display: flex; align-items: center; gap: 12px; min-height: 56px">{tile(icon, tone)}'
            f'<div style="flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px">'
            f'<div style="font-size: 15px; font-weight: 600">{title}</div>'
            f'<div style="font-size: 12.5px; color: {MUTED}">{sub}</div></div>'
            f'<div style="text-align: right; display: flex; flex-direction: column; gap: 2px">'
            f'<div style="{NUM}; font-size: 15.5px; font-weight: 600; color: {right_colour}">{right}</div>{rs}</div></div>')


def list_card(rows):
    sep = f'<div style="height: 1px; background: {TRACK}; margin-left: 52px"></div>'
    return card(sep.join(rows), pad="4px 14px", gap=0, radius=22)


def day_label(label, total=""):
    return (f'<div style="display: flex; justify-content: space-between; padding: 6px 4px 0; font-size: 12.5px; '
            f'font-weight: 700; letter-spacing: 0.3px; color: {MUTED}; text-transform: uppercase">'
            f'<span>{label}</span><span>{total}</span></div>')


def check(done=False, size=22):
    if done:
        return (f'<div style="width: {size}px; height: {size}px; border-radius: {size // 2}px; background: {GREEN}; flex: none; '
                f'display: flex; align-items: center; justify-content: center">{svg("check", 13, "#FFFFFF", 3)}</div>')
    return f'<div style="width: {size}px; height: {size}px; border-radius: {size // 2}px; border: 2px solid #B8B4AA; flex: none"></div>'


def chip(text, on=False, dashed=False, icon="", warn=False):
    if on:
        style = f"border: 1px solid {GREEN}; background: {SOFT}; color: {DARK}; font-weight: 600"
    elif dashed:
        style = f"border: 1px dashed #C9C5BB; background: transparent; color: #4A4740; font-weight: 500"
    elif warn:
        style = f"border: 1px solid #E6C3AA; background: #F6E4D8; color: {ORANGE}; font-weight: 600"
    else:
        style = f"border: 1px solid {LINE}; background: #FFFFFF; color: {INK}; font-weight: 500"
    ico = svg(icon, 16) if icon else ""
    return (f'<button style="height: 40px; padding: 0 14px; border-radius: 20px; {style}; font-size: 13.5px; display: flex; '
            f'align-items: center; gap: 6px; flex: none">{ico}{text}</button>')


def chips(*items):
    return f'<div style="display: flex; flex-wrap: wrap; gap: 8px">{"".join(items)}</div>'


def small_chip(text, on=False):
    style = (f"border: 1px solid {LINE}; background: #FFFFFF; color: {INK}; font-weight: 500" if not on
             else f"border: 1px solid {GREEN}; background: {SOFT}; color: {DARK}; font-weight: 600")
    return f'<button style="height: 34px; padding: 0 12px; border-radius: 17px; {style}; font-size: 13px; flex: none">{text}</button>'


def segmented(options, active, radius=14):
    cells = "".join(
        f'<button style="height: 38px; border-radius: {radius - 3}px; border: none; font-size: 13.5px; '
        + (f"background: #FFFFFF; font-weight: 700; color: {INK}; box-shadow: 0 1px 2px rgba(28,27,25,0.08)" if o == active
           else "background: transparent; font-weight: 500; color: #4A4740") + f'">{o}</button>' for o in options)
    return (f'<div role="tablist" style="display: grid; grid-template-columns: repeat({len(options)}, minmax(0, 1fr)); gap: 4px; '
            f'background: {TRACK}; border-radius: {radius}px; padding: 4px">{cells}</div>')


def bar(pct, colour=GREEN, h=6):
    return (f'<div style="height: {h}px; border-radius: {h // 2}px; background: {TRACK}"><div style="width: {pct}%; height: 100%; '
            f'border-radius: {h // 2}px; background: {colour}"></div></div>')


def field(label, value, hint="", big=False, placeholder=False):
    colour = "#9C988E" if placeholder else INK
    h = f'<div style="font-size: 11.5px; color: {MUTED}; padding-left: 4px">{hint}</div>' if hint else ""
    return (f'<div style="display: flex; flex-direction: column; gap: 6px"><div style="font-size: 12px; font-weight: 600; '
            f'color: {MUTED}; padding-left: 4px">{label}</div><div style="height: 48px; box-sizing: border-box; border-radius: 14px; '
            f'border: 1px solid {LINE}; background: #FFFFFF; padding: 0 14px; font-size: 15px; color: {colour}; display: flex; '
            f'align-items: center">{value}</div>{h}</div>')


def primary(text, colour=GREEN):
    return (f'<button style="height: 54px; border-radius: 16px; border: none; background: {colour}; color: #FFFFFF; '
            f'font-size: 16px; font-weight: 700">{text}</button>')


def outline_btn(text, colour=GREEN):
    return (f'<button style="height: 50px; border-radius: 16px; border: 1px solid {colour}; background: transparent; '
            f'color: {colour}; font-size: 15px; font-weight: 700">{text}</button>')


def text_buttons(*labels, colour=GREEN):
    return ('<div style="display: flex; justify-content: center; gap: 28px">' + "".join(
        f'<button style="height: 40px; border: none; background: transparent; font-size: 13.5px; font-weight: 600; color: {colour}">{x}</button>'
        for x in labels) + "</div>")


def sheet(inner, title="", scrim="#5E5C57"):
    """A bottom sheet over a dimmed screen. `inner` is the sheet's content."""
    head = (f'<div style="{NUM}; font-size: 20px; font-weight: 700; letter-spacing: -0.3px">{title}</div>') if title else ""
    body = (f'<div style="background: {BG}; border-radius: 28px 28px 0 0; padding: 10px 18px 26px; display: flex; '
            f'flex-direction: column; gap: 14px"><div style="width: 40px; height: 5px; border-radius: 3px; background: #CFCBC2; '
            f'align-self: center"></div>{head}{inner}</div>')
    return body


def sheet_page(title, inner, heading=""):
    return page(title, sheet(inner, heading), bg="#5E5C57", justify="; justify-content: flex-end")


def section_label(text):
    return f'<div style="font-size: 12px; font-weight: 700; letter-spacing: 0.3px; color: {MUTED}; text-transform: uppercase; padding: 4px 4px 0">{text}</div>'


def setting_row(icon, title, value="", tone="grey", danger=False):
    colour = ORANGE if danger else INK
    val = f'<div style="font-size: 13px; color: {MUTED}">{value}</div>' if value else ""
    return (f'<div style="display: flex; align-items: center; gap: 12px; min-height: 56px">{tile(icon, tone, 36)}'
            f'<div style="flex: 1; font-size: 15px; font-weight: 500; color: {colour}">{title}</div>{val}'
            f'<span style="color: #B8B4AA">{svg("right", 18)}</span></div>')


def toggle(on=True):
    bg, x = (GREEN, 22) if on else ("#CFCBC2", 2)
    return (f'<div style="width: 46px; height: 26px; border-radius: 13px; background: {bg}; position: relative; flex: none">'
            f'<div style="position: absolute; top: 2px; left: {x}px; width: 22px; height: 22px; border-radius: 11px; background: #FFFFFF; '
            f'box-shadow: 0 1px 2px rgba(0,0,0,0.2)"></div></div>')


def switch_row(title, note="", on=True):
    n = f'<div style="font-size: 12px; color: {MUTED}">{note}</div>' if note else ""
    return (f'<div style="display: flex; align-items: center; gap: 12px; min-height: 52px"><div style="flex: 1; display: flex; '
            f'flex-direction: column; gap: 2px"><div style="font-size: 15px; font-weight: 500">{title}</div>{n}</div>{toggle(on)}</div>')


def ring(pct, label, sub, size=150, colour=GREEN):
    """A circular gauge with the number in the middle."""
    r = 62
    circ = 2 * 3.14159 * r
    dash = circ * pct / 100
    return (f'<div style="position: relative; width: {size}px; height: {size}px"><svg width="{size}" height="{size}" viewBox="0 0 150 150">'
            f'<circle cx="75" cy="75" r="{r}" fill="none" stroke="{TRACK}" stroke-width="12"></circle>'
            f'<circle cx="75" cy="75" r="{r}" fill="none" stroke="{colour}" stroke-width="12" stroke-linecap="round" '
            f'stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 75 75)"></circle></svg>'
            f'<div style="position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; '
            f'justify-content: center"><div style="{NUM}; font-size: 28px; font-weight: 700; letter-spacing: -0.8px">{label}</div>'
            f'<div style="font-size: 12px; color: {MUTED}">{sub}</div></div></div>')
