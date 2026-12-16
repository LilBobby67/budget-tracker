"""The PC screens of the "calm ledger" concept (1440 x 900). Same colours, fonts and pieces as the phone, with a
left side menu instead of the bottom bar. Each function returns (file name, title, html)."""
from kit import *  # noqa: F401,F403

W, H = 1440, 900


def sidebar(active):
    def link(key, label, icon, badge=""):
        on = key == active
        style = f"background: {SOFT}; color: {GREEN}; font-weight: 700" if on else f"background: transparent; color: #4A4740; font-weight: 500"
        b = (f'<span style="margin-left: auto; min-width: 20px; height: 20px; border-radius: 10px; background: {ORANGE}; color: #FFFFFF; font-size: 11px; font-weight: 700; '
             f'display: flex; align-items: center; justify-content: center">{badge}</span>') if badge else ""
        return (f'<a href="#" style="height: 46px; border-radius: 14px; padding: 0 14px; display: flex; align-items: center; gap: 12px; text-decoration: none; font-size: 15px; {style}">'
                f'{svg(icon, 21, sw=2 if on else 1.8)}{label}{b}</a>')
    return (f'<aside style="width: 248px; flex: none; box-sizing: border-box; background: #FFFFFF; border-right: 1px solid {TRACK}; padding: 24px 16px; display: flex; flex-direction: column; gap: 6px">'
            f'<div style="display: flex; align-items: center; gap: 10px; padding: 0 8px 18px"><img src="../../assets/logo_mark.png" alt="" style="height: 38px; width: 38px; object-fit: contain">'
            f'<img src="../../assets/wordmark_on_light.png" alt="Daylo" style="height: 30px"></div>'
            f'<button style="height: 50px; border-radius: 16px; border: none; background: {GREEN}; color: #FFFFFF; font-size: 15px; font-weight: 700; display: flex; align-items: center; '
            f'justify-content: center; gap: 8px; margin-bottom: 12px; box-shadow: 0 6px 16px rgba(47,93,80,0.25)">{svg("plus", 20, "#FFFFFF", 2.4)}Add</button>'
            f'{link("today", "Today", "home")}{link("money", "Money", "card")}{link("tasks", "Tasks", "tasks", "2")}{link("food", "Food", "fork")}'
            f'<div style="flex: 1"></div>'
            f'{link("alerts", "Notifications", "bell", "3")}{link("settings", "Settings", "gear")}'
            f'<div style="display: flex; align-items: center; gap: 10px; padding: 12px 8px 0; border-top: 1px solid {TRACK}; margin-top: 8px">'
            f'<div style="width: 36px; height: 36px; border-radius: 18px; background: {BLUE}; color: #FFFFFF; font-weight: 700; display: flex; align-items: center; justify-content: center; font-size: 14px">A</div>'
            f'<div style="flex: 1"><div style="font-size: 14px; font-weight: 600">Anna</div><div style="font-size: 12px; color: {MUTED}">Switch user</div></div>{svg("down", 16)}</div></aside>')


def frame(active, title, sub, main, right="", extra=""):
    top = (f'<div style="display: flex; align-items: center; justify-content: space-between; padding: 26px 36px 0">'
           f'<div><div style="font-size: 13px; color: {MUTED}; font-weight: 500">{sub}</div><div style="{NUM}; font-size: 32px; font-weight: 700; letter-spacing: -0.7px">{title}</div></div>'
           f'<div style="display: flex; gap: 10px; align-items: center">{right}</div></div>')
    body = (f'<div style="display: flex; flex: 1; min-height: 0">{sidebar(active)}<main style="flex: 1; min-width: 0; display: flex; flex-direction: column">{top}'
            f'<div style="flex: 1; min-height: 0; overflow: hidden; padding: 20px 36px 0; display: flex; flex-direction: column; gap: 16px">{main}</div></main></div>{extra}')
    return body


def pc_page(title, body):
    return page(title, body, W, H).replace("flex-direction: column;", "flex-direction: row;", 1)


def tabs(items, active):
    return pills(items, active).replace("padding: 14px 16px 0", "padding: 0")


def cols(spec, *cells, gap=16, height=""):
    h = f"; height: {height}" if height else ""
    return f'<div style="display: grid; grid-template-columns: {spec}; gap: {gap}px; min-height: 0{h}">{"".join(cells)}</div>'


def col(*cells, gap=16):
    return f'<div style="display: flex; flex-direction: column; gap: {gap}px; min-width: 0">{"".join(cells)}</div>'


MONEY_TABS = ["Spending", "Bills", "Wishlist", "Savings", "Stats"]
SEARCH = (f'<div style="height: 44px; width: 260px; border-radius: 22px; background: #FFFFFF; display: flex; align-items: center; gap: 10px; padding: 0 16px; color: #9C988E; font-size: 14.5px">'
          f'{svg("search", 18)}Search</div>')


def money_frame(active, main):
    right = SEARCH + period_button()
    return pc_page(f"Money · {active}", frame("money", "Money", "Dec 1 – Dec 31 · 16 days to payday", tabs(MONEY_TABS, active) + main, right))


# ---- Today ---------------------------------------------------------------------------------------
def today():
    left = col(
        hero("Left to spend today", "€42.30", "of €58", "On track", 27, "16 days to payday", "€812 spent this period", 72),
        stat3([("Savings", "€1,450"), ("Bills due", "2 · €95"), ("Wants", "€120"), ("Remaining", "€1,123")]),
        card(title_row("Latest spending", "All spending") + "".join([
            item("cart", "green", "Groceries", "Today · Food · Need", "−€12.50"),
            item("coffee", "orange", "Coffee", "Today · Food · Want", "−€3.20"),
            item("wifi", "blue", "Internet", "Dec 14 · Bill · paid", "−€29.99")]), pad="16px 18px", gap=4))
    tasks = card(title_row("Up next", "All tasks") + "".join(
        f'<div style="display: flex; align-items: center; gap: 12px; min-height: 52px">{check(d)}<div style="flex: 1"><div style="font-size: 14.5px; font-weight: 500; {"color: #8A867C; text-decoration: line-through" if d else ""}">{a}</div>'
        + (f'<div style="font-size: 12px; color: {ORANGE if w else MUTED}; font-weight: {600 if w else 400}">{b}</div>' if b else "") + "</div></div>"
        for a, b, d, w in [("Pay internet bill", "Due today · €29.99", False, True), ("Call the dentist", "Reminder 18:00 · Health", False, False),
                           ("Pay car insurance", "Dec 20 · €84.00", False, False), ("Buy paint for the hallway", "", True, False)]), pad="16px 18px", gap=2)
    food = card(
        f'<div style="display: flex; justify-content: space-between; align-items: baseline"><div style="font-weight: 700; font-size: 15px">Food</div><div style="font-size: 13px; color: {MUTED}">'
        f'<span style="{NUM}; font-weight: 600; color: {INK}; font-size: 15px">1,420</span> / 2,100 kcal</div></div>'
        f'<div style="display: flex; gap: 12px"><div style="flex: 1; display: flex; flex-direction: column; gap: 6px"><div style="font-size: 12px; color: {MUTED}">Calories</div>{bar(68)}</div>'
        f'<div style="flex: 1; display: flex; flex-direction: column; gap: 6px"><div style="font-size: 12px; color: {MUTED}">Protein 86 / 120 g</div>{bar(72, BLUE)}</div></div>'
        f'<button style="min-height: 44px; border-radius: 14px; border: 1px dashed #C9C5BB; background: #FAF9F6; font-size: 13.5px; font-weight: 600">How did you feel today?</button>', pad="16px 18px")
    wish = card(title_row("Waiting on the wishlist", "Wishlist") +
                f'<div style="display: flex; align-items: center; gap: 12px">{tile("bag", "green")}<div style="flex: 1"><div style="font-size: 14.5px; font-weight: 600">Winter jacket</div>'
                f'<div style="font-size: 12px; color: {GREEN}; font-weight: 600">Ready to decide</div></div><div style="{NUM}; font-weight: 600">€120.00</div></div>', pad="16px 18px")
    right = col(tasks, food, wish)
    return "pc-today", "PC · Today", pc_page("Today", frame("today", "Today", "Tuesday, Dec 15", cols("1.25fr 1fr", left, right)))


# ---- Money ---------------------------------------------------------------------------------------
def month_cells(selected=None, marks=(), over=(), size=40):
    head = "".join(f'<div style="text-align: center; font-size: 11.5px; font-weight: 600; color: {MUTED}">{d}</div>' for d in "MTWTFSS")
    out = ["<div></div>"]
    for i in range(1, 32):
        sel = i == selected
        bg = f"background: {GREEN}; color: #FFFFFF" if sel else (f"background: #F6E4D8; color: {ORANGE}" if i in over else f"color: {INK}")
        dot = f'<span style="width: 5px; height: 5px; border-radius: 3px; background: {"#FFFFFF" if sel else GREEN}"></span>' if i in marks else '<span style="height: 5px"></span>'
        out.append(f'<div style="height: {size}px; border-radius: 12px; {bg}; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; '
                   f'font-size: 13.5px; font-weight: {700 if sel else 500}"><span>{i}</span>{dot}</div>')
    return f'<div style="display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 2px">{head}{"".join(out)}</div>'


def money_spending():
    summary = card(
        f'<div style="display: flex; justify-content: space-between; align-items: baseline"><div style="font-size: 13px; color: {MUTED}">Remaining this period</div><div style="font-size: 13px; color: {MUTED}">of €2,400 salary</div></div>'
        f'<div style="{NUM}; font-size: 48px; font-weight: 700; letter-spacing: -1.4px; line-height: 1">€1,123.40</div>'
        f'<div style="display: flex; height: 12px; border-radius: 6px; overflow: hidden; gap: 2px; background: {TRACK}"><div style="width: 22%; background: {GREEN}"></div><div style="width: 8%; background: {AMBER}"></div><div style="width: 4%; background: {BLUE}"></div></div>'
        f'<div style="display: flex; gap: 20px; font-size: 13.5px"><span><span style="color: {GREEN}">●</span> Need €532</span><span><span style="color: {AMBER}">●</span> Want €185</span><span><span style="color: {BLUE}">●</span> Bills €95</span></div>',
        pad="20px 22px", gap=12)
    rows1 = [item("cart", "green", "Groceries", "Food · Need", "−€12.50"), item("coffee", "orange", "Coffee", "Food · Want", "−€3.20")]
    rows2 = [item("wifi", "blue", "Internet", "Bill · paid", "−€29.99"), item("game", "orange", "Steam game", "Gaming · Want · Project: Winter", "−€35.00"),
             item("bus", "green", "Bus card", "Transport · Need", "−€20.00")]
    listing = col(day_label("Today", "−€15.70"), list_card(rows1), day_label("Mon, Dec 14", "−€84.99"), list_card(rows2), gap=8)
    calendar = card(title_row("Spending calendar", "Clear") + month_cells(15, (3, 8, 9, 14, 15), (9, 14), 40), pad="16px 18px", gap=8)
    filters = card(title_row("Filter") + chips(small_chip("All", True), small_chip("Need"), small_chip("Want")) +
                   chips(small_chip("Food"), small_chip("Fun"), small_chip("Bills"), small_chip("Transport")) +
                   chips(small_chip("Project: Winter")), pad="16px 18px", gap=10)
    return "pc-money-spending", "PC · Money · Spending", money_frame("Spending", cols("1fr 360px", col(summary, listing, gap=12), col(calendar, filters), gap=20))


def money_bills():
    summary = card(f'<div style="display: flex; justify-content: space-between; align-items: baseline"><div style="font-size: 13px; color: {MUTED}">Still to pay this period</div><div style="font-size: 12px; font-weight: 600; color: {ORANGE}">2 due soon</div></div>'
                   f'<div style="{NUM}; font-size: 48px; font-weight: 700; letter-spacing: -1.4px; line-height: 1">€310.99</div>{bar(38, BLUE, 8)}'
                   f'<div style="display: flex; justify-content: space-between; font-size: 12.5px; color: {MUTED}"><span>€190.00 paid</span><span>of €500.99</span></div>', pad="20px 22px")
    due = list_card([item("wifi", "blue", "Internet", "Due today · every month", "€29.99", "Mark paid", ORANGE), item("bulb", "amber", "Electricity", "Due Dec 18", "€65.00", "in 3 days"),
                     item("home", "green", "Rent", "Due Dec 28", "€216.00", "in 13 days")])
    paid = list_card([item("film", "grey", "Streaming", "Paid Dec 3", "€12.99", "paid"), item("bus", "grey", "Transport pass", "Paid Dec 1", "€45.00", "paid")])
    groups = card(title_row("Groups", "Manage") + chips(small_chip("Home · 2"), small_chip("Subscriptions · 1"), small_chip("Transport · 1")) +
                  outline_btn("+ New bill"), pad="16px 18px", gap=12)
    return "pc-money-bills", "PC · Money · Bills", money_frame("Bills", cols("1fr 1fr", col(summary, day_label("Coming up", "3 bills"), due, gap=10),
                                                                              col(groups, day_label("Paid", "2 bills"), paid, gap=10), gap=24))


def money_wishlist():
    hero_card = card(f'<div style="display: flex; justify-content: space-between; align-items: baseline"><div style="font-size: 13px; color: {MUTED}">Kept in your pocket by waiting</div><div style="font-size: 12px; font-weight: 600; color: {GREEN}">7 skipped</div></div>'
                     f'<div style="{NUM}; font-size: 48px; font-weight: 700; letter-spacing: -1.4px; line-height: 1; color: {GREEN}">€184.50</div>'
                     f'<div style="font-size: 12.5px; color: {MUTED}">Things you wanted, waited on, and decided against.</div>', pad="20px 22px")

    def wish(icon, title, price, status, ready):
        pill = (f'<div style="font-size: 12px; font-weight: 700; color: {GREEN}; background: {SOFT}; padding: 4px 10px; border-radius: 999px; align-self: flex-start">{status}</div>' if ready
                else f'<div style="font-size: 12px; font-weight: 600; color: {ORANGE}; background: #F6E4D8; padding: 4px 10px; border-radius: 999px; align-self: flex-start">{status}</div>')
        actions = (f'<div style="display: flex; gap: 8px">{outline_btn("Buy").replace("height: 50px", "height: 42px; flex: 1")}{outline_btn("Skip", ORANGE).replace("height: 50px", "height: 42px; flex: 1")}</div>' if ready else "")
        return card(f'<div style="display: flex; align-items: center; gap: 12px">{tile(icon, "green" if ready else "amber", 46)}<div style="flex: 1; display: flex; flex-direction: column; gap: 6px"><div style="font-size: 16px; font-weight: 700">{title}</div>{pill}</div>'
                    f'<div style="{NUM}; font-size: 18px; font-weight: 600">{price}</div></div>{actions}', pad="16px 18px", gap=14)
    grid = cols("repeat(3, minmax(0, 1fr))", wish("game", "Mechanical keyboard", "€89.00", "37h left", False), wish("bag", "Winter jacket", "€120.00", "Ready to decide", True),
                wish("film", "Cinema night", "€14.50", "11h left", False))
    pause = (f'<button style="height: 54px; border-radius: 16px; border: 1.5px dashed {GREEN}; background: {SOFT}; color: {DARK}; font-size: 15px; font-weight: 700; display: flex; '
             f'align-items: center; justify-content: center; gap: 8px">{svg("shield", 18)}I want something — pause first</button>')
    return "pc-money-wishlist", "PC · Money · Wishlist", money_frame("Wishlist", cols("1fr 1fr", hero_card, pause, gap=16).replace("grid-template-columns: 1fr 1fr", "grid-template-columns: 1fr 380px") + day_label("Waiting", "3 items") + grid)


def money_savings():
    hero_card = hero("Savings vault", "€1,450.00", status="+€150 this period", bar=58, left="Goal: €2,500 emergency fund", right="58%", big_size=56)
    goals = card(title_row("Goals", "Add goal") +
                 f'<div style="display: flex; flex-direction: column; gap: 6px"><div style="display: flex; justify-content: space-between; font-size: 14.5px; font-weight: 600"><span>Emergency fund</span><span style="{NUM}">€1,450 / €2,500</span></div>{bar(58, GREEN, 8)}</div>'
                 f'<div style="display: flex; flex-direction: column; gap: 6px"><div style="display: flex; justify-content: space-between; font-size: 14.5px; font-weight: 600"><span>Holiday</span><span style="{NUM}">€320 / €900</span></div>{bar(36, BLUE, 8)}</div>', pad="18px 20px", gap=16)
    proj = card(title_row("At this pace") +
                f'<svg viewBox="0 0 560 180" width="100%" height="180" aria-hidden="true"><path d="M0 160 C110 144 190 120 280 92 S470 36 560 16 L560 180 L0 180Z" fill="{SOFT}" opacity="0.7"></path>'
                f'<path d="M0 160 C110 144 190 120 280 92 S470 36 560 16" fill="none" stroke="{GREEN}" stroke-width="3.5" stroke-linecap="round"></path><circle cx="280" cy="92" r="6" fill="{GREEN}"></circle></svg>'
                f'<div style="font-size: 13.5px; color: {MUTED}">You reach <b style="color: {INK}">€2,500</b> around <b style="color: {INK}">May 2027</b> at €150 a month.</div>'
                f'<div style="display: flex; gap: 8px">{small_chip("€100 / month")}{small_chip("€150 / month", True)}{small_chip("€200 / month")}{small_chip("Custom")}</div>', pad="18px 20px", gap=12)
    hist = list_card([item("piggy", "green", "Deposit", "Dec 1", "+€150.00"), item("piggy", "orange", "Withdrawal · car repair", "Nov 18", "−€80.00"), item("piggy", "green", "Deposit", "Nov 1", "+€150.00")])
    return "pc-money-savings", "PC · Money · Savings", money_frame("Savings", cols("1fr 1fr", col(hero_card, goals, outline_btn("+ Deposit or withdraw")), col(proj, day_label("History"), hist, gap=10), gap=24))


def money_stats():
    donut = (f'<div style="width: 170px; height: 170px; border-radius: 85px; flex: none; background: conic-gradient({GREEN} 0 52%, {AMBER} 52% 74%, {BLUE} 74% 88%, #B8B4AA 88% 100%); display: flex; align-items: center; justify-content: center">'
             f'<div style="width: 112px; height: 112px; border-radius: 56px; background: #FFFFFF; display: flex; flex-direction: column; align-items: center; justify-content: center"><div style="{NUM}; font-size: 24px; font-weight: 700">€812</div><div style="font-size: 11.5px; color: {MUTED}">spent</div></div></div>')

    def leg(colour, name, val):
        return (f'<div style="display: flex; align-items: center; gap: 8px; font-size: 14px"><span style="width: 10px; height: 10px; border-radius: 5px; background: {colour}"></span><span style="flex: 1">{name}</span><span style="{NUM}; font-weight: 600">{val}</span></div>')
    cat = card(title_row("Where it went") + f'<div style="display: flex; gap: 22px; align-items: center">{donut}<div style="flex: 1; display: flex; flex-direction: column; gap: 11px">'
               + leg(GREEN, "Food", "€422") + leg(AMBER, "Fun", "€179") + leg(BLUE, "Bills", "€114") + leg("#B8B4AA", "Other", "€97") + "</div></div>", pad="18px 20px", gap=16)
    days = [("M", 40), ("T", 62), ("W", 28), ("T", 74), ("F", 50), ("S", 96), ("S", 33)]
    colsx = "".join(f'<div style="flex: 1; display: flex; flex-direction: column; align-items: center; gap: 6px; justify-content: flex-end"><div style="width: 100%; max-width: 34px; height: {h}px; border-radius: 9px; background: {ORANGE if h > 90 else GREEN}"></div><div style="font-size: 12px; color: {MUTED}">{d}</div></div>' for d, h in days)
    week = card(title_row("This week", "Day by day") + f'<div style="display: flex; gap: 10px; align-items: flex-end; height: 130px">{colsx}</div>', pad="18px 20px", gap=14)
    trend = card(title_row("Six months") + f'<svg viewBox="0 0 520 120" width="100%" height="120" aria-hidden="true"><path d="M10 80 L110 62 L210 70 L310 40 L410 52 L510 30" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"></path>'
                 + "".join(f'<circle cx="{x}" cy="{y}" r="5" fill="#FFFFFF" stroke="{GREEN}" stroke-width="2.5"></circle>' for x, y in [(10, 80), (110, 62), (210, 70), (310, 40), (410, 52), (510, 30)])
                 + f'</svg><div style="display: flex; justify-content: space-between; font-size: 12px; color: {MUTED}"><span>Jul</span><span>Aug</span><span>Sep</span><span>Oct</span><span>Nov</span><span>Dec</span></div>', pad="18px 20px", gap=10)
    split = card(title_row("Need vs Want") + f'<div style="display: flex; height: 14px; border-radius: 7px; overflow: hidden; gap: 2px"><div style="flex: 63; background: {GREEN}"></div><div style="flex: 37; background: {AMBER}"></div></div>'
                 f'<div style="display: flex; justify-content: space-between; font-size: 14px"><span><b>Need</b> €532 · 63%</span><span><b>Want</b> €185 · 37%</span></div>'
                 f'<div style="font-size: 12.5px; color: {MUTED}">Wants are under your limit of €250 this period.</div>', pad="18px 20px", gap=12)
    top = card(title_row("Biggest purchases") + item("bag", "orange", "Winter jacket", "Dec 9", "€120.00") + item("game", "orange", "Steam game", "Dec 14", "€35.00"), pad="18px 20px", gap=6)
    return "pc-money-stats", "PC · Money · Stats", money_frame("Stats", cols("1fr 1fr 1fr", col(cat, split), col(week, trend), col(top)))


# ---- Tasks ---------------------------------------------------------------------------------------
def tasks():
    def task(title, sub, done=False, warn=False, amount=""):
        colour = ORANGE if warn else MUTED
        t = (f'<div style="font-size: 15px; font-weight: 500; color: #8A867C; text-decoration: line-through">{title}</div>' if done else f'<div style="font-size: 15px; font-weight: 500">{title}</div>')
        s = "" if done or not sub else f'<div style="font-size: 12.5px; color: {colour}; font-weight: {600 if warn else 400}">{sub}</div>'
        amt = f'<div style="{NUM}; font-size: 14.5px; font-weight: 600">{amount}</div>' if amount else ""
        return f'<div style="display: flex; align-items: center; gap: 14px; min-height: 56px">{check(done, 24)}<div style="flex: 1">{t}{s}</div>{amt}</div>'
    lst = col(day_label("Overdue", "2"), card(task("Pay internet bill", "Overdue · was due Dec 14", warn=True, amount="€29.99") + task("Renew passport", "Overdue · 3 days", warn=True), pad="6px 20px", gap=0),
              day_label("Today and next", "3"), card(task("Call the dentist", "Today · reminder 18:00 · Health") + task("Pay car insurance", "Dec 20 · €84.00", amount="€84.00") + task("Buy paint for the hallway", "", True), pad="6px 20px", gap=0), gap=8)
    calendar = card(f'<div style="display: flex; align-items: center; justify-content: space-between"><button style="border: none; background: transparent">{svg("left", 20)}</button><div style="{NUM}; font-size: 18px; font-weight: 700">December 2026</div>'
                    f'<button style="border: none; background: transparent">{svg("right", 20)}</button></div>' + month_cells(15, (3, 8, 9, 14, 15, 18, 20, 22, 28), (14,), 46), pad="16px 18px", gap=10)
    day = card(title_row("Tue, Dec 15", "+ Add") + f'<div style="display: flex; align-items: center; gap: 12px; min-height: 48px">{check()}<div style="flex: 1"><div style="font-size: 14.5px; font-weight: 500">Call the dentist</div><div style="font-size: 12px; color: {MUTED}">Reminder 18:00</div></div></div>'
               f'<div style="display: flex; align-items: center; gap: 12px; min-height: 48px">{check()}<div style="flex: 1"><div style="font-size: 14.5px; font-weight: 500">Spring clean</div><div style="font-size: 12px; color: {MUTED}">Dec 14 – Dec 16 · day 2 of 3</div></div></div>', pad="14px 18px", gap=2)
    return "pc-tasks", "PC · Tasks", pc_page("Tasks", frame("tasks", "Tasks", "2 overdue · 3 today", tabs(["List and calendar", "Folders"], "List and calendar") + cols("1fr 440px", lst, col(calendar, day), gap=24), SEARCH))


# ---- Food ----------------------------------------------------------------------------------------
FOOD_TABS = ["Today", "Foods", "Eating", "Body"]


def food_frame(active, main):
    return pc_page(f"Food · {active}", frame("food", "Food", "Tuesday, Dec 15", tabs(FOOD_TABS, active) + main, SEARCH))


def food_today():
    gauge = card(f'<div style="display: flex; align-items: center; gap: 28px">{ring(68, "680", "kcal left", 190)}<div style="flex: 1; display: flex; flex-direction: column; gap: 14px">'
                 f'<div><div style="font-size: 12.5px; color: {MUTED}">Eaten</div><div style="{NUM}; font-size: 30px; font-weight: 700">1,420 <span style="font-size: 15px; color: {MUTED}; font-weight: 500">/ 2,100 kcal</span></div></div>'
                 f'<div><div style="display: flex; justify-content: space-between; font-size: 12.5px; color: {MUTED}"><span>Protein</span><span>86 / 120 g</span></div>{bar(72, BLUE, 8)}</div>'
                 f'<div><div style="display: flex; justify-content: space-between; font-size: 12.5px; color: {MUTED}"><span>Carbs</span><span>150 / 240 g</span></div>{bar(62, AMBER, 8)}</div>'
                 f'<div><div style="display: flex; justify-content: space-between; font-size: 12.5px; color: {MUTED}"><span>Fat</span><span>48 / 70 g</span></div>{bar(69, "#8C6AB0", 8)}</div></div></div>', pad="22px 24px")
    meals = col(day_label("Meals", "3 logged"), list_card([item("coffee", "amber", "Breakfast", "Oatmeal with berries · Coffee", "420", "kcal"), item("fork", "green", "Lunch", "Chicken, rice, salad", "640", "kcal"),
                                                          item("bag", "blue", "Snacks", "Yogurt · Apple", "360", "kcal")]), gap=8)
    quick = card(title_row("Quick add") + chips(small_chip("Oatmeal"), small_chip("Egg ×2"), small_chip("Chicken 150 g"), small_chip("Yogurt")) + primary("+ Log food"), pad="18px 20px", gap=12)
    mood = card(f'<div style="font-size: 15px; font-weight: 700">Evening check-in</div><div style="font-size: 13.5px; color: {MUTED}">How did you feel today?</div>'
                f'<div style="display: flex; gap: 8px">{small_chip("1")}{small_chip("2")}{small_chip("3")}{small_chip("4", True)}{small_chip("5")}</div>'
                f'<div style="display: flex; gap: 8px">{small_chip("Walk", True)}{small_chip("Gym")}{small_chip("Run")}</div>', pad="18px 20px", gap=10)
    return "pc-food-today", "PC · Food · Today", food_frame("Today", cols("1fr 380px", col(gauge, meals), col(quick, mood), gap=24))


def food_eating():
    days = [("M", 100, True), ("T", 124, True), ("W", 142, False), ("T", 112, True), ("F", 90, True), ("S", 0, None), ("S", 0, None)]
    colsx = "".join(f'<div style="flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; gap: 6px"><div style="width: 100%; max-width: 44px; height: {h}px; border-radius: 10px; '
                    f'background: {GREEN if ok else ORANGE if ok is False else TRACK}; {"min-height: 8px" if ok is None else ""}"></div><div style="font-size: 12px; color: {MUTED}">{d}</div></div>' for d, h, ok in days)
    chart = card(title_row("This week", "Month · Year") + f'<div style="position: relative; display: flex; gap: 12px; align-items: flex-end; height: 190px"><div style="position: absolute; left: 0; right: 0; bottom: 118px; border-top: 1.5px dashed #B8B4AA"></div>{colsx}</div>'
                 f'<div style="font-size: 12.5px; color: {MUTED}">Dashed line: your 2,100 kcal target.</div>', pad="20px 24px", gap=14)
    right = col(stat3([("On target", "4 / 5 days"), ("Average", "1,980"), ("Days logged", "12")]),
                card(f'<div style="display: flex; gap: 12px; align-items: flex-start">{tile("heart", "green")}<div><div style="font-size: 15px; font-weight: 700">Steady week</div>'
                     f'<div style="font-size: 13px; color: {MUTED}; line-height: 1.4; margin-top: 2px">You are close to your target and protein is on track. No change suggested.</div></div></div>', pad="16px 18px"))
    return "pc-food-eating", "PC · Food · Eating", food_frame("Eating", cols("1fr 380px", chart, right, gap=24))


def food_body():
    line = (f'<svg viewBox="-8 0 596 150" width="100%" height="150" aria-hidden="true"><path d="M0 30 L100 36 L200 46 L300 44 L400 60 L500 72 L580 80" fill="none" stroke="{GREEN}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"></path>'
            + "".join(f'<circle cx="{x}" cy="{y}" r="5" fill="#FFFFFF" stroke="{GREEN}" stroke-width="2.5"></circle>' for x, y in [(0, 30), (100, 36), (200, 46), (300, 44), (400, 60), (500, 72), (580, 80)]) + '</svg>')
    weight = card(f'<div style="display: flex; justify-content: space-between; align-items: baseline"><div style="font-size: 13px; color: {MUTED}">Weight · 7-day average</div><div style="font-size: 12.5px; font-weight: 600; color: {GREEN}">−1.4 kg in 5 weeks</div></div>'
                  f'<div style="{NUM}; font-size: 48px; font-weight: 700; letter-spacing: -1.4px">78.6 <span style="font-size: 18px; color: {MUTED}">kg</span></div>{line}'
                  f'<div style="display: flex; justify-content: space-between; font-size: 13px; color: {MUTED}"><span>Goal 75 kg</span><span>About Mar 2027 at this pace</span></div>', pad="20px 24px")
    right = col(stat3([("BMI", "24.8"), ("Body fat", "~19%"), ("To goal", "3.6 kg")]),
                card(title_row("How you felt") + '<div style="display: flex; gap: 8px; height: 80px; align-items: flex-end">' + "".join(
                    f'<div style="flex: 1; height: {h}px; border-radius: 10px; background: {c}"></div>' for h, c in [(44, GREEN), (54, GREEN), (30, AMBER), (70, GREEN), (48, GREEN), (24, ORANGE), (60, GREEN)])
                     + f'</div><div style="display: flex; gap: 8px">{small_chip("Walk", True)}{small_chip("Gym")}{small_chip("Run")}</div>', pad="18px 20px", gap=14))
    return "pc-food-body", "PC · Food · Body", food_frame("Body", cols("1fr 380px", weight, right, gap=24))


# ---- Add panel, notifications, settings ----------------------------------------------------------
def add_panel():
    under = money_spending()[2]
    drawer = (f'<div style="position: absolute; inset: 0; background: rgba(28,27,25,0.42)"></div><div style="position: absolute; top: 0; right: 0; bottom: 0; width: 460px; background: {BG}; padding: 28px 28px; box-sizing: border-box; '
              f'display: flex; flex-direction: column; gap: 14px; box-shadow: -8px 0 30px rgba(0,0,0,0.18)">'
              f'<div style="display: flex; justify-content: space-between; align-items: center"><div style="{NUM}; font-size: 24px; font-weight: 700">Add</div><button style="border: none; background: transparent">{svg("close", 22)}</button></div>'
              + segmented(["Expense", "Task", "Food"], "Expense")
              + f'<div style="display: flex; gap: 6px">{small_chip("Coffee · €3.20")}{small_chip("Lunch · €8.90")}{small_chip("Groceries")}{small_chip("Fuel")}</div>'
              + card(f'<div style="font-size: 12.5px; font-weight: 600; color: {MUTED}">Price</div><div style="display: flex; align-items: baseline; gap: 10px"><div style="{NUM}; font-size: 54px; font-weight: 700; letter-spacing: -1.6px">12.50</div>'
                     f'<div style="background: {TRACK}; border-radius: 10px; padding: 6px 10px; font-size: 13px; font-weight: 700">EUR</div></div><div style="font-size: 12.5px; color: {MUTED}">€30.80 left today after this</div>', pad="18px 20px", gap=6)
              + field("Description", "Groceries")
              + chips(chip("Food", True, icon="cart"), chip("Today", True, icon="cal"), chip("Need", True), chip("+ Comment", dashed=True), chip("+ Project", dashed=True))
              + '<div style="flex: 1"></div>' + primary("Add €12.50") + text_buttons("Wait 48h", "Save as preset") + '</div>')
    inner = under.split("</body>")[0]
    # put the drawer inside the same frame: the frame closes with the last </div> before </body>
    cut = inner.rstrip().rfind("</div>")
    html = inner[:cut] + drawer + "</div>\n</body>\n</html>\n"
    return "pc-add-panel", "PC · Add panel", html


def notifications():
    def entry(icon, tone, title, body, actions):
        btns = "".join(f'<button style="height: 36px; padding: 0 14px; border-radius: 18px; border: none; background: {SOFT if i == 0 else "transparent"}; color: {GREEN}; font-size: 13px; font-weight: 700">{a}</button>' for i, a in enumerate(actions))
        return card(f'<div style="display: flex; gap: 12px">{tile(icon, tone)}<div style="flex: 1"><div style="font-size: 15px; font-weight: 700">{title}</div><div style="font-size: 13px; color: {MUTED}; margin-top: 2px">{body}</div></div></div>'
                    f'<div style="display: flex; gap: 4px; margin-left: 52px">{btns}</div>', pad="14px 16px", gap=8, radius=20)
    under = today()[2].split("</body>")[0]
    pop = (f'<div style="position: absolute; left: 264px; bottom: 120px; width: 400px; background: {BG}; border-radius: 24px; padding: 18px; box-sizing: border-box; display: flex; flex-direction: column; gap: 10px; '
           f'box-shadow: 0 12px 40px rgba(28,27,25,0.28)"><div style="display: flex; justify-content: space-between; align-items: baseline"><div style="{NUM}; font-size: 20px; font-weight: 700">Notifications</div>'
           f'<a href="#" style="font-size: 13px; font-weight: 600; text-decoration: none">Clear all</a></div>'
           + entry("tasks", "orange", "Pay internet bill", "Due today · €29.99", ["Done", "Tomorrow", "Open"]) + entry("heart", "green", "Evening check-in", "How did you feel, and were you active?", ["Answer", "Clear"])
           + entry("clock", "amber", "Mechanical keyboard", "The 48 hour wait is over.", ["Decide", "Clear"]) + "</div>")
    cut = under.rstrip().rfind("</div>")
    return "pc-notifications", "PC · Notifications", under[:cut] + pop + "</div>\n</body>\n</html>\n"


def settings():
    def sec(icon, label, on=False):
        style = f"background: {SOFT}; color: {GREEN}; font-weight: 700" if on else "color: #4A4740; font-weight: 500"
        return f'<div style="height: 44px; border-radius: 12px; padding: 0 12px; display: flex; align-items: center; gap: 10px; font-size: 14.5px; {style}">{svg(icon, 19)}{label}</div>'
    menu = card(section_label("Budget") + sec("card", "Income & work hours") + sec("repeat", "Budget period") + section_label("App") + sec("globe", "Language & currency") + sec("palette", "Appearance", True)
                + sec("fork", "Food") + sec("bell", "Reminders") + section_label("Account & data") + sec("users", "Users") + sec("sync", "Sync") + sec("download", "Backup & export") + sec("star", "Updates"), pad="14px 12px", gap=2)

    def swatch(colour, on=False):
        ring_ = f"box-shadow: 0 0 0 3px {BG}, 0 0 0 5px {INK}" if on else ""
        return f'<div style="width: 44px; height: 44px; border-radius: 22px; background: {colour}; {ring_}"></div>'
    themes = "".join(swatch(c, i == 0) for i, c in enumerate(["#2F5D50", "#3C6E9E", "#7A4FD6", "#B4541A", "#A33D5B", "#3D4A52", "#8A6D1F"]))
    detail = col(card(section_label("Mode").replace("padding: 4px 4px 0", "padding: 0") + segmented(["Light", "Dark", "System"], "Light") +
                      section_label("Colour").replace("padding: 4px 4px 0", "padding: 6px 0 0") + f'<div style="display: flex; gap: 14px; padding: 4px 2px">{themes}</div>' +
                      section_label("Text size").replace("padding: 4px 4px 0", "padding: 6px 0 0") +
                      f'<div style="position: relative; height: 6px; border-radius: 3px; background: {TRACK}; margin: 8px 0"><div style="width: 45%; height: 100%; border-radius: 3px; background: {GREEN}"></div>'
                      f'<div style="position: absolute; left: 45%; top: -8px; width: 22px; height: 22px; border-radius: 11px; background: #FFFFFF; box-shadow: 0 1px 4px rgba(0,0,0,0.25)"></div></div>'
                      f'<div style="display: flex; justify-content: space-between"><span style="font-size: 14.5px; font-weight: 600">100 %</span><a href="#" style="font-size: 13px; font-weight: 600; text-decoration: none">Reset</a></div>', pad="22px 24px", gap=10))
    return "pc-settings", "PC · Settings", pc_page("Settings", frame("settings", "Settings", "Appearance", cols("320px 1fr", menu, detail, gap=24)))


PC_PAGES = [today, money_spending, money_bills, money_wishlist, money_savings, money_stats, tasks, food_today, food_eating, food_body, add_panel, notifications, settings]
