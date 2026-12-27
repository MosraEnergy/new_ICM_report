"""Calendar ranges for daily transactions in weekly, monthly, and annual reports."""

from datetime import date, timedelta
from dateutil.relativedelta import relativedelta


def month_bounds(anchor_date: date) -> tuple[date, date]:
    """Return (first_day, last_day) of the calendar month containing anchor_date."""
    start = anchor_date.replace(day=1)
    end = start + relativedelta(months=1) - timedelta(days=1)
    return start, end


def diesel_periods(mode, week_start, previous_week=None, selected_month=None):
    """Inclusive daily ranges for WoW, MoM, YTD, and YoY modes.

    - WoW: Selected Sunday-Saturday week vs. previous available week.
    - MoM: Full selected calendar month (1st -> last day) vs. full previous
      calendar month (1st -> last day). Uses `selected_month` when provided,
      otherwise falls back to the calendar month of `week_start`.
    - YTD / YoY: Jan 1 through the selected week's Saturday (capped at Dec 31),
      compared against the prior year's equivalent window for YoY.
    """
    week_end = week_start + timedelta(days=6)
    if mode == "WoW":
        previous = ((previous_week, previous_week + timedelta(days=6))
                    if previous_week else None)
        return (week_start, week_end), previous
    if mode == "MoM":
        anchor = selected_month if selected_month is not None else week_start
        cur_start, cur_end = month_bounds(anchor)
        prev_anchor = cur_start - relativedelta(months=1)
        prev_start, prev_end = month_bounds(prev_anchor)
        return (cur_start, cur_end), (prev_start, prev_end)
    if mode in {"YTD", "YoY"}:
        current = (week_start.replace(month=1, day=1),
                   min(week_end, week_start.replace(month=12, day=31)))
        comparison_end = current[1] - timedelta(weeks=52)
        previous = ((comparison_end.replace(month=1, day=1), comparison_end)
                    if mode == "YoY" else None)
        return current, previous
    raise ValueError(f"Unknown comparison mode: {mode}")


# Alias used by requisitions and any other daily-dated modules
comparison_periods = diesel_periods
