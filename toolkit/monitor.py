"""Seasonality-aware alerts and event impact on daily data. The export and the pulls are daily: there are no hours.

Alerts: for each segment and the whole site the recent days are compared with what was EXPECTED for those exact days.
That is the same weekday over the baseline weeks, scaled by how the same weeks moved a year earlier when that data
exists, which covers holidays and seasons. An alert needs BOTH your size threshold AND a weekday-matched test beyond
normal variation (p < alpha), with the segment above your clicks floor. Events near the recent days are listed with
each alert: Google updates, releases, tests and migrations.

Event impact: for each event in the range the days after are tested against the same number of days before,
weekday-matched, overall and per segment. Other events that overlap are flagged, because then the effects cannot be
separated."""
import datetime as dt
from . import stats as S
from .reports import events_between, all_events

D = dt.date.fromisoformat


def _series(rows):
    """Rows of daily_segments -> {segment: {day: clicks}}, plus '(all)'."""
    clicks_by_segment = {}
    for row in rows:
        for segment in (row["segment"], "(all)"):
            clicks_by_day = clicks_by_segment.setdefault(segment, {})
            clicks_by_day[row["day"]] = clicks_by_day.get(row["day"], 0) + (row["clicks"] or 0)
    return clicks_by_segment


def _span(start, end):
    return [(start + dt.timedelta(days=offset)).isoformat() for offset in range((end - start).days + 1)]


def alerts(fetch, cfg, end, recent_days=7, baseline_weeks=8, drop_pct=None, min_clicks=0, alpha=None):
    """fetch(start, end) -> daily_segments rows. Returns (rows, notes). drop_pct is YOUR threshold. None reports only."""
    alpha = alpha if alpha is not None else cfg.get("stats", {}).get("alpha", 0.05)
    recent_end = D(end)
    recent_start = recent_end - dt.timedelta(days=recent_days - 1)
    baseline_start = recent_start - dt.timedelta(weeks=baseline_weeks)
    baseline_end = recent_start - dt.timedelta(days=1)
    year_back = dt.timedelta(days=364)
    this_year = _series(fetch(baseline_start.isoformat(), recent_end.isoformat()))
    last_year = _series(fetch((baseline_start - year_back).isoformat(), (recent_end - year_back).isoformat()))
    # Only days with data are used. An excluded or missing day is not zero clicks.
    days_with_data = set(this_year.get("(all)", {}))
    recent_dates = [day for day in _span(recent_start, recent_end) if day in days_with_data]
    baseline_dates = [day for day in _span(baseline_start, baseline_end) if day in days_with_data]
    last_year_recent = [(D(day) - year_back).isoformat() for day in recent_dates]
    last_year_baseline = [(D(day) - year_back).isoformat() for day in baseline_dates]
    near = events_between(cfg, recent_start - dt.timedelta(days=3), recent_end)
    rows, notes = [], []
    if len(recent_dates) < recent_days:
        notes.append(f"recent days with data: {len(recent_dates)} of {recent_days}")
    for segment, clicks_by_day in sorted(this_year.items()):
        if not recent_dates:
            break
        baseline_values = [clicks_by_day.get(day, 0) for day in baseline_dates]
        recent_values = [clicks_by_day.get(day, 0) for day in recent_dates]
        if not any(baseline_values):
            continue
        # Medians, so one spike day in the baseline does not move the expectation.
        expected_by_day = S.median_by_weekday(baseline_dates, baseline_values, recent_dates)
        last_year_clicks = last_year.get(segment, {})
        last_year_baseline_values = [last_year_clicks.get(day) for day in last_year_baseline]
        last_year_recent_values = [last_year_clicks.get(day) for day in last_year_recent]
        if (all(value is not None for value in last_year_baseline_values + last_year_recent_values)
                and sum(last_year_baseline_values) > 0):
            last_year_expected = S.median_by_weekday(last_year_baseline, last_year_baseline_values, last_year_recent)
            last_year_expected_sum = sum(value for value in last_year_expected if value is not None)
            factor = sum(last_year_recent_values) / last_year_expected_sum if last_year_expected_sum else 1.0
            seasonal = f"x{factor:.3f} from last year"
        else:
            factor, seasonal = 1.0, "none (no complete data a year earlier)"
        expected = sum(value for value in expected_by_day if value is not None) * factor
        actual = sum(recent_values)
        deviation = 100 * (actual / expected - 1) if expected else None
        p = S.stratified_rank_test([value / factor for value in recent_values], baseline_values, recent_dates,
                                   baseline_dates, n=4000)["p"]
        baseline_clicks_per_day = sum(baseline_values) / len(baseline_values)
        alert = (drop_pct is not None and deviation is not None and deviation < 0 and deviation <= -abs(drop_pct)
                 and p < alpha and baseline_clicks_per_day >= (min_clicks or 0))
        rows.append({"segment": segment, "recent_clicks": actual, "expected_clicks": round(expected, 1),
                     "deviation_pct": round(deviation, 1) if deviation is not None else None, "p": round(p, 4),
                     "seasonal_adjustment": seasonal, "baseline_clicks_per_day": round(baseline_clicks_per_day, 2),
                     "alert": alert, "events_near": "; ".join(near)})
    notes.append(f"recent {recent_start}..{recent_end} against the same weekdays over {baseline_start}..{baseline_end}, scaled by last year's same weeks where available; "
                 f"an alert needs a fall of at least your threshold ({drop_pct if drop_pct is not None else 'none set'}%), "
                 f"p < {alpha} (weekday-stratified rank test: robust to spike days) and at least {min_clicks or 0} baseline clicks per day")
    notes.append("data is daily: the bulk export and these pulls have no hours (the Search Console API offers hourly data for recent days with dataState=hourly_all; not pulled here)")
    return rows, notes


def event_impact(fetch, cfg, start, end, days=14, alpha=None):
    """For each event in start..end: `days` after, from the event day, against `days` before, weekday-matched."""
    alpha = alpha if alpha is not None else cfg.get("stats", {}).get("alpha", 0.05)
    events = [event for event in all_events(cfg) if D(start) <= event[0] <= D(end)]
    rows, notes = [], []
    for event_start, event_end, label in events:
        before_start = event_start - dt.timedelta(days=days)
        before_end = event_start - dt.timedelta(days=1)
        after_start = event_start
        after_end = event_start + dt.timedelta(days=days - 1)
        clicks_by_segment = _series(fetch(before_start.isoformat(), after_end.isoformat()))
        own = label + f" ({event_start}{'..' + str(event_end) if event_end and event_end != event_start else ''})"
        # Compared by full label, so another update of the same type still counts as an overlap.
        other = [event for event in events_between(cfg, before_start, after_end) if event != own]
        days_with_data = set(clicks_by_segment.get("(all)", {}))
        before_dates = [day for day in _span(before_start, before_end) if day in days_with_data]
        after_dates = [day for day in _span(after_start, after_end) if day in days_with_data]
        if len(before_dates) < 3 or len(after_dates) < 3:
            notes.append(f"{own}: not measured, {len(after_dates)} days with data after and {len(before_dates)} before (3 needed)")
            continue
        for segment, clicks_by_day in sorted(clicks_by_segment.items()):
            before_values = [clicks_by_day.get(day, 0) for day in before_dates]
            after_values = [clicks_by_day.get(day, 0) for day in after_dates]
            if not any(before_values) and not any(after_values):
                continue
            test = S.permutation_test(after_values, before_values, after_dates, before_dates, n=4000)
            interval = S.bootstrap_diff(after_values, before_values, after_dates, before_dates, n=2000)
            rows.append({"event": f"{label} ({event_start})", "segment": segment,
                         # the weekday-adjusted means the change is computed from: equal to the raw means for whole weeks
                         "clicks_per_day_before": round(interval["base"], 2),
                         "clicks_per_day_after": round(interval["now"], 2),
                         "change_pct": round(interval["pct"], 1) if interval["pct"] is not None else None,
                         "pct_ci_95": f"{interval['pct_ci'][0]:.1f}..{interval['pct_ci'][1]:.1f}" if interval["pct_ci"][0] is not None else "",
                         "p": round(test["p"], 4), "beyond_normal_variation": test["p"] < alpha,
                         "days_before": len(before_dates), "days_after": len(after_dates),
                         "overlapping_events": "; ".join(other)})
    if not events:
        notes.append("no events in this range: add releases, tests and migrations with `event add`")
    notes.append(f"each event: up to {days} days from the event day against the {days} days before, days with data only, weekday-matched; "
                 "an overlapping event means the two cannot be separated; a change after an event is timing, not proof of cause")
    return rows, notes
