"""A dependency-free operator dashboard for reviewers and demo users."""

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["Dashboard"])


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard() -> str:
    """Serve a small live dashboard powered by the public API endpoints."""
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>n8n Pulse | Workflow Intelligence</title>
<style>
:root{--ink:#0f172a;--muted:#64748b;--line:#e2e8f0;--brand:#6d28d9;--good:#047857;--paper:#f8fafc}
*{box-sizing:border-box}body{margin:0;background:var(--paper);font:15px/1.5 Inter,ui-sans-serif,system-ui,sans-serif;color:var(--ink)}
main{max-width:1120px;margin:auto;padding:48px 24px}header{display:flex;justify-content:space-between;gap:24px;align-items:start;margin-bottom:34px}.eyebrow{color:var(--brand);font-weight:750;letter-spacing:.08em;text-transform:uppercase;font-size:.75rem}h1{font-size:clamp(2rem,5vw,3.7rem);line-height:1;margin:.35rem 0 .75rem;letter-spacing:-.05em}p{color:var(--muted);max-width:680px}.live{white-space:nowrap;color:var(--good);font-weight:700;background:#ecfdf5;border:1px solid #a7f3d0;border-radius:999px;padding:.45rem .8rem}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:28px 0}.card,.panel{background:#fff;border:1px solid var(--line);border-radius:14px;padding:20px;box-shadow:0 1px 2px #0f172a0a}.card span{display:block;color:var(--muted);font-size:.8rem;font-weight:650;text-transform:uppercase;letter-spacing:.05em}.card strong{font-size:2rem;letter-spacing:-.04em}.panel{margin-top:16px}h2{font-size:1rem;margin:0 0 14px}.split{display:grid;grid-template-columns:1.2fr .8fr;gap:16px}.bar{height:10px;border-radius:99px;background:#ede9fe;overflow:hidden;margin:7px 0 13px}.bar i{display:block;height:100%;background:linear-gradient(90deg,#7c3aed,#2563eb);border-radius:inherit}table{border-collapse:collapse;width:100%}th{text-align:left;color:var(--muted);font-size:.75rem;text-transform:uppercase;letter-spacing:.05em}td,th{padding:10px 5px;border-bottom:1px solid var(--line)}td:last-child,th:last-child{text-align:right}.score{font-variant-numeric:tabular-nums;font-weight:750}a{color:var(--brand);text-decoration:none;font-weight:650}@media(max-width:720px){header{display:block}.live{display:inline-block}.cards,.split{grid-template-columns:1fr 1fr}.split{display:block}.split .panel{margin-top:16px}}@media(max-width:420px){.cards{grid-template-columns:1fr}}
</style></head><body><main>
<header><div><div class="eyebrow">n8n Pulse / workflow intelligence</div><h1>Popularity evidence,<br>not just rankings.</h1><p>Country-aware signals across n8n's ecosystem, with transparent scoring and source-level provenance.</p></div><div id="live" class="live">Loading live status</div></header>
<section class="cards"><div class="card"><span>Records</span><strong id="records">—</strong></div><div class="card"><span>Platforms</span><strong id="platforms">—</strong></div><div class="card"><span>Countries</span><strong id="countries">—</strong></div><div class="card"><span>Quality checks</span><strong id="quality">—</strong></div></section>
<section class="split"><div class="panel"><h2>Leading workflow signals</h2><table><thead><tr><th>Workflow</th><th>Platform</th><th>Score</th></tr></thead><tbody id="top"></tbody></table><p><a href="/docs">Explore the API documentation →</a></p></div><div class="panel"><h2>Coverage by platform</h2><div id="coverage"></div><p id="freshness">Loading data provenance…</p></div></section>
</main><script>
const format=n=>new Intl.NumberFormat().format(n||0); const el=id=>document.getElementById(id);
const escapeHtml=value=>String(value??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
const safeUrl=value=>/^https?:\\/\\//i.test(String(value))?String(value):'#';
Promise.all([fetch('/insights/overview'),fetch('/insights/quality'),fetch('/workflows/top?limit=6')]).then(async r=>Promise.all(r.map(x=>x.json()))).then(([overview,quality,top])=>{
 const platforms=overview.platforms||{}; const counts=Object.values(platforms); const max=Math.max(...counts,1); const issues=Object.values(quality.checks||{}).reduce((a,b)=>a+b,0);
 el('records').textContent=format(overview.total_records);el('platforms').textContent=Object.keys(platforms).length;el('countries').textContent=Object.keys(overview.countries||{}).filter(x=>x!=='unavailable').length;el('quality').textContent=issues?'Review':'Clear';
 el('live').textContent=overview.data_source==='LIVE'?'● Live database':'● Verified fallback dataset';
 el('coverage').innerHTML=Object.entries(platforms).map(([name,count])=>`<div><b>${escapeHtml(name.replace('_',' '))}</b> <span style="float:right;color:#64748b">${format(count)}</span><div class="bar"><i style="width:${count/max*100}%"></i></div></div>`).join('');
 el('top').innerHTML=top.map(w=>`<tr><td><a href="${safeUrl(w.source_url)}" target="_blank" rel="noreferrer">${escapeHtml(w.workflow)}</a></td><td>${escapeHtml(w.platform)}</td><td class="score">${Number(w.popularity_score).toFixed(3)}</td></tr>`).join('');
 el('freshness').textContent=`Source: ${overview.data_source.replace('_',' ')} · Latest record: ${overview.latest_record_at||'available in dataset'}`;
}).catch(()=>{el('live').textContent='● Service data unavailable';el('live').style.color='#b91c1c'});
</script></body></html>"""
