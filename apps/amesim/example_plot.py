"""Offline HTML report for the Amesim 2604 example models running on Apple silicon."""
import csv
import html
import json
import math
from pathlib import Path

from apps.amesim.examples import CASES, validate

TEMPS = (700, 750, 800)
STYLES = {700: ("#0072B2", "none"), 750: ("#C4470A", "11 6"), 800: ("#0B7A5A", "1 7")}
STOCKS = (("cylinder", "Cylinder", "temperature_C", "Temperature", "\u00b0C"),
          ("hydraulic", "Hydraulic", "pressure_bar", "Pressure", "bar"),
          ("exchanger", "Exchanger", "temperature_C", "Temperature", "\u00b0C"))
W, H, L, R, T, B = 760, 470, 66, 20, 14, 56


def _read(path, temperature=None):
    stem = "sofc" if temperature is not None else path.stem
    _, _, _, signals, count, stop = next(case for case in CASES if case[0] == stem)
    cols = ("time", *(field for field, _, _ in signals))
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        if next(reader, None) != list(cols):
            raise ValueError(f"Unexpected columns in {path.name}.")
        rows = [tuple(map(float, row)) for row in reader]
    if any(len(row) != len(cols) for row in rows):
        raise ValueError(f"Incomplete record in {path.name}.")
    validate(rows, count, stop, temperature)
    return {col: [row[i] for row in rows] for i, col in enumerate(cols)}


def _g(v):
    return format(float(v), ".5g")


def _ticks(lo, hi, step):
    if hi - lo > step * 30:
        raise ValueError("Unexpected plot range for this example.")
    return [i * step for i in range(math.ceil(lo / step - 1e-9), math.floor(hi / step + 1e-9) + 1)]


def _pen(t, width=2.6):
    colour, dash = STYLES[t]
    return (f'stroke="{colour}" stroke-width="{width}" stroke-dasharray="{dash}" '
            'stroke-linecap="round" stroke-linejoin="round" fill="none"')


def _plot(curves):
    xs = [v for c in curves for v in c["x"]]
    ys = [v for c in curves for v in c["y"]]
    x0, x1, y0, y1 = min(0.0, min(xs)), max(4300.0, max(xs)), min(0.0, min(ys)), max(1.02, max(ys))
    sx = lambda v: L + (v - x0) / (x1 - x0) * (W - L - R)
    sy = lambda v: H - B - (v - y0) / (y1 - y0) * (H - T - B)
    o = []
    for v in _ticks(x0, x1, 500):
        o.append(f'<line class="gr" x1="{sx(v):.1f}" y1="{T}" x2="{sx(v):.1f}" y2="{H - B}"/>'
                 f'<text x="{sx(v):.1f}" y="{H - B + 21}" text-anchor="middle">{_g(v)}</text>')
    for v in _ticks(y0, y1, 0.2):
        o.append(f'<line class="gr" x1="{L}" y1="{sy(v):.1f}" x2="{W - R}" y2="{sy(v):.1f}"/>'
                 f'<text x="{L - 8}" y="{sy(v) + 5:.1f}" text-anchor="end">{_g(v)}</text>')
    o.append(f'<rect class="fr" x="{L}" y="{T}" width="{W - L - R}" height="{H - T - B}"/>')
    o.append(f'<text class="ax" x="{(L + W - R) / 2}" y="{H - 10}" text-anchor="middle">Current density (mA/cm\u00b2)</text>')
    o.append(f'<text class="ax" transform="rotate(-90)" x="{-(T + H - B) / 2}" y="17" text-anchor="middle">Cell voltage (V)</text>')
    for c in curves:
        pts = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in zip(c["x"], c["y"]))
        o.append(f'<polyline points="{pts}" {_pen(c["t"])}/>')
    dots = "".join(f'<circle id="p{k}" r="5.5" fill="{STYLES[c["t"]][0]}" stroke="#fff" stroke-width="2"/>'
                   for k, c in enumerate(curves))
    o.append(f'<g id="cur" visibility="hidden"><line id="cl" class="cl" x1="0" x2="0" y1="{T}" y2="{H - B}"/>{dots}</g>')
    label = "Polarization curves of cell voltage against current density at 700, 750 and 800 degrees Celsius"
    svg = f'<svg id="plot" viewBox="0 0 {W} {H}" role="img" aria-label="{label}">{"".join(o)}</svg>'
    return svg, {"W": W, "H": H, "L": L, "R": R, "T": T, "B": B, "x0": x0, "x1": x1, "y0": y0, "y1": y1}


def render(folder):
    folder = Path(folder)
    curves = []
    for t in TEMPS:
        d = _read(folder / f"sofc_{t}.csv", t)
        curves.append({"t": t, "x": d["current_density_mA_cm2"], "y": d["cell_V"]})
    svg, geo = _plot(curves)
    rows = []
    for stem, name, col, qty, unit in STOCKS:
        d = _read(folder / f"{stem}.csv")
        cells = (qty, str(len(d[col])), _g(d[col][0]), _g(d[col][-1]), unit, _g(d["time"][-1]))
        rows.append(f'<tr><th scope="row">{html.escape(name)}</th>'
                    + "".join(f"<td>{html.escape(c)}</td>" for c in cells) + "</tr>")
    leg = "".join(f'<li><svg width="38" height="12" aria-hidden="true"><line x1="3" y1="6" x2="35" y2="6" '
                  f'{_pen(c["t"], 3)}/></svg>{c["t"]} \u00b0C</li>' for c in curves)
    names = [f"sofc_{t}.csv" for t in TEMPS] + [f"{s[0]}.csv" for s in STOCKS]
    links = "".join(f'<li><a href="{html.escape(n)}">{html.escape(n)}</a></li>' for n in names)
    blob = json.dumps({"g": geo, "c": curves}, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return (_PAGE.replace("__LEG__", leg).replace("__SVG__", svg).replace("__STK__", "".join(rows))
            .replace("__LINKS__", links).replace("__DATA__", blob))


_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Amesim 2604 example runs</title>
<style>
:root{--ink:#17202a;--mut:#5b6672;--line:#dde2e8;--acc:#0072B2}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;background:#eef1f5;color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:920px;margin:0 auto;padding:clamp(12px,4vw,40px) 14px}
.card{background:#fff;border-radius:14px;padding:clamp(16px,4vw,36px);box-shadow:0 1px 2px rgba(23,32,42,.06),0 12px 32px rgba(23,32,42,.08)}
h1{font-size:clamp(28px,6vw,44px);line-height:1.08;letter-spacing:-.02em;margin:0 0 8px}
h2{font-size:13px;letter-spacing:.12em;text-transform:uppercase;color:var(--mut);margin:34px 0 8px}
p{margin:0 0 10px;max-width:66ch}.lede{color:var(--mut);font-size:17px}
.warn{background:#fff6e5;border-left:4px solid #E69F00;padding:9px 14px;border-radius:0 8px 8px 0;font-size:14.5px}
ul{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:6px 20px}
.leg{margin:8px 0 4px;font-weight:600;font-size:14px}.leg svg{vertical-align:middle;margin-right:7px}
.scroll{overflow-x:auto}
#plot{display:block;width:100%;min-width:520px;height:auto;touch-action:pan-y;border-radius:8px}
#plot:focus-visible{outline:3px solid var(--acc);outline-offset:2px}
svg text{font:14px system-ui,sans-serif;fill:var(--mut)}svg .ax{fill:var(--ink);font-weight:600}
.gr{stroke:#e6eaef}.fr{fill:none;stroke:#8793a0}.cl{stroke:var(--ink);stroke-dasharray:3 3}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:7px 10px;border-bottom:1px solid var(--line);text-align:left;font-variant-numeric:tabular-nums;white-space:nowrap}
thead th{font-size:12px;color:var(--mut);text-transform:uppercase;letter-spacing:.06em}
caption{text-align:left;color:var(--mut);padding-bottom:6px;font-size:13.5px}
a{color:#00598a}.hint{font-size:13.5px;color:var(--mut)}#ro{max-width:520px;margin:10px 0}
@media print{body{background:#fff}.card{box-shadow:none;padding:0}#ro,.hint,#cur{display:none!important}.scroll{overflow:visible}#plot{min-width:0}}
</style></head><body><main><article class="card">
<h1>Amesim 2604 example runs</h1>
<p class="lede">Apple silicon · Wine · Six new result sets saved and reopened in Amesim</p>
<p class="warn">These Siemens examples confirm that the workflow runs. An independent Windows comparison is still pending.</p>
<h2>SOFC polarization</h2>
<p>Solid oxide fuel cell voltage against current density, with 1,001 samples per temperature.</p>
<ul class="leg" aria-label="Legend">__LEG__</ul>
<div class="scroll">__SVG__</div>
<p class="hint" id="hint" hidden>Hover, touch or focus the graph. Left and right arrows move the cursor, Shift takes larger steps, Home and End jump to the ends, and Escape clears it.</p>
<table id="ro" hidden aria-live="polite"><caption id="cap"></caption><thead><tr><th>Stack</th><th>Nearest mA/cm&sup2;</th><th>Cell V</th></tr></thead><tbody></tbody></table>
<h2>Other models</h2>
<div class="scroll"><table><caption>First and last readings of each run</caption>
<thead><tr><th>Model</th><th>Quantity</th><th>Count</th><th>Start</th><th>End</th><th>Unit</th><th>End time (s)</th></tr></thead>
<tbody>__STK__</tbody></table></div>
<h2>Source files</h2><ul>__LINKS__</ul>
</article></main>
<script type="application/json" id="d">__DATA__</script>
<script>
(function(){
const $=i=>document.getElementById(i),D=JSON.parse($('d').textContent),g=D.g,svg=$('plot'),cur=$('cur'),ro=$('ro'),
body=ro.tBodies[0],f=v=>String(+v.toPrecision(5)),
px=v=>g.L+(v-g.x0)/(g.x1-g.x0)*(g.W-g.L-g.R),py=v=>g.H-g.B-(v-g.y0)/(g.y1-g.y0)*(g.H-g.T-g.B);
D.c.forEach(c=>{c.lo=Math.min(...c.x);c.hi=Math.max(...c.x)});
let x=null;
function show(v){
 x=Math.max(g.x0,Math.min(g.x1,v));
 const l=$('cl');l.setAttribute('x1',px(x));l.setAttribute('x2',px(x));
 cur.setAttribute('visibility','visible');ro.hidden=false;body.textContent='';
 $('cap').textContent='Cursor at '+f(x)+' mA/cm\u00b2';
 D.c.forEach((c,k)=>{
  let j=0;
  for(let i=1;i<c.x.length;i++)if(Math.abs(c.x[i]-x)<Math.abs(c.x[j]-x))j=i;
  const ok=x>=c.lo&&x<=c.hi,p=$('p'+k),tr=body.insertRow();
  p.setAttribute('visibility',ok?'visible':'hidden');
  if(ok){p.setAttribute('cx',px(c.x[j]));p.setAttribute('cy',py(c.y[j]))}
  [c.t+' \u00b0C',ok?f(c.x[j]):'\u2013',ok?f(c.y[j]):'\u2013'].forEach((s,i)=>{
   const e=document.createElement(i?'td':'th');e.textContent=s;tr.append(e)});
 })}
const at=e=>{const r=svg.getBoundingClientRect();
 show(g.x0+((e.clientX-r.left)/r.width*g.W-g.L)/(g.W-g.L-g.R)*(g.x1-g.x0))};
svg.addEventListener('pointermove',at);svg.addEventListener('pointerdown',at);
svg.addEventListener('keydown',e=>{
 const s=(g.x1-g.x0)/200*(e.shiftKey?10:1);
 if(e.key==='Escape'){x=null;cur.setAttribute('visibility','hidden');cur.querySelectorAll('circle').forEach(p=>p.removeAttribute('visibility'));ro.hidden=true;return}
 const m={ArrowRight:()=>x===null?g.x0:x+s,ArrowLeft:()=>x===null?g.x1:x-s,Home:()=>g.x0,End:()=>g.x1}[e.key];
 if(m){e.preventDefault();show(m())}});
svg.setAttribute('tabindex','0');$('hint').hidden=false;
})();
</script></body></html>
"""
