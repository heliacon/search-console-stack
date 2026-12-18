"""One HTML page from a run folder. The folder holds a single report, an `ask` playbook or a `refresh`.

The page puts the findings and limits first. Then it draws a chart for each run that has one:
  - waterfall: contribution, query_classes
  - weekly trend with Google update bands: weekly
  - stat tiles: overview
  - diverging bars: devices, countries, appearance, query_groups, page_lifecycle, ctr_drivers
  - box per period: daily_both
  - scatter per update window: update_drivers
  - area small multiples: daily_segments
Every result also gets a table. The page uses the standard library only and makes no external requests.
The colours are the search-charts skill's palette. The diverging blue and red passed a colour blindness and contrast
validator in light and dark mode. That validator is not part of this repository.
Every chart has a table view. Colour is never the only signal: signed labels, the legend and text carry it too."""
import csv, html, json, os


def _read_json(path):
    with open(path) as json_file:
        return json.load(json_file)


def _read_csv(path):
    with open(path, newline='') as csv_file:
        return list(csv.DictReader(csv_file))

CSS = """
svg{max-width:100%;height:auto}figure{max-width:100%}li,p,.sub,figcaption{overflow-wrap:anywhere}
:focus-visible{outline:2px solid var(--up);outline-offset:2px}
:root{--surface:#fcfcfb;--page:#f9f9f7;--ink:#0b0b0b;--ink2:#52514e;--muted:#898781;--grid:#e1e0d9;--axis:#c3c2b7;
--up:#2a78d6;--down:#e34948;--neutral:#898781;--band:rgba(42,120,214,.10);--ring:rgba(11,11,11,.10)}
@media (prefers-color-scheme:dark){:root{--surface:#1a1a19;--page:#0d0d0d;--ink:#f0efec;--ink2:#c3c2b7;--muted:#898781;
--grid:#2c2c2a;--axis:#383835;--up:#3987e5;--down:#e66767;--neutral:#898781;--band:rgba(57,135,229,.16);--ring:rgba(255,255,255,.10)}}
body{background:var(--page);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;margin:0;padding:24px;max-width:1080px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px}h3{font-size:15px;margin:20px 0 6px}
.sub{color:var(--ink2);margin:0 0 16px}.card{background:var(--surface);border:1px solid var(--ring);border-radius:10px;padding:16px;margin:12px 0}
ol li{margin:0 0 8px}.src{color:var(--muted);font-size:13px}ul.limits li{color:var(--ink2)}
table{border-collapse:collapse;font-size:13px;width:100%}th,td{text-align:left;padding:4px 8px;border-bottom:1px solid var(--grid)}
th{color:var(--ink2);font-weight:600}td.n{text-align:right;font-variant-numeric:tabular-nums}
details summary{cursor:pointer;color:var(--ink2)}svg text{fill:var(--ink2);font-size:12px}
.tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--ring);border-radius:6px;
padding:6px 8px;font-size:12px;display:none;box-shadow:0 2px 8px rgba(0,0,0,.12)}.legend{font-size:13px;color:var(--ink2)}
.tiles{display:flex;flex-wrap:wrap;gap:12px}.tile{flex:1 1 180px;background:var(--page);border-radius:8px;padding:10px 12px}
.tl{color:var(--ink2);font-size:13px}.tv{font-size:24px;font-weight:600;font-variant-numeric:tabular-nums}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 4px 0 12px;vertical-align:middle}
"""
JS = """
const tip=document.querySelector('.tip');
document.querySelectorAll('[data-tip]').forEach(el=>{el.addEventListener('mousemove',e=>{tip.textContent=el.dataset.tip;
tip.style.display='block';tip.style.left=(e.clientX+12)+'px';tip.style.top=(e.clientY+12)+'px'});
el.addEventListener('mouseleave',()=>{tip.style.display='none'})});
"""


def esc(x):
    return html.escape("" if x is None else str(x))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def table(rows, limit=200, label="Table"):
    if not rows:
        return "<p class=sub>No rows.</p>"
    columns = list(dict.fromkeys(name for row in rows for name in row))
    head = "".join(f"<th>{esc(column)}</th>" for column in columns)
    body = "".join("<tr>" + "".join(f"<td class={'n' if num(row.get(column)) is not None else ''}>{esc(row.get(column))}</td>"
                                    for column in columns) + "</tr>"
                   for row in rows[:limit])
    more = f"<p class=src>{len(rows) - limit} more rows in result.csv</p>" if len(rows) > limit else ""
    return f"<div style='overflow-x:auto' tabindex=0 role=region aria-label='{esc(label)}'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>{more}"


def waterfall(rows, key):
    """Clicks per day: previous, then each segment's change, then current. Signed labels. Blue is up and red is down."""
    rows = [row for row in rows if num(row.get("clicks_change_per_day")) is not None]
    if not rows:
        return ""
    start = sum(num(row["clicks_per_day_prev"]) for row in rows)
    end = sum(num(row["clicks_per_day_now"]) for row in rows)
    steps = [("previous", 0, start, None)]
    level = start
    for row in sorted(rows, key=lambda row: num(row["clicks_change_per_day"])):
        change = num(row["clicks_change_per_day"])
        steps.append((row[key], level, level + change, change))
        level += change
    steps.append(("current", 0, end, None))
    width, height, left, bottom, top = 900, 300, 56, 40, 16
    highest = max(max(low, high) for _name, low, high, _change in steps) or 1
    y = lambda value: top + (height - top - bottom) * (1 - value / highest)
    # A cap on the bar width, so a few categories do not become wide slabs.
    bar_width = min((width - left - 8) / len(steps), 120)
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Waterfall of clicks per day by {esc(key)}'>"]
    for gridline in range(5):
        value = highest * gridline / 4
        out.append(f"<line x1={left} x2={width} y1={y(value):.1f} y2={y(value):.1f} stroke='var(--grid)' stroke-width=1 />"
                   f"<text x={left - 6} y={y(value) + 4:.1f} text-anchor=end>{value:.0f}</text>")
    for index, (name, start_level, end_level, change) in enumerate(steps):
        x = left + index * bar_width + 2
        bar_top, bar_bottom = y(max(start_level, end_level)), y(min(start_level, end_level))
        bar_height = max(bar_bottom - bar_top, 1)
        colour = "var(--neutral)" if change is None else ("var(--up)" if change >= 0 else "var(--down)")
        label = f"{end_level:.1f}" if change is None else f"{change:+.1f}"
        tip_text = f"{name}: {label} clicks/day" + ("" if change is None else f" (from {start_level:.1f} to {end_level:.1f})")
        out.append(f"<rect x={x:.1f} y={bar_top:.1f} width={bar_width - 4:.1f} height={bar_height:.1f} rx=3 fill='{colour}' data-tip='{esc(tip_text)}' />"
                   f"<text x={x + (bar_width - 4) / 2:.1f} y={bar_top - 4:.1f} text-anchor=middle>{esc(label)}</text>"
                   f"<text x={x + (bar_width - 4) / 2:.1f} y={height - bottom + 16} text-anchor=middle>{esc(str(name)[:14])}</text>")
    out.append(f"<line x1={left} x2={width} y1={y(0):.1f} y2={y(0):.1f} stroke='var(--axis)' stroke-width=1 /></svg>")
    legend = ("<div class=legend>clicks per day<span class=sw style='background:var(--neutral)'></span>period total"
              "<span class=sw style='background:var(--up)'></span>increase<span class=sw style='background:var(--down)'></span>decrease</div>")
    return legend + "".join(out)


def trend(rows, events_note=""):
    """Weekly clicks per day as one line. Weeks with a Google update or site event are shaded and named in the tooltip
    and the table."""
    points = [(row["week_start"], num(row.get("clicks_per_day")), row.get("events", "")) for row in rows
              if num(row.get("clicks_per_day")) is not None]
    if len(points) < 2:
        return ""
    width, height, left, bottom, top = 900, 260, 56, 36, 16
    highest = max(value for _week, value, _events in points) * 1.1 or 1
    x = lambda index: left + (width - left - 12) * index / (len(points) - 1)
    y = lambda value: top + (height - top - bottom) * (1 - value / highest)
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Weekly clicks per day'>"]
    step = (width - left - 12) / (len(points) - 1)
    for index, (week, value, events) in enumerate(points):
        if events:
            out.append(f"<rect x={x(index) - step / 2:.1f} y={top} width={step:.1f} height={height - top - bottom} fill='var(--band)' data-tip='{esc(week + ': ' + events)}' />")
    for gridline in range(5):
        value = highest * gridline / 4
        out.append(f"<line x1={left} x2={width} y1={y(value):.1f} y2={y(value):.1f} stroke='var(--grid)' stroke-width=1 />"
                   f"<text x={left - 6} y={y(value) + 4:.1f} text-anchor=end>{value:.0f}</text>")
    path = " ".join(f"{'M' if index == 0 else 'L'}{x(index):.1f},{y(value):.1f}" for index, (_week, value, _events) in enumerate(points))
    out.append(f"<path d='{path}' fill=none stroke='var(--up)' stroke-width=2 />")
    for index, (week, value, events) in enumerate(points):
        out.append(f"<circle cx={x(index):.1f} cy={y(value):.1f} r=4 fill='var(--up)' stroke='var(--surface)' stroke-width=2 "
                   f"data-tip='{esc(f'week of {week}: {value:g} clicks/day' + (f' ({events})' if events else ''))}' />")
        if index % max(1, len(points) // 8) == 0:
            out.append(f"<text x={x(index):.1f} y={height - bottom + 16} text-anchor=middle>{esc(week[5:])}</text>")
    out.append("</svg><div class=legend><span class=sw style='background:var(--band)'></span>week with a Google update or site event "
               "(hover a band or point for the name)</div>")
    return "".join(out)


def _signed(v, fmt="{:+.1f}"):
    return fmt.format(v).replace("-", "−")


def tiles(rows):
    """Headline per day from the site table: the value now, the comparison value and the signed change. The change has
    no colour: the sign and the arrow carry it. For position the tile says that lower is higher on the page."""
    row = next((candidate for candidate in rows if candidate.get("source_table") == "searchdata_site_impression"),
               rows[0] if rows else None)
    if not row:
        return ""
    out = []
    for label, metric, fmt in (("Clicks per day", "clicks_per_day", "{:,.1f}"), ("Impressions per day", "impressions_per_day", "{:,.0f}"),
                               ("CTR", "ctr", "{:.2%}"), ("Average position", "position", "{:.2f}")):
        now, prev = num(row.get(metric + "_now")), num(row.get(metric + "_prev"))
        if now is None:
            continue
        arrow = "▲" if prev and now > prev else "▼" if prev and now < prev else "="
        change = "" if not prev else f"{arrow} {_signed(100 * (now - prev) / prev)}%"
        note = " (lower is higher on the page)" if metric == "position" else ""
        out.append(f"<div class=tile><div class=tl>{label}</div><div class=tv>{fmt.format(now)}</div>"
                   f"<div class=src>{change} against {fmt.format(prev) if prev is not None else 'no data'}{note}</div></div>")
    return "<div class=tiles>" + "".join(out) + "</div>"


def diverging(rows, key, value="clicks_change_per_day", unit="clicks/day", top=15):
    """Horizontal bars from zero, largest change first. A rise is blue to the right, a fall is red to the left. Signed
    labels."""
    points = [(str(row[key]), num(row.get(value))) for row in rows if num(row.get(value)) is not None]
    points = sorted(points, key=lambda point: abs(point[1]), reverse=True)[:top]
    if not points:
        return ""
    width, left, label_room, row_height = 900, 220, 70, 26
    height = row_height * len(points) + 28
    largest = max(abs(change) for _name, change in points) or 1
    has_fall = any(change < 0 for _name, change in points)
    has_rise = any(change >= 0 for _name, change in points)
    # The value labels get label_room on each side of the bars, clear of the names.
    room = (width - left - 2 * label_room)
    zero_x = left + label_room + (room / 2 if has_fall and has_rise else room if has_fall else 0)
    scale = (room / 2 if has_fall and has_rise else room) / largest
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Change in {esc(unit)} by {esc(key)}, largest first'>",
           f"<line x1={zero_x:.1f} x2={zero_x:.1f} y1=4 y2={height - 20} stroke='var(--axis)' stroke-width=1 />"]
    for index, (name, change) in enumerate(points):
        row_top = 8 + index * row_height
        bar_width = max(abs(change) * scale, 1)
        x = zero_x if change >= 0 else zero_x - bar_width
        colour = "var(--up)" if change >= 0 else "var(--down)"
        label = _signed(change, "{:+g}")
        label_x = zero_x + bar_width + 6 if change >= 0 else zero_x - bar_width - 6
        out.append(f"<text x={left - 8} y={row_top + row_height / 2 + 2:.1f} text-anchor=end>{esc(name[-34:])}</text>"
                   f"<rect x={x:.1f} y={row_top + 2} width={bar_width:.1f} height={row_height - 6} rx=3 fill='{colour}' data-tip='{esc(f'{name}: {label} {unit}')}' />"
                   f"<text x={label_x:.1f} y={row_top + row_height / 2 + 2:.1f} text-anchor={'start' if change >= 0 else 'end'}>{esc(label)}</text>")
    out.append(f"<text x={zero_x:.1f} y={height - 4} text-anchor=middle>0</text></svg>")
    more = f" Top {top} of {len(rows)} by size; all in the table." if len(rows) > top else ""
    return (f"<div class=legend>change in {esc(unit)}<span class=sw style='background:var(--up)'></span>increase"
            f"<span class=sw style='background:var(--down)'></span>decrease{esc(more)}</div>" + "".join(out))


def boxes(rows):
    """Daily clicks in each period as a box with quartiles, a median line and whiskers. Every day is also a dot, so a
    few days or one outlier stay visible. It shows if the change is bigger than the day-to-day spread."""
    from .stats import box
    clicks_by_period = {period: [num(row["clicks"]) or 0 for row in rows if row.get("period") == period] for period in ("prev", "now")}
    if not clicks_by_period["prev"] or not clicks_by_period["now"]:
        return ""
    width, height, left, right = 900, 170, 110, 60
    summaries = {period: box(clicks) for period, clicks in clicks_by_period.items()}
    # Tukey whiskers: they reach the furthest day within 1.5 x IQR of the box.
    for summary in summaries.values():
        interquartile = summary["q3"] - summary["q1"]
        summary["lo"], summary["hi"] = summary["q1"] - 1.5 * interquartile, summary["q3"] + 1.5 * interquartile
    whiskers = {period: (min(day for day in clicks_by_period[period] if day >= summaries[period]["lo"]),
                         max(day for day in clicks_by_period[period] if day <= summaries[period]["hi"]))
                for period in clicks_by_period}
    highest = max(max(whisker[1] for whisker in whiskers.values()) * 1.15, 1)
    x = lambda value: left + (width - left - right) * min(value, highest) / highest
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Daily clicks, comparison period and current period'>"]
    for gridline in range(5):
        value = highest * gridline / 4
        out.append(f"<line x1={x(value):.1f} x2={x(value):.1f} y1=8 y2={height - 24} stroke='var(--grid)' stroke-width=1 />"
                   f"<text x={x(value):.1f} y={height - 8} text-anchor=middle>{value:.0f}</text>")
    for index, (period, label) in enumerate((("prev", "comparison"), ("now", "current"))):
        summary = summaries[period]
        centre_y = 40 + index * 64
        whisker_low, whisker_high = whiskers[period]
        tip_text = (f"{label}: median {summary['median']:g}, quartiles {summary['q1']:g} to {summary['q3']:g}, "
                    f"range {summary['min']:g} to {summary['max']:g} clicks/day, {len(clicks_by_period[period])} days")
        out.append(f"<text x={left - 10} y={centre_y + 4} text-anchor=end>{label}</text>"
                   f"<line x1={x(whisker_low):.1f} x2={x(whisker_high):.1f} y1={centre_y} y2={centre_y} stroke='var(--muted)' stroke-width=2 />"
                   f"<rect x={x(summary['q1']):.1f} y={centre_y - 14} width={max(x(summary['q3']) - x(summary['q1']), 2):.1f} height=28 rx=3 fill='var(--band)' "
                   f"stroke='var(--up)' stroke-width=2 data-tip='{esc(tip_text)}' />"
                   f"<line x1={x(summary['median']):.1f} x2={x(summary['median']):.1f} y1={centre_y - 14} y2={centre_y + 14} stroke='var(--ink)' stroke-width=2 />")
        off_scale = sorted(day for day in clicks_by_period[period] if day > highest)
        if off_scale:
            out.append(f"<text x={width - right + 6} y={centre_y + 4} data-tip='{esc(label + ' days off the scale: ' + ', '.join(f'{day:g}' for day in off_scale))}'>"
                       f"▸ {esc(', '.join(f'{day:g}' for day in off_scale[-2:]))}</text>")
        for day_index, day in enumerate(sorted(clicks_by_period[period])):
            out.append(f"<circle cx={x(day):.1f} cy={centre_y + 22 + (day_index % 3) * 4} r=3 fill='var(--muted)' data-tip='{esc(f'{label}: {day:g} clicks')}' />")
    out.append("</svg><div class=legend>clicks per day; box = middle half of the days, dark line = median, "
               "whiskers = furthest day within 1.5 box lengths, dots = each day; ▸ = days beyond the scale, with their values</div>")
    return "".join(out)


def scatter(rows):
    """update_drivers per update window: each page's change before the window on x, the control, against its change
    inside the window on y. A point on the vertical line moved only inside the window. Update timing needs that
    evidence."""
    windows = {}
    for row in rows:
        if row.get("level") != "page" or " | " not in row.get("window", ""):
            continue
        window, side = row["window"].rsplit(" | ", 1)
        change = num(row.get("clicks_change_per_day"))
        if change is not None:
            windows.setdefault(window, {}).setdefault(row["key"], {})[side] = change
    out = []
    for window, pages in list(windows.items())[:4]:
        points = [(page, sides["control"], sides["inside"]) for page, sides in pages.items() if "control" in sides and "inside" in sides]
        if not points:
            continue
        size, padding = 300, 40
        largest = max(max(abs(before), abs(inside)) for _page, before, inside in points) or 1
        coordinate = lambda value: padding + (size - 2 * padding) * (value + largest) / (2 * largest)
        y = lambda value: size - coordinate(value)
        figure = [f"<svg viewBox='0 0 {size} {size}' width='{size}' role='img' aria-label='{esc(window)}: change before against change inside'>",
                  f"<line x1={coordinate(0):.1f} x2={coordinate(0):.1f} y1={padding} y2={size - padding} stroke='var(--axis)' /><line x1={padding} x2={size - padding} y1={y(0):.1f} y2={y(0):.1f} stroke='var(--axis)' />",
                  f"<text x={size - padding} y={y(0) - 6:.1f} text-anchor=end>before ±{largest:g}</text>",
                  f"<text x={coordinate(0) + 6:.1f} y={padding - 6} text-anchor=start>inside ±{largest:g}</text>"]
        for page, before, inside in points:
            figure.append(f"<circle cx={coordinate(before):.1f} cy={y(inside):.1f} r=5 fill='var(--up)' stroke='var(--surface)' stroke-width=2 "
                          f"data-tip='{esc(f'{page}: inside {inside:+g}, before {before:+g} clicks/day')}' />")
        out.append(f"<figure style='display:inline-block;margin:0 16px 12px 0'>{''.join(figure)}</svg>"
                   f"<figcaption class=src>{esc(window)}; {len(points)} pages</figcaption></figure>")
    if not out:
        return ""
    return ("<div class=legend>clicks per day change: x = in the control period before the window, y = inside the window. "
            "A page on the vertical line moved only inside the window.</div>" + "".join(out))


def areas(rows, top=6):
    """daily_segments as small multiples, largest segments first. Each segment gets one area on its own scale, with its
    peak labelled. The shape shows when each segment changed."""
    days_by_segment = {}
    for row in rows:
        days_by_segment.setdefault(row["segment"], []).append((str(row["day"])[:10], num(row["clicks"]) or 0))
    if not days_by_segment:
        return ""
    order = sorted(days_by_segment, key=lambda segment: -sum(clicks for _day, clicks in days_by_segment[segment]))[:top]
    out = []
    for segment in order:
        points = sorted(days_by_segment[segment])
        width, height, padding = 420, 110, 6
        if len(points) < 2:
            continue
        highest = max(clicks for _day, clicks in points) or 1
        x = lambda index: padding + (width - 2 * padding) * index / (len(points) - 1)
        y = lambda clicks: height - 18 - (height - 40) * clicks / highest
        line = " ".join(f"{'M' if index == 0 else 'L'}{x(index):.1f},{y(clicks):.1f}" for index, (_day, clicks) in enumerate(points))
        out.append(f"<figure style='display:inline-block;margin:0 12px 12px 0'><svg viewBox='0 0 {width} {height}' width='{width}' role='img' "
                   f"aria-label='Daily clicks, {esc(segment)}'><path d='{line} L{x(len(points) - 1):.1f},{height - 18} L{x(0):.1f},{height - 18} Z' fill='var(--band)' />"
                   f"<path d='{line}' fill=none stroke='var(--up)' stroke-width=2 />"
                   f"<line x1={padding} x2={width - padding} y1={height - 18} y2={height - 18} stroke='var(--axis)' />"
                   f"<text x={padding} y={height - 4}>{esc(points[0][0])}</text><text x={width - padding} y={height - 4} text-anchor=end>{esc(points[-1][0])}</text>"
                   f"<text x={width - padding} y=12 text-anchor=end>peak {highest:g}</text>"
                   + "".join(f"<rect x={x(index) - 3:.1f} y=0 width=6 height={height - 18} fill=transparent data-tip='{esc(f'{segment} {day}: {clicks:g} clicks')}' />"
                             for index, (day, clicks) in enumerate(points))
                   + f"</svg><figcaption class=src>{esc(segment)}: clicks per day (own scale)</figcaption></figure>")
    more = f" Largest {top} of {len(days_by_segment)} segments; all in the table." if len(days_by_segment) > top else ""
    return f"<div class=legend>one panel per segment, each on its own scale: compare shapes, not heights.{esc(more)}</div>" + "".join(out)


def _runs(folder):
    if os.path.exists(os.path.join(folder, "manifest.json")):
        return [folder]
    return [os.path.join(folder, name) for name in sorted(os.listdir(folder))
            if os.path.exists(os.path.join(folder, name, "manifest.json"))]


def render(folder):
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder):
        raise SystemExit(f"no folder {folder}")
    parts, title, subtitle = [], os.path.basename(folder), ""
    findings_path = os.path.join(folder, "findings.json")
    if os.path.exists(findings_path):
        findings = _read_json(findings_path)
        title = findings["title"]
        parts.append("<div class=card><h2>Findings</h2><ol>" + "".join(
            f"<li>{esc(finding['text'])} <span class=src>({esc(finding['source'])})</span></li>" for finding in findings["findings"]) + "</ol>"
            "<h3>Limits</h3><ul class=limits>" + "".join(f"<li>{esc(limit)}</li>" for limit in findings["limits"]) + "</ul></div>")
    summary_path = os.path.join(folder, "SUMMARY.md")
    if os.path.exists(summary_path):
        parts.append(f"<div class=card><h2>Refresh summary</h2><pre style='white-space:pre-wrap'>{esc(open(summary_path).read())}</pre></div>")
    for run in _runs(folder):
        manifest = _read_json(os.path.join(run, "manifest.json"))
        result_path = os.path.join(run, "result.csv")
        rows = list(_read_csv(result_path)) if os.path.exists(result_path) and os.path.getsize(result_path) else []
        report = manifest.get("report", "")
        chart = ""
        if report == "contribution":
            chart = waterfall(rows, "segment")
        elif report == "query_classes":
            chart = waterfall(rows, "query_class")
        elif report == "weekly":
            chart = trend(rows)
        elif report == "overview":
            chart = tiles(rows)
        elif report in ("devices", "countries", "query_groups"):
            chart = diverging(rows, {"devices": "device", "countries": "country"}.get(report, "query_group"))
        elif report == "appearance":
            chart = diverging([row for row in rows if row.get("appearance") != "(all)"], "appearance")
        elif report == "page_lifecycle":
            chart = diverging([dict(row, key=f"{row['segment']} / {row['state']}") for row in rows], "key")
        elif report == "daily_both":
            chart = boxes(rows)
        elif report == "ctr_drivers":
            components = [{"part": label, "v": round(sum(num(row.get(column)) or 0 for row in rows), 5)} for label, column in
                          (("position mix (ranking)", "from_position_mix"), ("same position (presentation)", "from_same_position_ctr"),
                           ("anonymised", "from_anonymised"))]
            chart = diverging(components, "part", "v", "CTR")
        elif report == "update_drivers":
            chart = scatter(rows)
        elif report == "daily_segments":
            chart = areas(rows)
        notes = "".join(f"<li>{esc(note)}</li>" for note in manifest.get("notes", []))
        parts.append(f"<div class=card><h2>{esc(report)}</h2><p class=sub>{esc(manifest.get('label', ''))}</p>{chart}"
                     + (f"<ul class=limits>{notes}</ul>" if notes else "")
                     + f"<details{' open' if not chart else ''}><summary>Table</summary>{table(rows, label=f'Table: {report}, {os.path.basename(run)}')}</details>"
                     f"<p class=src>{esc(os.path.basename(run))}</p></div>")
    if not parts:
        raise SystemExit(f"nothing to render in {folder}")
    page = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{esc(title)}</title><style>{CSS}</style><body><main><h1>{esc(title)}</h1><p class=sub>{esc(subtitle)}</p>"
            + "".join(parts) + f"</main><div class=tip></div><script>{JS}</script></body></html>")
    out = os.path.join(folder, "report.html")
    open(out, "w").write(page)
    return out
