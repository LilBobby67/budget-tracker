from datetime import date

from ui_kit import day_picker


class Page:
    def __init__(self):
        self.open = []

    def show_dialog(self, dialog):
        self.open.append(dialog)

    def pop_dialog(self):
        self.open.pop()


P = {"text": "#111111", "muted": "#666666", "primary": "#3355FF", "surface": "#FFFFFF"}
MONTHS = [str(n) for n in range(1, 13)]


def opened(value=date(2026, 12, 15)):
    page, got = Page(), []
    page.open.append("the form underneath")
    dialog = day_picker(page, value, "Date", MONTHS, list("MTWTFSS"), P, "Today", "Cancel", got.append)
    dialog.content.update = lambda: None  # not on a real page
    return page, dialog, got


def days(dialog):
    return {c.data: c for row in dialog.content.controls[2:] for c in row.controls if c.data}


def test_one_tap_picks_the_day_and_closes_only_the_calendar():
    page, dialog, got = opened()
    cell = days(dialog)["2026-12-20"]
    cell.on_click(None)
    cell.on_click(None)  # a double tap
    assert got == [date(2026, 12, 20)]
    assert page.open == ["the form underneath"]


def test_arrows_step_months_and_years_within_the_limits():
    page, dialog, got = opened()
    for button, title in ((3, "1 2027"), (1, "12 2026"), (4, "12 2027"), (0, "12 2026")):
        dialog.content.controls[0].controls[button].on_click(None)
        assert dialog.content.controls[0].controls[2].value == title
    assert got == [] and len(page.open) == 2
    _page, last, _got = opened(date(2055, 12, 1))
    last.content.controls[0].controls[3].on_click(None)
    assert last.content.controls[0].controls[2].value == "12 2055"


def test_cancel_picks_nothing_and_today_picks_today():
    for index, expected in ((0, []), (1, [date.today()])):
        page, dialog, got = opened()
        dialog.actions[index].on_click(None)
        assert got == expected and page.open == ["the form underneath"]
