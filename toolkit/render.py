"""One HTML page from a run folder (a single report, an `ask` playbook, or a `refresh`): findings and limits first,
then a waterfall for any `contribution` run, a weekly trend with Google update bands for any `weekly` run, and a table
for every result. Standard library only; the page has no external requests.
Colours: the search-charts skill's palette; diverging blue/red passed a colour-blindness and contrast validator in
light and dark mode when chosen (the validator is not part of this repository).
Every chart has a table view; colour is never the only signal (signed labels, legend, text)."""
import csv, html, json, os

CSS = """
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
    try: return float(x)
    except (TypeError, ValueError): return None


def table(rows, limit=200):
    if not rows: return "<p class=sub>No rows.</p>"
    cols = list(dict.fromkeys(k for r in rows for k in r))
    head = "".join(f"<th>{esc(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td class={'n' if num(r.get(c)) is not None else ''}>{esc(r.get(c))}</td>" for c in cols) + "</tr>"
                   for r in rows[:limit])
    more = f"<p class=src>{len(rows) - limit} more rows in result.csv</p>" if len(rows) > limit else ""
    return f"<div style='overflow-x:auto'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>{more}"


def waterfall(rows, key):
    """Clicks per day: previous -> each segment's change -> current. Signed labels; blue up, red down."""
    rows = [r for r in rows if num(r.get("clicks_change_per_day")) is not None]
    if not rows: return ""
    start = sum(num(r["clicks_per_day_prev"]) for r in rows); end = sum(num(r["clicks_per_day_now"]) for r in rows)
    steps = [("previous", 0, start, None)]; level = start
    for r in sorted(rows, key=lambda r: num(r["clicks_change_per_day"])):
        ch = num(r["clicks_change_per_day"]); steps.append((r[key], level, level + ch, ch)); level += ch
    steps.append(("current", 0, end, None))
    W, H, L, B, T = 900, 300, 56, 40, 16
    hi = max(max(a, b) for _n, a, b, _c in steps) or 1
    y = lambda v: T + (H - T - B) * (1 - v / hi)
    bw = min((W - L - 8) / len(steps), 120)   # a few wide categories should not become slabs
    out = [f"<svg viewBox='0 0 {W} {H}' width='100%' role='img' aria-label='Waterfall of clicks per day by {esc(key)}'>"]
    for g in range(5):
        v = hi * g / 4; out.append(f"<line x1={L} x2={W} y1={y(v):.1f} y2={y(v):.1f} stroke='var(--grid)' stroke-width=1 />"
                                   f"<text x={L - 6} y={y(v) + 4:.1f} text-anchor=end>{v:.0f}</text>")
    for i, (name, a, b, ch) in enumerate(steps):
        x = L + i * bw + 2; top, bot = y(max(a, b)), y(min(a, b)); h = max(bot - top, 1)
        col = "var(--neutral)" if ch is None else ("var(--up)" if ch >= 0 else "var(--down)")
        lab = f"{b:.1f}" if ch is None else f"{ch:+.1f}"
        tipt = f"{name}: {lab} clicks/day" + ("" if ch is None else f" (from {a:.1f} to {b:.1f})")
        out.append(f"<rect x={x:.1f} y={top:.1f} width={bw - 4:.1f} height={h:.1f} rx=3 fill='{col}' data-tip='{esc(tipt)}' />"
                   f"<text x={x + (bw - 4) / 2:.1f} y={top - 4:.1f} text-anchor=middle>{esc(lab)}</text>"
                   f"<text x={x + (bw - 4) / 2:.1f} y={H - B + 16} text-anchor=middle>{esc(str(name)[:14])}</text>")
    out.append(f"<line x1={L} x2={W} y1={y(0):.1f} y2={y(0):.1f} stroke='var(--axis)' stroke-width=1 /></svg>")
    legend = ("<div class=legend>clicks per day<span class=sw style='background:var(--neutral)'></span>period total"
              "<span class=sw style='background:var(--up)'></span>increase<span class=sw style='background:var(--down)'></span>decrease</div>")
    return legend + "".join(out)


def trend(rows, events_note=""):
    """Weekly clicks per day, one line, Google update / site event weeks shaded (labelled in the tooltip and table)."""
    pts = [(r["week_start"], num(r.get("clicks_per_day")), r.get("events", "")) for r in rows if num(r.get("clicks_per_day")) is not None]
    if len(pts) < 2: return ""
    W, H, L, B, T = 900, 260, 56, 36, 16
    hi = max(v for _w, v, _e in pts) * 1.1 or 1
    x = lambda i: L + (W - L - 12) * i / (len(pts) - 1); y = lambda v: T + (H - T - B) * (1 - v / hi)
    out = [f"<svg viewBox='0 0 {W} {H}' width='100%' role='img' aria-label='Weekly clicks per day'>"]
    step = (W - L - 12) / (len(pts) - 1)
    for i, (w, v, e) in enumerate(pts):
        if e: out.append(f"<rect x={x(i) - step / 2:.1f} y={T} width={step:.1f} height={H - T - B} fill='var(--band)' data-tip='{esc(w + ': ' + e)}' />")
    for g in range(5):
        v = hi * g / 4; out.append(f"<line x1={L} x2={W} y1={y(v):.1f} y2={y(v):.1f} stroke='var(--grid)' stroke-width=1 />"
                                   f"<text x={L - 6} y={y(v) + 4:.1f} text-anchor=end>{v:.0f}</text>")
    path = " ".join(f"{'M' if i == 0 else 'L'}{x(i):.1f},{y(v):.1f}" for i, (_w, v, _e) in enumerate(pts))
    out.append(f"<path d='{path}' fill=none stroke='var(--up)' stroke-width=2 />")
    for i, (w, v, e) in enumerate(pts):
        out.append(f"<circle cx={x(i):.1f} cy={y(v):.1f} r=4 fill='var(--up)' stroke='var(--surface)' stroke-width=2 "
                   f"data-tip='{esc(f'week of {w}: {v:g} clicks/day' + (f' ({e})' if e else ''))}' />")
        if i % max(1, len(pts) // 8) == 0:
            out.append(f"<text x={x(i):.1f} y={H - B + 16} text-anchor=middle>{esc(w[5:])}</text>")
    out.append("</svg><div class=legend><span class=sw style='background:var(--band)'></span>week with a Google update or site event "
               "(hover a band or point for the name)</div>")
    return "".join(out)


def _runs(folder):
    if os.path.exists(os.path.join(folder, "manifest.json")):
        return [folder]
    return [os.path.join(folder, d) for d in sorted(os.listdir(folder)) if os.path.exists(os.path.join(folder, d, "manifest.json"))]


def render(folder):
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder): raise SystemExit(f"no folder {folder}")
    parts, title, sub = [], os.path.basename(folder), ""
    fj = os.path.join(folder, "findings.json")
    if os.path.exists(fj):
        f = json.load(open(fj)); title = f["title"]
        parts.append("<div class=card><h2>Findings</h2><ol>" + "".join(
            f"<li>{esc(x['text'])} <span class=src>({esc(x['source'])})</span></li>" for x in f["findings"]) + "</ol>"
            "<h3>Limits</h3><ul class=limits>" + "".join(f"<li>{esc(x)}</li>" for x in f["limits"]) + "</ul></div>")
    sm = os.path.join(folder, "SUMMARY.md")
    if os.path.exists(sm):
        parts.append(f"<div class=card><h2>Refresh summary</h2><pre style='white-space:pre-wrap'>{esc(open(sm).read())}</pre></div>")
    for run in _runs(folder):
        man = json.load(open(os.path.join(run, "manifest.json")))
        rows = list(csv.DictReader(open(os.path.join(run, "result.csv")))) if os.path.getsize(os.path.join(run, "result.csv")) else []
        rep = man.get("report", "")
        chart = ""
        if rep == "contribution": chart = waterfall(rows, "segment")
        elif rep == "query_classes": chart = waterfall(rows, "query_class")
        elif rep == "weekly": chart = trend(rows)
        notes = "".join(f"<li>{esc(n)}</li>" for n in man.get("notes", []))
        parts.append(f"<div class=card><h2>{esc(rep)}</h2><p class=sub>{esc(man.get('label', ''))}</p>{chart}"
                     + (f"<ul class=limits>{notes}</ul>" if notes else "")
                     + f"<details{' open' if not chart else ''}><summary>Table</summary>{table(rows)}</details>"
                     f"<p class=src>{esc(os.path.basename(run))}</p></div>")
    if not parts: raise SystemExit(f"nothing to render in {folder}")
    page = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{esc(title)}</title><style>{CSS}</style><body><h1>{esc(title)}</h1><p class=sub>{esc(sub)}</p>"
            + "".join(parts) + f"<div class=tip></div><script>{JS}</script></body></html>")
    out = os.path.join(folder, "report.html")
    open(out, "w").write(page)
    return out
