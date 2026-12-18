"""A search performance dashboard: one page, a grid of panels, standard library only, no external requests.

  python3 -m toolkit.run dashboard                                        the latest 28 days against the 28 before
  python3 -m toolkit.run dashboard --start 2026-09-10 --end 2026-10-07    a chosen period against the one before
  python3 -m toolkit.run dashboard runs/<folder>                          from an existing run folder

It reads whatever the config names, the local database or BigQuery, so it shows the latest data each time it runs.
Overview first and detail below: stat tiles with the value, the absolute and percentage change and whether the change
is beyond normal day-to-day variation; a main chart of the metric chosen on a tile, with the 7-day average over faint
daily values, the comparison period behind it day for day and Google updates as shaded bands with markers under the
axis; the top queries; small multiples of all four metrics; what drove the change; the pages and queries that gained
and lost most; top pages, countries and devices. Colour carries direction only. Rises and falls also carry a sign and
every chart has its numbers in a tooltip or a table."""
import csv
import html
import json
import math
import os

REPORTS_USED = ["daily_both", "contribution", "query_classes", "ctr_drivers", "devices", "countries", "movers"]

CSS = """
:root{--bg:#eef0f3;--panel:#ffffff;--border:#dde0e5;--ink:#15171a;--ink2:#5d626b;--grid:#edeff2;--now:#2a78d6;--fill:rgba(42,120,214,.12);
--prev:#9a9892;--good:#2a78d6;--bad:#e34948;--band:rgba(120,118,112,.12);--chip:#f4f5f7}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0e1020;--panel:#1a1d33;--border:#2a2e4a;--ink:#eceef6;--ink2:#9da2bd;
--grid:#262a44;--now:#4ea1ff;--fill:rgba(78,161,255,.16);--prev:#6b7090;--good:#3987e5;--bad:#e66767;--band:rgba(157,162,189,.10);--chip:#22263f;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0e1020;--panel:#1a1d33;--border:#2a2e4a;--ink:#eceef6;--ink2:#9da2bd;--grid:#262a44;--now:#4ea1ff;
--fill:rgba(78,161,255,.16);--prev:#6b7090;--good:#3987e5;--bad:#e66767;--band:rgba(157,162,189,.10);--chip:#22263f;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:13px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
main{padding:14px max(14px,env(safe-area-inset-left,0px)) 28px}
header{display:flex;flex-wrap:wrap;gap:6px 8px;align-items:center;margin:0 0 12px}
h1{font-size:17px;margin:0 10px 0 0;font-weight:650}
.chip{background:var(--chip);border:1px solid var(--border);border-radius:6px;padding:2px 9px;color:var(--ink2);font-size:12px}
.toggles{margin-left:auto;display:flex;flex-wrap:wrap;gap:12px;color:var(--ink2);font-size:12px;align-items:center}
.toggles label{cursor:pointer}
button.theme{background:var(--chip);border:1px solid var(--border);border-radius:6px;color:var(--ink2);font:inherit;font-size:12px;cursor:pointer;padding:2px 9px}
.grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:10px}
.panel{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:12px 14px;min-width:0}
.panel h2{font-size:13px;font-weight:600;margin:0 0 8px;color:var(--ink);display:flex;justify-content:space-between;gap:8px}
.panel h2 .badge{color:var(--ink2);font-weight:500}
.w3{grid-column:span 3}.w4{grid-column:span 4}.w6{grid-column:span 6}.w8{grid-column:span 8}.w12{grid-column:span 12}
@media (max-width:1000px){.w3{grid-column:span 6}.w4,.w6,.w8{grid-column:span 12}}
@media (max-width:520px){.w3{grid-column:span 12}}
@media (max-width:640px){.main{display:none}}  /* the small multiples below show the same series at a readable size */
.tile{cursor:pointer}.tile[aria-pressed="true"]{box-shadow:inset 0 0 0 2px var(--now)}
.tile .v{font-size:44px;font-weight:650;line-height:1.05;letter-spacing:-.5px;margin:2px 0 4px}
.tile .d{font-size:14px;font-weight:600}.tile .s{font-size:12px;color:var(--ink2)}
.good{color:var(--good)}.bad{color:var(--bad)}.flat{color:var(--ink2)}
svg{display:block;width:100%;height:auto;overflow:visible}
svg text{fill:var(--ink2);font-size:11px}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;color:var(--ink2);font-size:12px;margin:0 0 6px}
.key{display:inline-block;width:14px;height:0;border-top:2px solid;vertical-align:middle;margin-right:5px}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{padding:4px 6px;border-bottom:1px solid var(--grid);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left;white-space:normal;overflow-wrap:anywhere}
th{color:var(--ink2);font-weight:600;font-size:11.5px}
tr.group th{color:var(--ink);text-align:left;padding-top:8px}
td.bar{width:26%;padding:4px 0}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.sub{color:var(--ink2);font-size:11.5px;margin:6px 0 0}
.hero{display:none}.hero.on{display:block}
body.no-updates .update,body.no-outliers .outlier{display:none}
.tip{position:fixed;pointer-events:none;background:var(--panel);color:var(--ink);border:1px solid var(--border);border-radius:6px;
padding:6px 8px;font-size:12px;display:none;box-shadow:0 4px 14px rgba(0,0,0,.25);white-space:pre}
ol.findings li{margin:0 0 4px}
:focus-visible{outline:2px solid var(--now);outline-offset:2px}
"""

JS = """
const tip=document.querySelector('.tip');
const show=(e,t)=>{tip.textContent=t;tip.style.display='block';tip.style.left=Math.min(e.clientX+12,innerWidth-280)+'px';tip.style.top=(e.clientY+12)+'px'};
const hide=()=>{tip.style.display='none'};
document.querySelectorAll('[data-tip]').forEach(el=>{el.addEventListener('mousemove',e=>show(e,el.dataset.tip));el.addEventListener('mouseleave',hide)});
document.querySelectorAll('svg[data-series]').forEach(svg=>{
  const d=JSON.parse(svg.dataset.series), line=svg.querySelector('.cross');
  svg.addEventListener('mousemove',e=>{const r=svg.getBoundingClientRect(), vb=svg.viewBox.baseVal;
    const x=(e.clientX-r.left)*vb.width/r.width; let i=Math.round((x-d.left)/d.step); i=Math.max(0,Math.min(d.rows.length-1,i));
    line.setAttribute('x1',d.left+i*d.step); line.setAttribute('x2',d.left+i*d.step); line.style.display=''; show(e,d.rows[i])});
  svg.addEventListener('mouseleave',()=>{line.style.display='none';hide()})});
const pick=m=>{document.querySelectorAll('.tile').forEach(t=>t.setAttribute('aria-pressed',t.dataset.metric===m));
  document.querySelectorAll('.hero').forEach(h=>h.classList.toggle('on',h.dataset.metric===m))};
document.querySelectorAll('.tile').forEach(t=>{t.addEventListener('click',()=>pick(t.dataset.metric));
  t.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(t.dataset.metric)}})});
document.querySelectorAll('[data-toggle]').forEach(box=>box.addEventListener('change',()=>document.body.classList.toggle('no-'+box.dataset.toggle,!box.checked)));
const themeButton=document.querySelector('button.theme');
if(themeButton)themeButton.addEventListener('click',()=>{const r=document.documentElement;
  const dark=r.dataset.theme?r.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches; r.dataset.theme=dark?'light':'dark'});
"""

# key, label, value format, change format, lower is better
METRICS = [
    ("clicks", "Clicks per day", "{:,.1f}", "{:+,.1f}", False),
    ("impressions", "Impressions per day", "{:,.0f}", "{:+,.0f}", False),
    ("ctr", "CTR", "{:.2f}%", "{:+.2f} pts", False),
    ("position", "Average position", "{:.1f}", "{:+.1f} places", True),
]


def esc(value):
    return html.escape("" if value is None else str(value))


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _nice_ceiling(value):
    """The smallest round number (1, 2, 2.5 or 5 times a power of ten) at or above the value, for axis ticks."""
    if value <= 0:
        return 1
    power = 10 ** math.floor(math.log10(value))
    for factor in (1, 2, 2.5, 5, 10):
        if factor * power >= value:
            return factor * power
    return 10 * power


def _short(url):
    """A page URL without its scheme and host, so long URLs read as paths."""
    rest = url.split("://", 1)[-1]
    return "/" + rest.split("/", 1)[1] if "/" in rest else "/"


def _signed(text):
    return text.replace("-", "−")


def _runs(folder):
    out = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        manifest_path = os.path.join(path, "manifest.json")
        if not os.path.exists(manifest_path):
            continue
        manifest = json.load(open(manifest_path))
        rows_path = os.path.join(path, "result.csv")
        rows = list(csv.DictReader(open(rows_path, newline=""))) if os.path.exists(rows_path) and os.path.getsize(rows_path) else []
        out.setdefault(manifest.get("report", name), []).append((manifest, rows))
    return out


def _rolling(values, window=7):
    """Trailing average over up to `window` days; None where no day in the window has a value."""
    out = []
    for index in range(len(values)):
        recent = [value for value in values[max(0, index - window + 1):index + 1] if value is not None]
        out.append(sum(recent) / len(recent) if recent else None)
    return out


def _series(by_period):
    """Daily values of each metric for both periods: clicks, impressions, CTR in percent, average position."""
    out = {}
    for period, rows in by_period.items():
        clicks = [num(row["clicks"]) or 0 for row in rows]
        impressions = [num(row["impressions"]) or 0 for row in rows]
        positions = [num(row["position_sum"]) or 0 for row in rows]
        out[period] = {"clicks": clicks, "impressions": impressions,
                       "ctr": [c / i * 100 if i else None for c, i in zip(clicks, impressions)],
                       "position": [p / i + 1 if i else None for p, i in zip(positions, impressions)],
                       "_totals": (sum(clicks), sum(impressions), sum(positions), len(rows))}
    return out


def _aligned(series, days, window):
    """Each chart series on the full calendar of its period, None on a day with no data, so the current and comparison
    periods line up day for day by date even when a day is missing."""
    import datetime as dt
    out, calendars = {}, {}
    for period, name in (("now", "current"), ("prev", "comparison")):
        first, last = (window.get(name) or [None, None])[:2]
        if not first:
            calendars[period] = days[period]
            out[period] = {key: list(series[period][key]) for key in ("clicks", "impressions", "ctr", "position")}
            continue
        start, end = dt.date.fromisoformat(str(first)[:10]), dt.date.fromisoformat(str(last)[:10])
        calendars[period] = [(start + dt.timedelta(days=n)).isoformat() for n in range((end - start).days + 1)]
        index = {day: n for n, day in enumerate(days[period])}
        out[period] = {key: [series[period][key][index[day]] if day in index else None for day in calendars[period]]
                       for key in ("clicks", "impressions", "ctr", "position")}
    return out, calendars


def _headline(series, period, key):
    clicks, impressions, positions, days = series[period]["_totals"]
    if not days:
        return None
    if key == "clicks":
        return clicks / days
    if key == "impressions":
        return impressions / days
    if key == "ctr":
        return clicks / impressions * 100 if impressions else None
    return positions / impressions + 1 if impressions else None


def _variation(series, days, key):
    """Whether the change is beyond normal day-to-day variation, from the toolkit's weekday-matched tests."""
    from . import stats
    now, prev = series["now"], series["prev"]
    try:
        if key in ("clicks", "impressions"):
            p = stats.permutation_test(now[key], prev[key], days["now"], days["prev"], n=2000)["p"]
        elif key == "ctr":
            p = stats.bootstrap_ratio(now["clicks"], now["impressions"], prev["clicks"], prev["impressions"], days["now"], days["prev"], n=1000)["p"]
        else:
            sums = lambda period: [(value - 1) * impressions for value, impressions in zip(series[period]["position"], series[period]["impressions"])
                                   if value is not None]
            weights = lambda period: [impressions for impressions in series[period]["impressions"] if impressions]
            p = stats.bootstrap_ratio(sums("now"), weights("now"), sums("prev"), weights("prev"), None, None, n=1000)["p"]
    except (ValueError, ZeroDivisionError):
        return "no test"
    return "beyond normal variation" if p < 0.05 else "within normal variation"


def _sparkline(now, prev, invert=False):
    values = [value for value in _rolling(now) + _rolling(prev) if value is not None]
    if len(values) < 2:
        return ""
    low, high = min(values), max(values)
    span = (high - low) or 1
    y = (lambda value: 3 + (value - low) / span * 30) if invert else (lambda value: 33 - (value - low) / span * 30)
    step = 100 / max(1, max(len(now), len(prev)) - 1)

    def line(series, colour, width, dashed=False):
        points = [(index, value) for index, value in enumerate(_rolling(series)) if value is not None]
        if len(points) < 2:
            return ""
        coords = " ".join(f"{index * step:.1f},{y(value):.1f}" for index, value in points)
        dash = " stroke-dasharray='3 3'" if dashed else ""
        return f"<polyline points='{coords}' fill=none stroke='{colour}' stroke-width={width}{dash} vector-effect=non-scaling-stroke />"
    return (f"<svg viewBox='0 0 100 36' preserveAspectRatio='none' style='height:36px;margin-top:8px' role='img' "
            f"aria-label='7-day average, current period and comparison period'>{line(prev, 'var(--prev)', 1.2, True)}{line(now, 'var(--now)', 2)}</svg>")


def tile(key, label, value_format, change_format, lower_better, series, days, selected, chart):
    now, prev = _headline(series, "now", key), _headline(series, "prev", key)
    if now is None:
        return ""
    change = now - prev if prev is not None else None
    if change is None or abs(change) < 1e-9:
        tone, arrow = "flat", ""
    else:
        improved = change < 0 if lower_better else change > 0
        tone = "good" if improved else "bad"
        arrow = "▲ " if change > 0 else "▼ "
    percent = f"  {_signed(f'{change / prev * 100:+.1f}')}%" if prev and key != "position" else ""
    change_text = "no comparison" if change is None else arrow + _signed(change_format.format(change)) + percent
    return (f"<div class='panel w3 tile' role=button tabindex=0 data-metric={key} aria-pressed={'true' if selected else 'false'}>"
            f"<h2>{esc(label)}</h2><div class=v>{value_format.format(now)}</div>"
            f"<div class='d {tone}'>{esc(change_text)}</div>"
            f"<div class=s>{'against ' + value_format.format(prev) + ', ' + esc(_variation(series, days, key)) if prev is not None else 'no comparison data'}</div>"
            f"{_sparkline(chart['now'][key], chart['prev'][key], invert=lower_better)}</div>")


def time_chart(key, label, days_now, days_prev, now, prev, bands, invert=False, height=300, compact=False):
    """Daily values faint, 7-day averages bold with a light fill under the current period, the comparison period behind
    it day for day. Google updates are bands with a marker under the axis. A day outside the scale is a hollow marker
    at the edge, so one spike does not flatten the rest."""
    width = 420 if compact else 1000
    left, right, top = (40 if compact else 52), 10, 12
    bottom = 24 if compact else 42
    count = len(now)
    values = sorted(value for value in now + prev if value is not None)
    if count < 2 or not values:
        return ""
    if invert:
        low = max(0, math.floor(values[int(0.05 * (len(values) - 1))] * 0.9))
        high = _nice_ceiling(values[int(0.95 * (len(values) - 1))] * 1.05)
    else:
        low = 0
        high = _nice_ceiling(values[int(0.95 * (len(values) - 1))] * 1.15)
    span = (high - low) or 1
    plot_bottom = height - bottom
    step = (width - left - right) / (count - 1)
    x = lambda index: left + index * step

    def y(value):
        share = (min(max(value, low), high) - low) / span
        return top + (plot_bottom - top) * (share if invert else 1 - share)
    decimals = 2 if key == "ctr" else 1 if key == "position" else 0
    fmt = lambda value: "no data" if value is None else f"{value:,.{decimals}f}"
    rows = [f"{days_now[index]}   {fmt(now[index])}\n{days_prev[index] if index < len(days_prev) else 'no day'}   "
            f"{fmt(prev[index]) if index < len(prev) else 'no data'}   (comparison)" for index in range(count)]
    out = [f"<svg viewBox='0 0 {width} {height}' role='img' aria-label='{esc(label)}: current period and comparison period by day' "
           f"data-series='{esc(json.dumps(dict(left=left, step=step, rows=rows)))}'>"]
    for start, end, name in bands:
        inside = [index for index, day in enumerate(days_now) if start <= day <= (end or "9999")]
        if not inside:
            continue
        x0, x1 = max(left, x(inside[0]) - step / 2), min(width - right, x(inside[-1]) + step / 2)
        text = f"{name}: {start} to {end or 'ongoing'}"
        out.append(f"<g class=update><rect x={x0:.1f} y={top} width={x1 - x0:.1f} height={plot_bottom - top} fill='var(--band)' data-tip='{esc(text)}' />")
        if not compact and days_now[0] <= start <= days_now[-1]:
            out.append(f"<path d='M{x(inside[0]):.1f},{plot_bottom + 3} l-6,10 h12 z' fill='var(--ink2)' data-tip='{esc(text)}' />")
        out.append("</g>")
    ticks = 2 if compact else 4
    for tick in range(ticks + 1):
        value = low + span * tick / ticks
        tick_decimals = 1 if key in ("ctr", "position") and span < 10 else 0
        out.append(f"<line x1={left} x2={width - right} y1={y(value):.1f} y2={y(value):.1f} stroke='var(--grid)' />"
                   f"<text x={left - 8} y={y(value) + 4:.1f} text-anchor=end>{value:,.{tick_decimals}f}</text>")

    def points(series):
        return [(x(index), y(value)) for index, value in enumerate(series[:count]) if value is not None]

    def path(series, colour, stroke_width, dashed=False, faint=False):
        pts = points(series)
        if len(pts) < 2:
            return ""
        d = "M" + " L".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        dash = " stroke-dasharray='5 4'" if dashed else ""
        opacity = " stroke-opacity=.3" if faint else ""
        return f"<path d='{d}' fill=none stroke='{colour}' stroke-width={stroke_width}{dash}{opacity} stroke-linejoin=round stroke-linecap=round />"
    average_now = _rolling(now)
    fill_points = points(average_now)
    if len(fill_points) > 1 and not invert:
        edge = top if invert else plot_bottom
        area = (f"M{fill_points[0][0]:.1f},{edge} L" + " L".join(f"{px:.1f},{py:.1f}" for px, py in fill_points)
                + f" L{fill_points[-1][0]:.1f},{edge} Z")
        out.append(f"<path d='{area}' fill='var(--fill)' stroke=none />")
    out.append(path(prev, "var(--prev)", 1, faint=True))
    out.append(path(now, "var(--now)", 1, faint=True))
    out.append(path(_rolling(prev), "var(--prev)", 1.6, dashed=True))
    out.append(path(average_now, "var(--now)", 2.6))
    for series, colour in ((prev, "var(--prev)"), (now, "var(--now)")):
        for index, value in enumerate(series[:count]):
            if value is not None and (value > high or value < low):
                above = value > high
                edge_y = top + 5 if above != invert else plot_bottom - 5
                out.append(f"<circle class=outlier cx={x(index):.1f} cy={edge_y:.1f} r=4.5 fill='var(--panel)' stroke='{colour}' stroke-width=1.6 "
                           f"data-tip='{esc(f'{fmt(value)}, outside the scale')}' />")
    every = max(1, count // (4 if compact else 7))
    for index in range(0, count, every):
        out.append(f"<text x={x(index):.1f} y={height - 6} text-anchor=middle>{esc(days_now[index][5:])}</text>")
    out.append(f"<line class=cross x1=0 x2=0 y1={top} y2={plot_bottom} stroke='var(--ink2)' style='display:none' /></svg>")
    return "".join(out)


def _bar(change, largest):
    width = abs(change) / (largest or 1) * 48
    return (f"<svg viewBox='0 0 100 10' preserveAspectRatio='none' style='height:10px'><line x1=50 x2=50 y1=0 y2=10 stroke='var(--ink2)' />"
            f"<rect x={50 if change >= 0 else 50 - width:.1f} y=2 width={max(width, 0.6):.1f} height=6 rx=1 "
            f"fill='var({'--good' if change >= 0 else '--bad'})' /></svg>")


def diverging_table(rows, name_key, before_key, now_key, change_key, unit, decimals=2, floor=None, top=8):
    """Rows sorted by size of change, with before and now columns and a signed bar on a zero line."""
    items = []
    for row in rows:
        change = num(row.get(change_key))
        if change is None:
            continue
        before, now = num(row.get(before_key)), num(row.get(now_key))
        if floor is not None and max(before or 0, now or 0) < floor:
            continue
        items.append((row[name_key], before, now, change))
    items.sort(key=lambda item: abs(item[3]), reverse=True)
    items = items[:top]
    if not items:
        return "<p class=sub>No rows above the floor.</p>"
    largest = max(abs(item[3]) for item in items)
    show_values = any(item[1] is not None for item in items)
    fmt = lambda value: "" if value is None else f"{value:,.{decimals}f}"
    head = "<th>before</th><th>now</th>" if show_values else ""
    body = "".join(f"<tr><td>{esc(name)}</td>" + (f"<td>{fmt(before)}</td><td>{fmt(now)}</td>" if show_values else "")
                   + f"<td>{_signed(f'{change:+,.{decimals}f}')}</td><td class=bar>{_bar(change, largest)}</td></tr>"
                   for name, before, now, change in items)
    return (f"<table><thead><tr><th>{esc(name_key.replace('_', ' '))}</th>{head}<th>change {esc(unit)}</th><th><span class=vh>bar</span></th></tr></thead>"
            f"<tbody>{body}</tbody></table>")


def movers_table(rows, level, floor_impressions, top=5):
    """Top gains and top losses by change in clicks per day, with position before and now."""
    items = [row for row in rows if row.get("level") == level
             and max(num(row.get("impressions_per_day_now")) or 0, num(row.get("impressions_per_day_prev")) or 0) >= floor_impressions]
    change = lambda row: num(row["clicks_change_per_day"]) or 0
    gains = sorted((row for row in items if change(row) > 0), key=lambda row: -change(row))[:top]
    losses = sorted((row for row in items if change(row) < 0), key=change)[:top]
    if not gains and not losses:
        return "<p class=sub>No rows above the floor.</p>"
    largest = max(abs(change(row)) for row in gains + losses)

    def position(row):
        before, now = num(row.get("position_prev")), num(row.get("position_now"))
        return "" if before is None or now is None else f"{before:.1f} → {now:.1f}"
    body = []
    for heading, group in (("Gained", gains), ("Lost", losses)):
        if not group:
            continue
        body.append(f"<tr class=group><th colspan=6>{heading}</th></tr>")
        for row in group:
            name = _short(row["key"]) if level == "page" else row["key"]
            body.append(f"<tr><td title='{esc(row['key'])}'>{esc(name)}</td><td>{num(row['clicks_per_day_prev']):,.2f}</td>"
                        f"<td>{num(row['clicks_per_day_now']):,.2f}</td><td>{_signed(f'{change(row):+,.2f}')}</td>"
                        f"<td>{esc(position(row))}</td><td class=bar>{_bar(change(row), largest)}</td></tr>")
    return (f"<table><thead><tr><th>{esc(level)}</th><th>before /day</th><th>now /day</th><th>change</th><th>position</th><th><span class=vh>bar</span></th></tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table>")


def top_table(rows, level, top=10):
    """The pages or queries with the most clicks now: clicks and impressions per day, CTR, position."""
    items = [row for row in rows if row.get("level") == f"top {level}" and (num(row.get("clicks_per_day_now")) or 0) > 0][:top]
    if not items:
        return "<p class=sub>No rows.</p>"
    def position(row):
        value = num(row.get("position_now"))
        return "" if value is None else f"{value:.1f}"
    body = "".join(
        f"<tr><td title='{esc(row['key'])}'>{esc(_short(row['key']) if level == 'page' else row['key'])}</td>"
        f"<td>{num(row['clicks_per_day_now']):,.1f}</td><td>{num(row['impressions_per_day_now']):,.0f}</td>"
        f"<td>{(num(row['ctr_now']) or 0) * 100:.1f}%</td><td>{position(row)}</td></tr>"
        for row in items)
    return (f"<table><thead><tr><th>{esc(level)}</th><th>clicks /day</th><th>impr. /day</th><th>CTR</th><th>position</th></tr></thead>"
            f"<tbody>{body}</tbody></table>")


def dashboard(folder, cfg=None):
    folder = os.path.abspath(folder)
    runs = _runs(folder)
    if "daily_both" not in runs:
        raise SystemExit("dashboard needs a folder with daily data: run `dashboard`, or use an `ask diagnose` folder")
    findings_path = os.path.join(folder, "findings.json")
    findings = json.load(open(findings_path)) if os.path.exists(findings_path) else None
    manifest, daily = runs["daily_both"][0]
    window = manifest.get("windows", [{}])[0]
    by_period = {period: sorted((row for row in daily if row["period"] == period), key=lambda row: row["day"]) for period in ("now", "prev")}
    days = {period: [row["day"][:10] for row in by_period[period]] for period in by_period}
    series = _series(by_period)
    chart, calendar = _aligned(series, days, window)

    bands = []
    if cfg:
        from .reports import all_events
        bands = [(str(start), str(end) if end else None, label) for start, end, label in all_events(cfg) if label.startswith("google")]

    panels = [tile(key, label, value_format, change_format, lower, series, days, key == "clicks", chart)
              for key, label, value_format, change_format, lower in METRICS]
    heroes = []
    for key, label, value_format, _change, lower in METRICS:
        badge = value_format.format(_headline(series, "now", key) or 0)
        heroes.append(f"<div class='hero{' on' if key == 'clicks' else ''}' data-metric={key}><h2>{esc(label)}<span class=badge>{esc(badge)}</span></h2>"
                      + time_chart(key, label, calendar["now"], calendar["prev"], chart["now"][key], chart["prev"][key], bands, invert=lower) + "</div>")
    legend = ("<div class=legend><span><span class=key style='border-color:var(--now)'></span>7-day average, this period (fewer days in the first six)</span>"
              "<span><span class=key style='border-color:var(--prev);border-top-style:dashed'></span>7-day average, comparison period, day for day</span>"
              "<span>faint lines: each day</span>" + ("<span>shaded, ▲ under the axis: a Google update</span>" if bands else "")
              + "<span>○ a day outside the scale</span></div>")
    panels.append(f"<section class='panel w8 main'>{legend}{''.join(heroes)}<p class=sub>Choose a tile above to change the metric.</p></section>")
    movers = runs.get("movers") or runs.get("segment_drill")
    movers_rows = movers[0][1] if movers else []
    panels.append(f"<section class='panel w4'><h2>Top queries<span class=badge>this period</span></h2>{top_table(movers_rows, 'query')}</section>")
    for key, label, value_format, _change, lower in METRICS:
        badge = value_format.format(_headline(series, "now", key) or 0)
        panels.append(f"<section class='panel w3'><h2>{esc(label)}<span class=badge>{esc(badge)}</span></h2>"
                      + time_chart(key, label, calendar["now"], calendar["prev"], chart["now"][key], chart["prev"][key], bands, invert=lower,
                                   height=170, compact=True) + "</section>")
    clicks_now = _headline(series, "now", "clicks") or 0
    if "contribution" in runs:
        panels.append("<section class='panel w6'><h2>What drove the change<span class=badge>clicks per day by segment</span></h2>"
                      + diverging_table(runs["contribution"][0][1], "segment", "clicks_per_day_prev", "clicks_per_day_now", "clicks_change_per_day",
                                        "per day", floor=max(0.5, clicks_now * 0.02)) + "</section>")
    if "ctr_drivers" in runs:
        part_rows = runs["ctr_drivers"][0][1]
        parts = [{"part": label, "pts": sum(num(row.get(column)) or 0 for row in part_rows) * 100} for label, column in
                 (("position mix: ranking", "from_position_mix"), ("same position: presentation", "from_same_position_ctr"),
                  ("anonymised queries", "from_anonymised"))]
        panels.append("<section class='panel w6'><h2>Ranking or presentation<span class=badge>what moved CTR</span></h2>"
                      + diverging_table(parts, "part", "none", "none", "pts", "in pts of CTR", decimals=3) + "</section>")
    if movers:
        chosen = next(((m, r) for m, r in movers if "excluded days" in m.get("label", "")), movers[0])
        note = ", outlier days left out" if "excluded days" in chosen[0].get("label", "") else ""
        if "movers" not in runs:
            note += ", inside the segment that changed most"
        floor = max(1.0, (_headline(series, "now", "impressions") or 0) * 0.0005)
        for level, title in (("page", "Pages"), ("query", "Queries")):
            panels.append(f"<section class='panel w6'><h2>{title} that gained and lost most<span class=badge>clicks per day{esc(note)}</span></h2>"
                          f"{movers_table(chosen[1], level, floor)}<p class=sub>Only {'pages' if level == 'page' else 'queries'} with at least {floor:,.0f} impression{'' if round(floor) == 1 else 's'} a day in either period.</p></section>")
        panels.append(f"<section class='panel w6'><h2>Top pages<span class=badge>this period</span></h2>{top_table(movers_rows, 'page')}</section>")
    for report, column, title in (("countries", "country", "Countries"), ("devices", "device", "Devices"), ("query_classes", "query_class", "Brand and non-brand")):
        if report in runs and len(runs[report][0][1]) >= 2:
            panels.append(f"<section class='panel w3'><h2>{title}<span class=badge>clicks per day</span></h2>"
                          + diverging_table(runs[report][0][1], column, "clicks_per_day_prev", "clicks_per_day_now", "clicks_change_per_day",
                                            "", decimals=1, floor=max(0.5, clicks_now * 0.02), top=6) + "</section>")
    if findings:
        panels.append("<section class='panel w12'><h2>Findings</h2><ol class=findings>"
                      + "".join(f"<li>{esc(item['text'])}</li>" for item in findings.get("findings", [])) + "</ol><h2>Limits</h2><ul>"
                      + "".join(f"<li>{esc(limit)}</li>" for limit in findings.get("limits", [])) + "</ul></section>")

    site = (cfg or {}).get("site_url", "").replace("sc-domain:", "")
    title = site or "Search performance"
    current, comparison = window.get("current", ["", ""]), window.get("comparison", ["", ""])
    label_text = manifest.get("label", "")
    search_type = label_text.split("search type ", 1)[1].split(";", 1)[0] if "search type " in label_text else "WEB"
    toggles = ("<span class=toggles><label><input type=checkbox data-toggle=updates checked> Google updates</label>"
               "<label><input type=checkbox data-toggle=outliers checked> Outliers</label><button class=theme type=button>Light or dark</button></span>")
    page = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{esc(title)}: search performance</title><style>{CSS}</style><body><main>"
            f"<header><h1>{esc(title)}</h1><span class=chip>{esc(current[0])} to {esc(current[1])}</span>"
            f"<span class=chip>against {esc(comparison[0])} to {esc(comparison[1])}</span><span class=chip>{esc(search_type)}</span>{toggles}</header>"
            f"<div class=grid>{''.join(panels)}</div></main><div class=tip></div><script>{JS}</script></body></html>")
    out = os.path.join(folder, "dashboard.html")
    open(out, "w").write(page)
    return out


def serve(build, host="127.0.0.1", port=8765, max_age_minutes=60, min_refresh_minutes=0, ready=None):
    """Serve the dashboard on this machine only. GET / rebuilds the page from the data when the last build is older
    than max_age_minutes. The refresh button (a same-origin POST) rebuilds it now, at most once every
    min_refresh_minutes. On BigQuery every rebuild runs billed queries, so both limits stop an open tab, or another web
    page, from running up a bill. Only requests addressed to 127.0.0.1 or localhost are answered, so a page on another
    site cannot read the data through DNS rebinding. `build` returns the path of a new dashboard.html."""
    import http.server
    import threading
    import time
    import traceback
    state = {"page": None, "built": 0.0, "tried": None, "error": None}
    lock = threading.Lock()
    headers = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
               "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
               "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                          "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"}

    def rebuild():
        state["tried"] = time.time()
        try:
            path = build()
            state["page"], state["built"], state["error"] = open(path, encoding="utf-8").read(), time.time(), None
        except (Exception, SystemExit) as error:   # any failure is shown on the page, never a blank reply
            state["error"] = str(error) or type(error).__name__
            traceback.print_exc()

    def current(force=False):
        """The page text, the last error and the build time, read under the lock so no request sees a half-made build."""
        with lock:
            now = time.time()
            since = None if state["tried"] is None else now - state["tried"]
            if force:
                if since is None or since >= min_refresh_minutes * 60:
                    rebuild()
            elif since is None or since > max(max_age_minutes * 60, 30):   # at most every 30 seconds, whatever asks
                rebuild()
            return state["page"], state["error"], state["built"]

    class Handler(http.server.BaseHTTPRequestHandler):
        def _names(self):
            port_now = self.server.server_address[1]
            return (f"127.0.0.1:{port_now}", f"localhost:{port_now}")

        def _send(self, status, body, extra=None):
            self.send_response(status)
            for name, value in {**headers, **(extra or {})}.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host", "") not in self._names():
                return self._send(421, b"Open the dashboard at http://127.0.0.1:<port>/")
            if self.path.split("?")[0] not in ("/", "/index.html"):
                return self._send(404, b"Not found")
            page, error, built = current()
            button = (f"built {time.strftime('%H:%M', time.localtime(built))}, refresh" if page else "try again")
            refresh = ("<form method=post action='/refresh' style='position:fixed;right:14px;bottom:12px;margin:0'>"
                       f"<button class=theme type=submit>{button}</button></form>")
            notice = (f"<p class=chip style='margin:0 0 10px;color:var(--bad)'>The latest rebuild failed: {esc(error)}"
                      + (". This page is the last build that worked." if page else "") + "</p>") if error else ""
            if page is None:
                page = (f"<!doctype html><meta charset=utf-8><title>Dashboard</title><style>{CSS}</style><body><main>{notice}"
                        "<p>The dashboard has not been built.</p></main></body>")
            else:
                page = page.replace("<div class=grid>", notice + "<div class=grid>", 1)
            self._send(200, page.replace("</main>", refresh + "</main>", 1).encode())

        def do_POST(self):
            # A refresh comes only from this page: never from another site's page or through a rebinding name.
            origin = self.headers.get("Origin")
            same_origin = origin is None or origin in (f"http://{name}" for name in self._names())
            same_site = self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none")
            if self.headers.get("Host", "") not in self._names() or not (same_origin and same_site) or self.path != "/refresh":
                return self._send(403, b"Forbidden")
            current(force=True)
            self._send(303, b"", {"Location": "/"})

        def send_error(self, code, message=None, explain=None):
            # The standard library's error replies (400, 501 for HEAD, PUT, OPTIONS) get the same headers as every page.
            self.close_connection = True
            self._send(code, f"{code} {message or ''}".encode())

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer((host, port), Handler)
    if ready:
        ready(server)
    every = "every time the page is opened" if not max_age_minutes else f"when the last build is more than {max_age_minutes:g} minutes old"
    print(f"dashboard at http://{host}:{server.server_address[1]}/  (rebuilt {every}; Ctrl+C stops it, or end the process)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
