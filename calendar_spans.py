"""Tasks that last several days, laid out as bars across calendar weeks (no UI)."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

MAX_SPAN_DAYS = 366


class Segment(NamedTuple):
    """The part of a task that falls in one week. Columns are 0-6, first day of the week first."""

    task: Dict[str, Any]
    first: int
    last: int
    from_before: bool  # the task began in an earlier week
    goes_on: bool  # and continues in the next one


def _day(raw: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(raw or "").strip())
    except ValueError:
        return None


def span_of(task: Dict[str, Any]) -> Optional[Tuple[date, date]]:
    """(first day, last day) of a multi-day task, or None for a task on one day or none."""
    end, start = _day(task.get("due_date")), _day(task.get("start_date"))
    if end is None or start is None or not start < end or (end - start).days >= MAX_SPAN_DAYS:
        return None
    return start, end


def days_of(task: Dict[str, Any]) -> List[date]:
    """Every day a task is on: its range, its due date, or nothing."""
    span = span_of(task)
    if span is None:
        due = _day(task.get("due_date"))
        return [] if due is None else [due]
    return [span[0] + timedelta(days=n) for n in range((span[1] - span[0]).days + 1)]


def week_lanes(
    tasks: Sequence[Dict[str, Any]], week: Sequence[date], max_lanes: int, month: Optional[int] = None
) -> Tuple[List[List[Segment]], List[int]]:
    """Stack the multi-day tasks of one week into rows that do not overlap.

    ``month``: only the days of that month count (the calendar leaves the others blank), so a bar
    stops where the month does. Returns (rows, hidden): for each of the seven days, how many tasks did
    not fit under max_lanes; an empty list when all of them did.
    """
    shown = [d for d in week if month is None or d.month == month]
    if not shown:
        return [], []
    start, stop, base = shown[0], shown[-1], week[0]
    segments: List[Segment] = []
    for task in tasks:
        span = span_of(task)
        if span is None or span[1] < start or span[0] > stop:
            continue
        first, last = max(span[0], start), min(span[1], stop)
        segments.append(Segment(task, (first - base).days, (last - base).days, span[0] < start, span[1] > stop))
    segments.sort(key=lambda s: (s.first, -(s.last - s.first), str(s.task.get("title", "")).lower()))

    rows: List[List[Segment]] = []
    for seg in segments:
        for row in rows:
            if row[-1].last < seg.first:
                row.append(seg)
                break
        else:
            rows.append([seg])
    over = [seg for row in rows[max_lanes:] for seg in row]
    hidden = [sum(seg.first <= day <= seg.last for seg in over) for day in range(7)] if over else []
    return rows[:max_lanes], hidden


def color_indexes(tasks: Sequence[Dict[str, Any]], palette_size: int) -> Dict[Any, int]:
    """A colour number for each multi-day task, so that tasks overlapping in time never share one
    (while there are colours to spare). The same data always gives the same colours."""
    spans = []
    for task in tasks:
        span = span_of(task)
        if span is not None:
            spans.append((span[0], -(span[1] - span[0]).days, str(task.get("id")), span, task))
    spans.sort(key=lambda item: item[:3])
    chosen: Dict[Any, int] = {}
    for _start, _length, _key, span, task in spans:
        taken = {
            chosen[other.get("id")] for _s, _l, _k, other_span, other in spans
            if other.get("id") in chosen and other_span[0] <= span[1] and span[0] <= other_span[1]
        }
        chosen[task.get("id")] = next((n for n in range(palette_size) if n not in taken), len(chosen) % palette_size)
    return chosen


def is_weekend(day: date) -> bool:
    return day.weekday() >= 5
