"""Canvas chart builders (GPU-rendered Flet canvas) and colour helpers for the PC UI.

Pure view helpers: no app state, no data access. Everything receives plain data and a palette dict `p`.
"""

from __future__ import annotations

import asyncio
import colorsys
import math
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional, Tuple

import flet as ft
import flet.canvas as cv

# Canvas charts: sample resize events sparsely and redraw only once the window stops moving.
CANVAS_RESIZE_INTERVAL_MS = 200
CANVAS_RESIZE_SETTLE_SEC = 0.25


# Calm themes: every colour, also the fixed ones (folders, categories, charts), is toned down to at most this
# saturation (0..1). None for the other themes, which keep their colours exactly as they are.
_calm: List[Optional[float]] = [None]


def set_calm(cap: Optional[float]) -> None:
    _calm[0] = cap


def calm() -> bool:
    """Whether a calm theme is on screen."""
    return _calm[0] is not None


def hue(color: str) -> str:
    """``color`` as the theme on screen shows it: unchanged, or muted under a calm theme."""
    cap = _calm[0]
    if cap is None or not isinstance(color, str):
        return color
    return _muted(color, cap)


@lru_cache(maxsize=4096)
def _muted(color: str, cap: float) -> str:
    s = color.strip().lstrip("#")
    alpha = ""
    if len(s) == 8:
        alpha, s = s[:2], s[2:]
    if len(s) != 6:
        return color
    try:
        r, g, b = (int(s[i : i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return color
    h, light, sat = colorsys.rgb_to_hls(r, g, b)
    if sat <= cap:
        return color
    r, g, b = colorsys.hls_to_rgb(h, light, cap)
    return f"#{alpha}{round(r * 255):02X}{round(g * 255):02X}{round(b * 255):02X}"


def paint(color: Optional[str] = None, **kw) -> ft.Paint:
    """A canvas paint in the colour the theme on screen shows."""
    return ft.Paint(color=hue(color) if color else color, **kw)


def _ink(color: str) -> str:
    from ui_kit import ink  # imported here: ui_kit itself imports this module

    return ink(color)


def blend_hex_colors(hex_a: str, hex_b: str, ratio_b: float) -> str:
    """Blend two '#RRGGBB' hex colors linearly; ratio_b=0 returns hex_a, 1 returns hex_b."""
    sa = (hue(hex_a) or "").strip().lstrip("#")
    sb = (hue(hex_b) or "").strip().lstrip("#")
    if len(sa) != 6 or len(sb) != 6:
        return hex_a
    try:
        ra, ga, ba = int(sa[0:2], 16), int(sa[2:4], 16), int(sa[4:6], 16)
        rb, gb, bb = int(sb[0:2], 16), int(sb[2:4], 16), int(sb[4:6], 16)
    except ValueError:
        return hex_a
    t = max(0.0, min(1.0, float(ratio_b)))
    r = round(ra * (1.0 - t) + rb * t)
    g = round(ga * (1.0 - t) + gb * t)
    b = round(ba * (1.0 - t) + bb * t)
    return f"#{r:02X}{g:02X}{b:02X}"


def with_alpha(hex_color: str, alpha: float) -> str:
    """Return #AARRGGBB color string for Flet Paint/Container transparency."""
    s = (hue(hex_color) or "#6366F1").strip().lstrip("#")
    if len(s) == 8:
        s = s[2:]
    if len(s) != 6:
        s = "6366F1"
    a = max(0, min(255, int(round(alpha * 255))))
    return f"#{a:02X}{s}"


def compact_num(val: float, cur: str = "") -> str:
    """Format compact currency labels for chart axes (e.g. €1.2k, €450)."""
    av = abs(val)
    sign = "-" if val < 0 else ""
    if av >= 1_000_000:
        return f"{sign}{cur}{av / 1_000_000:.1f}M"
    if av >= 10_000:
        return f"{sign}{cur}{av / 1_000:.0f}k"
    if av >= 1_000:
        return f"{sign}{cur}{av / 1_000:.1f}k"
    return f"{sign}{cur}{av:.0f}"


def make_responsive_canvas(
    draw_fn: Callable[[float, float], List[cv.Shape]],
    default_w: float = 520.0,
    height: float = 210.0,
) -> ft.Container:
    """Create a full-width Flet Canvas that redraws after resizing settles."""
    state = {"w": float(default_w), "h": float(height), "resize_generation": 0}
    canvas = cv.Canvas(
        shapes=draw_fn(state["w"], state["h"]),
        width=float("inf"),
        height=height,
        resize_interval=CANVAS_RESIZE_INTERVAL_MS,
    )

    async def _on_resize(e: cv.CanvasResizeEvent):
        nw = float(e.width or 0)
        nh = float(e.height or height)
        state["resize_generation"] += 1
        generation = state["resize_generation"]
        if nw < 120:
            return

        await asyncio.sleep(CANVAS_RESIZE_SETTLE_SEC)
        if generation == state["resize_generation"] and (
            abs(nw - state["w"]) >= 10 or abs(nh - state["h"]) >= 8
        ):
            state["w"] = nw
            state["h"] = nh
            canvas.shapes = draw_fn(nw, nh)
            try:
                canvas.update()
            except Exception:
                pass

    canvas.on_resize = _on_resize
    return ft.Container(content=canvas, height=height, expand=False)


def build_donut_chart(
    items: List[Tuple[str, float, str]],
    total_text: str,
    total_label: str,
    p: Dict[str, str],
    scale: float = 1.0,
    size: float = 166.0,
) -> ft.Container:
    """Build a GPU-rendered anti-aliased donut chart with centered total."""
    s = max(130.0, round(size * (0.85 + 0.15 * scale)))
    stroke = max(12.0, round(s * 0.11))
    pad = stroke / 2.0 + 4.0
    diam = s - pad * 2.0
    total = sum(max(0.0, v) for _, v, _ in items)
    shapes: List[cv.Shape] = []

    if total <= 0:
        shapes.append(
            cv.Arc(
                x=pad,
                y=pad,
                width=diam,
                height=diam,
                start_angle=0.0,
                sweep_angle=math.tau,
                use_center=False,
                paint=paint(
                    color=p["progress_track"],
                    stroke_width=stroke,
                    style=ft.PaintingStyle.STROKE,
                ),
            )
        )
    else:
        angle = -math.pi / 2.0
        gap = 0.03 if len(items) > 1 else 0.0
        for _, val, color in items:
            if val <= 0:
                continue
            sweep = max(0.04, (val / total) * math.tau - gap)
            shapes.append(
                cv.Arc(
                    x=pad,
                    y=pad,
                    width=diam,
                    height=diam,
                    start_angle=angle,
                    sweep_angle=sweep,
                    use_center=False,
                    paint=paint(
                        color=color,
                        stroke_width=stroke,
                        style=ft.PaintingStyle.STROKE,
                        stroke_cap=ft.StrokeCap.BUTT,
                    ),
                )
            )
            angle += (val / total) * math.tau

    shapes.append(
        cv.Text(
            x=s / 2.0,
            y=s / 2.0 - 9.0,
            value=total_label,
            alignment=ft.Alignment.CENTER,
            style=ft.TextStyle(size=round(10 * scale, 1), color=p["muted"], weight=ft.FontWeight.W_500),
        )
    )
    shapes.append(
        cv.Text(
            x=s / 2.0,
            y=s / 2.0 + 9.0,
            value=total_text,
            alignment=ft.Alignment.CENTER,
            style=ft.TextStyle(size=round(15 * scale, 1), color=p["text"], weight=ft.FontWeight.BOLD),
        )
    )
    return ft.Container(
        content=cv.Canvas(shapes=shapes, width=s, height=s),
        width=s,
        height=s,
        alignment=ft.Alignment.CENTER,
    )


def build_vertical_bar_chart(
    bars: List[Tuple[str, float, str]],
    p: Dict[str, str],
    scale: float = 1.0,
    cur: str = "",
    ref_line: Optional[Tuple[float, str, str]] = None,
    height: float = 200.0,
    blank_zero: bool = False,
) -> ft.Container:
    """Responsive vertical bar chart with gridlines, value labels, and optional dashed reference line."""

    def _draw(w: float, h: float) -> List[cv.Shape]:
        shapes: List[cv.Shape] = []
        pad_l = 56.0
        pad_r = 16.0
        pad_t = 22.0
        pad_b = 36.0
        cw = max(80.0, w - pad_l - pad_r)
        ch = max(60.0, h - pad_t - pad_b)

        max_v = max([v for _, v, _ in bars] + ([ref_line[0]] if ref_line else []) + [1.0]) * 1.16

        # Horizontal gridlines & Y ticks
        grid_paint = paint(color=with_alpha(p["border_strong"], 0.2), stroke_width=1.0, style=ft.PaintingStyle.STROKE)
        for i in range(5):
            frac = i / 4.0
            y = pad_t + ch * (1.0 - frac)
            shapes.append(cv.Line(pad_l, y, pad_l + cw, y, paint=grid_paint))
            shapes.append(
                cv.Text(
                    x=pad_l - 6.0,
                    y=y,
                    value=compact_num(max_v * frac, cur),
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        n = max(1, len(bars))
        slot_w = cw / n
        bar_w = min(64.0, max(16.0, slot_w * 0.52))
        for idx, (label, val, color) in enumerate(bars):
            cx = pad_l + slot_w * (idx + 0.5)
            bh = max(2.0 if val > 0 else 0.0, (max(0.0, val) / max_v) * ch)
            by = pad_t + ch - bh
            if bh > 0:
                shapes.append(
                    cv.Rect(
                        x=cx - bar_w / 2.0,
                        y=by,
                        width=bar_w,
                        height=bh,
                        border_radius=ft.BorderRadius.only(top_left=4, top_right=4),
                        paint=paint(color=color, style=ft.PaintingStyle.FILL),
                    )
                )
            shapes.append(
                cv.Text(
                    x=cx,
                    y=max(8.0, by - 10.0),
                    value="" if blank_zero and not val else compact_num(val, cur),
                    alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(10.0 * scale, 1), color=p["text"], weight=ft.FontWeight.W_600),
                )
            )
            short_lbl = label.replace("\n", " ")
            if len(short_lbl) > 16:
                short_lbl = short_lbl[:15] + "…"
            shapes.append(
                cv.Text(
                    x=cx,
                    y=pad_t + ch + 14.0,
                    value=short_lbl,
                    alignment=ft.Alignment.CENTER,
                    max_width=max(40.0, slot_w - 4.0),
                    style=ft.TextStyle(size=round(10.0 * scale, 1), color=p["muted"], weight=ft.FontWeight.W_500),
                )
            )

        if ref_line and ref_line[0] > 0:
            rv, rlabel, rcolor = ref_line
            ry = pad_t + ch * (1.0 - min(1.0, rv / max_v))
            shapes.append(
                cv.Line(
                    pad_l,
                    ry,
                    pad_l + cw,
                    ry,
                    paint=paint(
                        color=rcolor,
                        stroke_width=1.6,
                        stroke_dash_pattern=[6, 4],
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Text(
                    x=pad_l + cw - 4.0,
                    y=max(10.0, ry - 9.0),
                    value=rlabel,
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=rcolor, weight=ft.FontWeight.BOLD),
                )
            )
        return shapes

    return make_responsive_canvas(_draw, default_w=460.0, height=height)


def build_savings_monthly_chart(
    monthly_series: List[Tuple[str, float, float, float]],
    avg_monthly: float,
    avg_label: str,
    month_names: List[str],
    p: Dict[str, str],
    scale: float = 1.0,
    cur: str = "",
    height: float = 195.0,
) -> ft.Container:
    """Responsive bar chart for Monthly Net Contributions (positive emerald / negative rose + avg line)."""

    def _draw(w: float, h: float) -> List[cv.Shape]:
        shapes: List[cv.Shape] = []
        pad_l = 56.0
        pad_r = 14.0
        pad_t = 22.0
        pad_b = 30.0
        cw = max(80.0, w - pad_l - pad_r)
        ch = max(60.0, h - pad_t - pad_b)

        vals = [net for _, net, _, _ in monthly_series]
        max_pos = max([v for v in vals if v > 0] + [avg_monthly, 10.0]) * 1.18
        min_neg = min([v for v in vals if v < 0] + [0.0]) * 1.18
        span = max(1.0, max_pos - min_neg)
        zero_y = pad_t + (max_pos / span) * ch

        # Gridlines
        grid_paint = paint(color=with_alpha(p["border_strong"], 0.2), stroke_width=1.0, style=ft.PaintingStyle.STROKE)
        for frac in (0.0, 0.5, 1.0):
            v = min_neg + span * frac
            y = pad_t + ch - frac * ch
            shapes.append(cv.Line(pad_l, y, pad_l + cw, y, paint=grid_paint))
            shapes.append(
                cv.Text(
                    x=pad_l - 6.0,
                    y=y,
                    value=compact_num(v, cur),
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        # Zero axis line
        shapes.append(
            cv.Line(
                pad_l,
                zero_y,
                pad_l + cw,
                zero_y,
                paint=paint(color=p["border_strong"], stroke_width=1.3, style=ft.PaintingStyle.STROKE),
            )
        )

        n = max(1, len(monthly_series))
        slot_w = cw / n
        bar_w = min(40.0, max(10.0, slot_w * 0.56))
        for idx, (ym, net, _, _) in enumerate(monthly_series):
            cx = pad_l + slot_w * (idx + 0.5)
            bar_h = (abs(net) / span) * ch
            if net >= 0:
                by = zero_y - bar_h
                if bar_h > 0.5:
                    shapes.append(
                        cv.Rect(
                            x=cx - bar_w / 2.0,
                            y=by,
                            width=bar_w,
                            height=max(2.0, bar_h),
                            border_radius=ft.BorderRadius.only(top_left=4, top_right=4),
                            paint=paint(color="#10B981", style=ft.PaintingStyle.FILL),
                        )
                    )
                if net > 0:
                    shapes.append(
                        cv.Text(
                            x=cx,
                            y=max(8.0, by - 9.0),
                            value=compact_num(net, cur),
                            alignment=ft.Alignment.CENTER,
                            style=ft.TextStyle(size=round(9.0 * scale, 1), color=p["text"], weight=ft.FontWeight.W_600),
                        )
                    )
            else:
                shapes.append(
                    cv.Rect(
                        x=cx - bar_w / 2.0,
                        y=zero_y,
                        width=bar_w,
                        height=max(2.0, bar_h),
                        border_radius=ft.BorderRadius.only(bottom_left=4, bottom_right=4),
                        paint=paint(color="#F43F5E", style=ft.PaintingStyle.FILL),
                    )
                )
                shapes.append(
                    cv.Text(
                        x=cx,
                        y=min(pad_t + ch - 4.0, zero_y + bar_h + 9.0),
                        value=compact_num(net, cur),
                        alignment=ft.Alignment.CENTER,
                        style=ft.TextStyle(size=round(9.0 * scale, 1), color=_ink("#F43F5E"), weight=ft.FontWeight.W_600),
                    )
                )

            try:
                mm = int(ym[5:7])
                mlbl = month_names[mm - 1]
            except Exception:
                mlbl = ym[-2:]
            shapes.append(
                cv.Text(
                    x=cx,
                    y=pad_t + ch + 13.0,
                    value=mlbl,
                    alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        if avg_monthly > 0:
            ay = zero_y - (avg_monthly / span) * ch
            shapes.append(
                cv.Line(
                    pad_l,
                    ay,
                    pad_l + cw,
                    ay,
                    paint=paint(
                        color=p["primary_text"],
                        stroke_width=1.6,
                        stroke_dash_pattern=[6, 4],
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Text(
                    x=pad_l + cw - 4.0,
                    y=max(10.0, ay - 9.0),
                    value=avg_label,
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["primary_text"], weight=ft.FontWeight.BOLD),
                )
            )
        return shapes

    return make_responsive_canvas(_draw, default_w=500.0, height=height)


def build_savings_growth_chart(
    proj: Dict[str, Any],
    goal: float,
    goal_label: str,
    p: Dict[str, str],
    scale: float = 1.0,
    cur: str = "",
    height: float = 220.0,
) -> ft.Container:
    """Responsive multi-series area/line chart comparing Boosted, Same Pace, and Current-Only growth."""

    def _draw(w: float, h: float) -> List[cv.Shape]:
        shapes: List[cv.Shape] = []
        pad_l = 62.0
        pad_r = 22.0
        pad_t = 18.0
        pad_b = 28.0
        cw = max(80.0, w - pad_l - pad_r)
        ch = max(60.0, h - pad_t - pad_b)

        months = proj["months"]
        s_no = proj["no_contrib"]
        s_same = proj["same_pace"]
        s_boost = proj["boosted_pace"]
        years = int(proj["years"])
        total_m = max(1, len(months) - 1)
        max_v = max(s_boost[-1], s_same[-1], s_no[-1], goal if goal > 0 else 0.0, 10.0) * 1.12

        def _xy(m_idx: int, val: float) -> Tuple[float, float]:
            x = pad_l + (m_idx / total_m) * cw
            y = pad_t + ch * (1.0 - max(0.0, val) / max_v)
            return x, y

        # Horizontal gridlines & Y ticks
        grid_paint = paint(color=with_alpha(p["border_strong"], 0.2), stroke_width=1.0, style=ft.PaintingStyle.STROKE)
        for i in range(5):
            frac = i / 4.0
            y = pad_t + ch * (1.0 - frac)
            shapes.append(cv.Line(pad_l, y, pad_l + cw, y, paint=grid_paint))
            shapes.append(
                cv.Text(
                    x=pad_l - 6.0,
                    y=y,
                    value=compact_num(max_v * frac, cur),
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        # Sample points for silky rendering even at 10Y (120 months)
        step = max(1, total_m // 40)
        sample_idx = list(range(0, total_m + 1, step))
        if sample_idx[-1] != total_m:
            sample_idx.append(total_m)

        # Translucent area under Boosted curve
        boost_area_elems: List[Any] = []
        x0, y0 = _xy(0, s_boost[0])
        boost_area_elems.append(cv.Path.MoveTo(x0, pad_t + ch))
        boost_area_elems.append(cv.Path.LineTo(x0, y0))
        for mi in sample_idx[1:]:
            px, py = _xy(mi, s_boost[mi])
            boost_area_elems.append(cv.Path.LineTo(px, py))
        boost_area_elems.append(cv.Path.LineTo(pad_l + cw, pad_t + ch))
        boost_area_elems.append(cv.Path.Close())
        shapes.append(cv.Path(elements=boost_area_elems, paint=paint(color=with_alpha("#10B981", 0.14), style=ft.PaintingStyle.FILL)))

        # Translucent area under Same Pace curve
        same_area_elems: List[Any] = []
        sx0, sy0 = _xy(0, s_same[0])
        same_area_elems.append(cv.Path.MoveTo(sx0, pad_t + ch))
        same_area_elems.append(cv.Path.LineTo(sx0, sy0))
        for mi in sample_idx[1:]:
            px, py = _xy(mi, s_same[mi])
            same_area_elems.append(cv.Path.LineTo(px, py))
        same_area_elems.append(cv.Path.LineTo(pad_l + cw, pad_t + ch))
        same_area_elems.append(cv.Path.Close())
        shapes.append(cv.Path(elements=same_area_elems, paint=paint(color=with_alpha(p["primary_text"], 0.13), style=ft.PaintingStyle.FILL)))

        def _stroke_series(vals: List[float], color: str, stroke_w: float, dashed: bool = False):
            elems: List[Any] = []
            for j, mi in enumerate(sample_idx):
                px, py = _xy(mi, vals[mi])
                elems.append(cv.Path.MoveTo(px, py) if j == 0 else cv.Path.LineTo(px, py))
            paint_kw: Dict[str, Any] = {
                "color": color,
                "stroke_width": stroke_w,
                "style": ft.PaintingStyle.STROKE,
                "stroke_cap": ft.StrokeCap.ROUND,
                "stroke_join": ft.StrokeJoin.ROUND,
            }
            if dashed:
                paint_kw["stroke_dash_pattern"] = [5, 4]
            shapes.append(cv.Path(elements=elems, paint=paint(**paint_kw)))

        _stroke_series(s_no, p["muted"], 1.5, dashed=True)
        _stroke_series(s_same, p["primary"], 2.4, dashed=False)
        if proj["extra_monthly"] > 0:
            _stroke_series(s_boost, "#10B981", 2.8, dashed=False)

        # Optional Goal dashed horizontal line
        if goal > 0:
            gy = pad_t + ch * (1.0 - min(1.0, goal / max_v))
            shapes.append(
                cv.Line(
                    pad_l,
                    gy,
                    pad_l + cw,
                    gy,
                    paint=paint(
                        color="#F59E0B",
                        stroke_width=1.6,
                        stroke_dash_pattern=[6, 4],
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Text(
                    x=pad_l + 6.0,
                    y=max(10.0, gy - 9.0),
                    value=goal_label,
                    alignment=ft.Alignment.CENTER_LEFT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=_ink("#F59E0B"), weight=ft.FontWeight.BOLD),
                )
            )

        # Endpoint dots
        ex, ey_same = _xy(total_m, s_same[-1])
        shapes.append(cv.Circle(ex, ey_same, 4.0, paint=paint(color=p["primary_text"], style=ft.PaintingStyle.FILL)))
        if proj["extra_monthly"] > 0:
            exb, ey_boost = _xy(total_m, s_boost[-1])
            shapes.append(cv.Circle(exb, ey_boost, 4.5, paint=paint(color="#10B981", style=ft.PaintingStyle.FILL)))

        # X-axis year ticks
        tick_step = 1 if years <= 5 else 2
        for yr_i in range(0, years + 1, tick_step):
            tx = pad_l + (yr_i / max(1, years)) * cw
            lbl = "0" if yr_i == 0 else f"{yr_i}Y"
            shapes.append(
                cv.Text(
                    x=tx,
                    y=pad_t + ch + 13.0,
                    value=lbl,
                    alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )
        return shapes

    return make_responsive_canvas(_draw, default_w=500.0, height=height)


def build_year_trend_chart(
    monthly: List[Dict[str, Any]],
    avg_spent: float,
    avg_label: str,
    month_names: List[str],
    p: Dict[str, str],
    scale: float = 1.0,
    cur: str = "",
    height: float = 215.0,
) -> ft.Container:
    """Responsive 12-month paired bar chart (Income vs. Spent) with dashed average spending line."""

    def _draw(w: float, h: float) -> List[cv.Shape]:
        shapes: List[cv.Shape] = []
        pad_l = 60.0
        pad_r = 14.0
        pad_t = 22.0
        pad_b = 30.0
        cw = max(120.0, w - pad_l - pad_r)
        ch = max(60.0, h - pad_t - pad_b)

        max_v = max(
            [max(float(b["income"]), float(b["spent"])) for b in monthly] + [avg_spent, 10.0]
        ) * 1.15

        grid_paint = paint(color=with_alpha(p["border_strong"], 0.2), stroke_width=1.0, style=ft.PaintingStyle.STROKE)
        for i in range(5):
            frac = i / 4.0
            y = pad_t + ch * (1.0 - frac)
            shapes.append(cv.Line(pad_l, y, pad_l + cw, y, paint=grid_paint))
            shapes.append(
                cv.Text(
                    x=pad_l - 6.0,
                    y=y,
                    value=compact_num(max_v * frac, cur),
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        slot_w = cw / 12.0
        bar_w = max(5.0, min(18.0, slot_w * 0.34))
        gap = max(2.0, bar_w * 0.16)
        for idx, b in enumerate(monthly):
            cx = pad_l + slot_w * (idx + 0.5)
            inc = max(0.0, float(b["income"]))
            sp = max(0.0, float(b["spent"]))
            ih = (inc / max_v) * ch
            sh = (sp / max_v) * ch
            if ih > 0.5:
                shapes.append(
                    cv.Rect(
                        x=cx - bar_w - gap / 2.0,
                        y=pad_t + ch - ih,
                        width=bar_w,
                        height=max(2.0, ih),
                        border_radius=ft.BorderRadius.only(top_left=4, top_right=4),
                        paint=paint(color="#10B981", style=ft.PaintingStyle.FILL),
                    )
                )
            if sh > 0.5:
                shapes.append(
                    cv.Rect(
                        x=cx + gap / 2.0,
                        y=pad_t + ch - sh,
                        width=bar_w,
                        height=max(2.0, sh),
                        border_radius=ft.BorderRadius.only(top_left=4, top_right=4),
                        paint=paint(color="#F43F5E", style=ft.PaintingStyle.FILL),
                    )
                )
            shapes.append(
                cv.Text(
                    x=cx,
                    y=pad_t + ch + 13.0,
                    value=month_names[idx] if idx < len(month_names) else str(idx + 1),
                    alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        if avg_spent > 0:
            ay = pad_t + ch * (1.0 - min(1.0, avg_spent / max_v))
            shapes.append(
                cv.Line(
                    pad_l,
                    ay,
                    pad_l + cw,
                    ay,
                    paint=paint(
                        color="#F59E0B",
                        stroke_width=1.6,
                        stroke_dash_pattern=[6, 4],
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Text(
                    x=pad_l + cw - 4.0,
                    y=max(10.0, ay - 9.0),
                    value=avg_label,
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=_ink("#F59E0B"), weight=ft.FontWeight.BOLD),
                )
            )
        return shapes

    return make_responsive_canvas(_draw, default_w=540.0, height=height)


def build_balance_curve_chart(
    balances: List[float],
    solid_until: int,
    today_index: Optional[int],
    x_labels: List[Tuple[int, str]],
    today_label: str,
    p: Dict[str, str],
    scale: float = 1.0,
    cur: str = "",
    height: float = 200.0,
) -> ft.Container:
    """Step line of the money left after each day of the period.

    Segments before `solid_until` are drawn solid (what already happened); later ones are faded (planned
    bills and dues). A dashed red line marks zero when the balance dips below it.
    """
    n = len(balances)

    def _draw(w: float, h: float) -> List[cv.Shape]:
        shapes: List[cv.Shape] = []
        pad_l, pad_r, pad_t, pad_b = 52.0, 14.0, 20.0, 28.0
        cw = max(120.0, w - pad_l - pad_r)
        ch = max(60.0, h - pad_t - pad_b)
        lo = min(0.0, min(balances))
        hi = max(0.0, max(balances))
        if hi - lo < 1.0:
            hi = lo + 1.0
        span = hi - lo
        hi += span * 0.06
        if lo < 0:
            lo -= span * 0.06
        span = hi - lo

        def X(i: int) -> float:
            return pad_l + cw * (i / max(1, n - 1))

        def Y(v: float) -> float:
            return pad_t + ch * (1.0 - (v - lo) / span)

        grid = paint(color=with_alpha(p["border_strong"], 0.2), stroke_width=1.0, style=ft.PaintingStyle.STROKE)
        for k in range(5):
            frac = k / 4.0
            y = pad_t + ch * (1.0 - frac)
            shapes.append(cv.Line(pad_l, y, pad_l + cw, y, paint=grid))
            shapes.append(
                cv.Text(
                    x=pad_l - 6.0,
                    y=y,
                    value=compact_num(lo + span * frac, cur),
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )
        if lo < 0 < hi:
            shapes.append(
                cv.Line(
                    pad_l, Y(0.0), pad_l + cw, Y(0.0),
                    paint=paint(color=p["danger_text"], stroke_width=1.4, stroke_dash_pattern=[5, 4], style=ft.PaintingStyle.STROKE),
                )
            )
        solid = paint(color=p["primary_text"], stroke_width=2.4, style=ft.PaintingStyle.STROKE)
        faded = paint(color=with_alpha(p["primary_text"], 0.38), stroke_width=2.4, style=ft.PaintingStyle.STROKE)
        for i in range(n - 1):
            pen = solid if i < solid_until else faded
            shapes.append(cv.Line(X(i), Y(balances[i]), X(i + 1), Y(balances[i]), paint=pen))
            if balances[i + 1] != balances[i]:
                shapes.append(cv.Line(X(i + 1), Y(balances[i]), X(i + 1), Y(balances[i + 1]), paint=pen))
        if today_index is not None and 0 <= today_index < n:
            tx = X(today_index)
            shapes.append(
                cv.Line(tx, pad_t, tx, pad_t + ch, paint=paint(color=with_alpha(p["muted"], 0.7), stroke_width=1.0, stroke_dash_pattern=[3, 3], style=ft.PaintingStyle.STROKE))
            )
            shapes.append(cv.Circle(tx, Y(balances[today_index]), 4.5, paint=paint(color=p["primary_text"], style=ft.PaintingStyle.FILL)))
            shapes.append(
                cv.Text(
                    x=tx, y=pad_t - 9.0, value=today_label, alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["primary_text"], weight=ft.FontWeight.BOLD),
                )
            )
        for idx, label in x_labels:
            shapes.append(
                cv.Text(
                    x=X(idx), y=pad_t + ch + 13.0, value=label, alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )
        return shapes

    return make_responsive_canvas(_draw, default_w=520.0, height=height)
