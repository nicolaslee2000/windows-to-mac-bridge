"""Offline single-file HTML report for the Amesim on Apple silicon demo."""
import html
import json

_ORDER = ("base", "lighter", "default")


def _g(v, n=4):
    return format(float(v), f".{n}g")


def _label(c):
    kind = "defaults" if c["case"] == "default" else "precise"
    return f"{int(c['mass_kg'])} kg \u00b7 {kind}"


def render(series):
    if not isinstance(series, (list, tuple)) or len(series) != 3:
        raise ValueError("series must hold exactly three dicts")
    by = {s.get("case"): s for s in series}
    if len(by) != 3 or set(by) != set(_ORDER):
        raise ValueError("cases must be default, base and lighter")
    data, trs = [], []
    for i, k in enumerate(_ORDER):
        c = by[k]
        rows = []
        for r in c["rows"]:
            if len(r) != 3:
                raise ValueError("each row needs three values")
            rows.append([float(r[0]), float(r[1]), float(r[2])])
        if len(rows) < 2:
            raise ValueError("each case needs at least two rows")
        lab = _label(c)
        data.append({"k": k, "l": lab, "r": rows, "e": float(c["max_abs_m"]),
                     "t": float(c["tolerance"]), "s": int(c["samples"]),
                     "o": bool(c["reopened"])})
        cells = [_g(c["tolerance"], 6), _g(c["interval_s"], 6), str(int(c["samples"])),
                 _g(float(c["max_abs_m"]) * 1e9, 3), _g(c["compile_s"], 4),
                 _g(c["solve_s"], 4), "Yes" if c["reopened"] else "No"]
        trs.append(f'<tr data-i="{i}"><th scope="row">{html.escape(lab)}</th>'
                   + "".join(f"<td>{html.escape(x)}</td>" for x in cells) + "</tr>")
    blob = json.dumps(data, separators=(",", ":"), allow_nan=False)
    blob = blob.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return _PAGE.replace("__DATA__", blob).replace("__ROWS__", "".join(trs))


_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Amesim on Apple silicon</title>
<style>
:root{--p:#f3eee4;--s:#fbf8f2;--k:#211d18;--m:#6b6256;--l:#d8cfbf;--o:#c24e14;--b:#2c5266;--mo:ui-monospace,Menlo,Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--p);color:var(--k);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:980px;margin:0 auto;padding:26px 16px 40px}
.sheet{background:var(--s);border:1px solid var(--k);border-top:6px solid var(--k);padding:22px clamp(14px,4vw,34px) 26px}
.eye{font:600 11px/1.3 var(--mo);letter-spacing:.14em;text-transform:uppercase;color:var(--o);margin:0 0 10px}
h1{font:700 clamp(28px,6vw,48px)/1.05 Georgia,"Times New Roman",serif;letter-spacing:-.01em;margin:0 0 14px}
.cap{max-width:64ch;margin:0 0 10px}
.note{max-width:64ch;margin:0;padding:7px 12px;border-left:3px solid var(--o);background:#f5ecde;color:#4a4238;font-size:13.5px}
.seg{display:flex;flex-wrap:wrap;width:fit-content;max-width:100%;border:1px solid var(--k);margin:22px 0 14px}
.seg button{font:600 13px var(--mo);padding:9px 14px;background:none;color:var(--k);border:0;border-right:1px solid var(--k);cursor:pointer}
.seg button:last-child{border-right:0}
.seg button[aria-pressed=true]{background:var(--k);color:var(--s)}
button:focus-visible,svg:focus-visible{outline:2px solid var(--o);outline-offset:2px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:4px 16px;margin:0 0 14px;padding:10px 0;border-top:1px solid var(--k);border-bottom:1px solid var(--l)}
dt{font:600 10.5px var(--mo);letter-spacing:.1em;text-transform:uppercase;color:var(--m)}
dd{margin:2px 0 0;font:600 22px Georgia,serif}
.leg{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:13px;color:var(--m);margin-bottom:6px}
.leg i{display:inline-block;width:18px;height:3px;margin-right:6px;vertical-align:middle}
.w{position:relative}
svg{display:block;width:100%;height:auto;touch-action:pan-y;cursor:crosshair}
#tip{position:absolute;display:none;pointer-events:none;z-index:2;background:var(--k);color:var(--s);font:12px/1.5 var(--mo);padding:7px 9px;white-space:nowrap}
.hint{font-size:12.5px;color:var(--m);margin:6px 0 22px}
.gl{stroke:#e6dece}.zl{stroke:#8a7f70}.fr{fill:none;stroke:var(--k)}
.tx{font:11px var(--mo);fill:var(--m)}.tt{font-weight:700;fill:var(--k)}
.ex{fill:none;stroke:var(--b);stroke-width:3.5;opacity:.5}
.me{fill:none;stroke:var(--o);stroke-width:1.5}.dt{fill:var(--o)}
.tw{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13px}
caption{text-align:left;font:600 11px var(--mo);letter-spacing:.1em;text-transform:uppercase;color:var(--m);padding-bottom:6px}
th,td{padding:6px 8px;border-bottom:1px solid var(--l);text-align:right;white-space:nowrap}
thead th{border-bottom:1px solid var(--k);font-size:12px}
th:first-child{text-align:left}
tr.on{background:#f5ecde}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
@media print{body{background:#fff}.seg,#tip,.hint{display:none}.sheet{border-color:#000}}
</style></head><body><main><article class="sheet">
<p class="eye">Windows to Mac Bridge / Simcenter Amesim 2604</p>
<h1>Amesim on Apple silicon</h1>
<p class="cap">A 1 Hz sine wave applies a peak force of 1 N to a mass on a 100 kN/m spring. The mass starts at rest with zero displacement. Compare Amesim with the analytical solution over ten seconds.</p>
<p class="note">The two high-accuracy runs use a 10 nm maximum error limit. The factory settings provide a baseline. Each run uses the same tutorial model. A native Windows comparison is still pending.</p>
<div class="seg" id="seg" role="group" aria-label="Choose a case"></div>
<dl class="stats">
<div><dt>Max absolute error</dt><dd id="s-e"></dd></div>
<div><dt>Tolerance</dt><dd id="s-t"></dd></div>
<div><dt>Samples</dt><dd id="s-n"></dd></div>
<div><dt>Readback after save</dt><dd id="s-r"></dd></div>
</dl>
<div class="leg"><span><i style="background:var(--o)"></i>Amesim position</span><span><i style="background:var(--b);opacity:.5;height:5px"></i>Exact solution</span><span><i style="background:var(--o)"></i>Error, Amesim minus exact</span></div>
<div class="w" id="w"><svg id="c" tabindex="0" role="group" aria-label="Position and error chart. Use the left and right arrow keys to inspect samples."></svg><div id="tip"></div></div>
<p class="hint">Hover, touch or focus the chart. Arrow keys step through samples, Shift jumps ten, Home and End go to the ends, and Escape clears.</p>
<noscript><p class="note">The interactive chart needs JavaScript. The table below holds the same summary.</p></noscript>
<p class="sr" id="live" aria-live="polite"></p>
<div class="tw"><table><caption>All three cases</caption>
<thead><tr><th>Case</th><th>Tolerance</th><th>Interval s</th><th>Samples</th><th>Max abs error nm</th><th>Compile s</th><th>Solve s</th><th>Read back after save</th></tr></thead>
<tbody>__ROWS__</tbody></table></div>
</article></main>
<script type="application/json" id="d">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('d').textContent),q=i=>document.getElementById(i),
svg=q('c'),wrap=q('w'),tip=q('tip'),seg=q('seg'),live=q('live');
let cur=Math.max(0,D.findIndex(c=>c.k==='base')),idx=null,T,XS,AS,E,n,S={};
const fmt=v=>String(+v.toPrecision(4)),f5=v=>String(+v.toPrecision(5));
function tk(a,b,m){const s=(b-a)/m,p=10**Math.floor(Math.log10(s)),r=s/p,st=(r<1.5?1:r<3?2:r<7?5:10)*p,o=[];
for(let v=Math.ceil(a/st-1e-9)*st;v<=b+1e-9;v+=st)o.push(+v.toPrecision(12));return o}
const ln=(a,b,c,d,k)=>`<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" class="${k}"/>`,
tx=(x,y,a,t,k)=>`<text x="${x}" y="${y}" text-anchor="${a}" class="tx ${k||''}">${t}</text>`;
function load(){const r=D[cur].r;T=r.map(a=>a[0]);XS=r.map(a=>a[1]*1e6);AS=r.map(a=>a[2]*1e6);E=r.map(a=>(a[1]-a[2])*1e9);n=T.length}
function draw(){
const w=Math.max(300,Math.round(wrap.clientWidth)),nr=w<560,L=nr?46:60,R=12,P=26,h1=nr?190:250,g=50,h2=nr?120:150,B=34,
H=P+h1+g+h2+B,y2=P+h1+g,pw=w-L-R,t0=T[0],t1=T[n-1];
const X=t=>L+(t-t0)/((t1-t0)||1)*pw;
let lo=1/0,hi=-1/0,em=0;
for(let i=0;i<n;i++){lo=Math.min(lo,XS[i],AS[i]);hi=Math.max(hi,XS[i],AS[i]);em=Math.max(em,Math.abs(E[i]))}
const pd=(hi-lo)*.08||1;lo-=pd;hi+=pd;em=Math.max(1e-5,em*1.15||1);
const Y1=v=>P+h1-(v-lo)/(hi-lo)*h1,Y2=v=>y2+h2/2-v/em*h2/2;
S={X,Y1,Y2,w,L,R,P,H,B,h1,y2};
let s=tx(L,P-10,'start','Position, \u00b5m','tt')+tx(L,y2-10,'start',nr?'Error, nm':'Error, nm, zoomed','tt');
tk(t0,t1,nr?4:8).forEach(t=>{const x=X(t).toFixed(1);s+=ln(x,P,x,P+h1,'gl')+ln(x,y2,x,y2+h2,'gl')+tx(x,y2+h2+16,'middle',fmt(t))});
tk(lo,hi,nr?3:5).forEach(v=>{const y=Y1(v);s+=ln(L,y,w-R,y,'gl')+tx(L-6,y+4,'end',fmt(v))});
tk(-em,em,nr?2:4).forEach(v=>{const y=Y2(v);s+=ln(L,y,w-R,y,v===0?'zl':'gl')+tx(L-6,y+4,'end',fmt(v))});
s+=`<rect x="${L}" y="${P}" width="${pw}" height="${h1}" class="fr"/><rect x="${L}" y="${y2}" width="${pw}" height="${h2}" class="fr"/>`+tx(w-R,H-4,'end','Time, s');
const pl=(Y,A,k)=>`<polyline class="${k}" points="${T.map((t,i)=>X(t).toFixed(1)+','+Y(A[i]).toFixed(1)).join(' ')}"/>`,
dots=(Y,A)=>n>150?'':T.map((t,i)=>`<circle cx="${X(t).toFixed(1)}" cy="${Y(A[i]).toFixed(1)}" r="2" class="dt"/>`).join('');
s+=pl(Y1,AS,'ex')+pl(Y1,XS,'me')+dots(Y1,XS)+pl(Y2,E,'me')+dots(Y2,E);
s+=`<g id="cx" visibility="hidden">${ln(0,P,0,H-B,'zl').replace('<line','<line id="cl"')}<circle id="c1" r="4.5" fill="#c24e14" stroke="#fff"/><circle id="c2" r="4.5" fill="#2c5266" stroke="#fff"/><circle id="c3" r="4.5" fill="#c24e14" stroke="#fff"/></g>`;
svg.setAttribute('viewBox',`0 0 ${w} ${H}`);svg.innerHTML=s;
if(idx!=null)show(idx)}
function show(i,kb){
idx=i=Math.max(0,Math.min(n-1,i));const x=S.X(T[i]),set=(id,o)=>{const e=q(id);for(const k in o)e.setAttribute(k,o[k])};
q('cx').setAttribute('visibility','visible');
set('cl',{x1:x,x2:x});set('c1',{cx:x,cy:S.Y1(XS[i])});set('c2',{cx:x,cy:S.Y1(AS[i])});set('c3',{cx:x,cy:S.Y2(E[i])});
tip.innerHTML=`t = ${f5(T[i])} s<br>Amesim ${f5(XS[i])} \u00b5m<br>exact ${f5(AS[i])} \u00b5m<br>error ${f5(E[i])} nm`;
tip.style.display='block';const tw=tip.offsetWidth;
tip.style.left=Math.max(0,Math.min(S.w-tw,x>S.w/2?x-tw-12:x+12))+'px';tip.style.top=(S.P+6)+'px';
if(kb)live.textContent=`Sample ${i+1} of ${n}, time ${f5(T[i])} seconds, error ${f5(E[i])} nanometres`}
function hide(){idx=null;const c=q('cx');if(c)c.setAttribute('visibility','hidden');tip.style.display='none'}
function near(t){let a=0,b=n-1;while(b-a>1){const m=a+b>>1;T[m]<t?a=m:b=m}return t-T[a]<T[b]-t?a:b}
const mv=e=>{const r=svg.getBoundingClientRect(),x=(e.clientX-r.left)*(S.w/r.width),
f=Math.max(0,Math.min(1,(x-S.L)/(S.w-S.L-S.R)));show(near(T[0]+f*(T[n-1]-T[0])))};
svg.addEventListener('pointermove',mv);svg.addEventListener('pointerdown',mv);
svg.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse')hide()});
svg.addEventListener('keydown',e=>{const k=e.key,st=e.shiftKey?10:1;let i=idx;
if(k==='ArrowRight'||k==='ArrowUp')i=i==null?0:i+st;
else if(k==='ArrowLeft'||k==='ArrowDown')i=i==null?n-1:i-st;
else if(k==='Home')i=0;else if(k==='End')i=n-1;
else if(k==='Escape'){hide();return}else return;
e.preventDefault();show(i,1)});
function pick(i){cur=i;idx=null;load();const c=D[i];
q('s-e').textContent=(c.e>1e-6 ? fmt(c.e*1e6)+' µm':fmt(c.e*1e9)+' nm');q('s-t').textContent=String(c.t);
q('s-n').textContent=c.s;q('s-r').textContent=c.o?'Yes, reopened':'No';
[...seg.children].forEach((b,j)=>b.setAttribute('aria-pressed',j===i));
document.querySelectorAll('tbody tr').forEach(r=>r.classList.toggle('on',+r.dataset.i===i));
hide();draw()}
D.forEach((c,i)=>{const b=document.createElement('button');b.type='button';b.textContent=c.l;b.onclick=()=>pick(i);seg.append(b)});
pick(cur);new ResizeObserver(draw).observe(wrap);
</script></body></html>
"""
