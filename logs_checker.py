#!/usr/bin/env python3
"""
Logs / Combolist Checker — standalone tool on :5555.

Feed it raw .txt combolists (url:user:pass) and .jsonl files (e.g. contacts).
Everything lands in an in-memory DuckDB table so search stays instant even over
millions of lines. Live-filter as you type; one-click 3-step copy (URL → user →
pass) per row for fast manual checking.

Run:  ./venv/bin/python logs_checker.py    then open http://localhost:5555
"""
import os
import json
import tempfile

import duckdb
import uvicorn
from fastapi import FastAPI, UploadFile, File, Query
from fastapi.responses import HTMLResponse

app = FastAPI()
conn = duckdb.connect(":memory:")
conn.execute("CREATE TABLE entries(kind VARCHAR, source VARCHAR, raw VARCHAR, lc VARCHAR)")
try:
    conn.execute(f"PRAGMA threads={max(2, (os.cpu_count() or 4))}")
except Exception:
    pass
conn.execute("CREATE TABLE files(name VARCHAR, kind VARCHAR, lines BIGINT)")

# Any file dropped in this folder is auto-loaded on startup (persists across restarts).
LOGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs_data")


def _ingest_path(path, filename):
    name = os.path.basename(filename) or "upload"
    kind = "json" if name.lower().endswith((".json", ".jsonl", ".ndjson")) else "text"
    if kind == "text":                       # sniff: a .txt that is actually JSON lines
        try:
            with open(path, "r", errors="ignore") as fh:
                for line in fh:
                    s = line.strip()
                    if s:
                        if s[0] in "{[":
                            kind = "json"
                        break
        except Exception:
            pass
    before = conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    # DuckDB's CSV reader (multi-threaded) treats each line as one VARCHAR column by
    # using a delimiter that won't appear in the data (BEL, 0x07).
    try:
        conn.execute(
            "INSERT INTO entries(kind, source, raw, lc) "
            "SELECT ?, ?, line, lower(line) FROM read_csv(?, delim=chr(7), quote='', escape='', "
            "header=false, columns={'line':'VARCHAR'}, strict_mode=false, "
            "ignore_errors=true, all_varchar=true, max_line_size=10000000) "
            "WHERE line IS NOT NULL AND length(trim(line)) > 0",
            [kind, name, path],
        )
    except Exception:
        # Bulletproof fallback: read lines in Python and bulk-insert in batches.
        batch = []
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                s = line.rstrip("\r\n")
                if not s.strip():
                    continue
                batch.append((kind, name, s, s.lower()))
                if len(batch) >= 50000:
                    conn.executemany("INSERT INTO entries(kind, source, raw, lc) VALUES (?,?,?,?)", batch)
                    batch = []
        if batch:
            conn.executemany("INSERT INTO entries(kind, source, raw, lc) VALUES (?,?,?,?)", batch)
    n = conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0] - before
    conn.execute("INSERT INTO files VALUES (?,?,?)", [name, kind, n])
    return {"name": name, "kind": kind, "lines": n}


def _parse(kind, raw):
    """Turn a stored line into ordered, labelled fields (for display + 3-step copy)."""
    if kind == "json":
        try:
            o = json.loads(raw)
            if isinstance(o, dict):
                f = [{"label": str(k), "value": str(v)} for k, v in o.items()
                     if v not in (None, "") and str(v).lower() not in ("nan", "none", "null")]
                return f or [{"label": "raw", "value": raw}]
            return [{"label": "value", "value": str(o)}]
        except Exception:
            return [{"label": "raw", "value": raw}]
    # credential line: split from the right so https:// stays inside the URL
    parts = raw.rsplit(":", 2)
    if len(parts) == 3:
        return [{"label": "URL", "value": parts[0]},
                {"label": "Username", "value": parts[1]},
                {"label": "Password", "value": parts[2]}]
    if len(parts) == 2:
        return [{"label": "Username", "value": parts[0]},
                {"label": "Password", "value": parts[1]}]
    return [{"label": "Data", "value": raw}]


@app.post("/api/upload")
async def upload(files: list[UploadFile] = File(...)):
    out = []
    for f in files:
        tmp = tempfile.NamedTemporaryFile(delete=False)
        try:
            while True:
                chunk = await f.read(1 << 20)
                if not chunk:
                    break
                tmp.write(chunk)
            tmp.close()
            out.append(_ingest_path(tmp.name, f.filename or "upload"))
        except Exception as e:
            out.append({"name": f.filename, "error": str(e)})
        finally:
            try:
                os.remove(tmp.name)
            except Exception:
                pass
    return {"ok": True, "ingested": out,
            "total": conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]}


@app.get("/api/search")
async def search(q: str = Query(""), page: int = Query(1, ge=1),
                 per_page: int = Query(50, ge=1, le=500)):
    total = conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    q = (q or "").strip()
    offset = (page - 1) * per_page
    if not q:
        matches = total
        rows = conn.execute("SELECT kind, source, raw FROM entries LIMIT ? OFFSET ?",
                            [per_page, offset]).fetchall()
    else:
        # Substring match on the pre-lowercased column — multi-threaded scan.
        matches = conn.execute("SELECT COUNT(*) FROM entries WHERE contains(lc, ?)",
                               [q.lower()]).fetchone()[0]
        rows = conn.execute(
            "SELECT kind, source, raw FROM entries WHERE contains(lc, ?) LIMIT ? OFFSET ?",
            [q.lower(), per_page, offset]).fetchall()
    pages = max(1, (matches + per_page - 1) // per_page)
    results = [{"kind": k, "source": s, "fields": _parse(k, r), "raw": r} for k, s, r in rows]
    return {"total": total, "matches": matches, "page": page, "per_page": per_page,
            "pages": pages, "shown": len(results), "results": results}


@app.get("/api/files")
async def files():
    rows = conn.execute("SELECT name, kind, lines FROM files").fetchall()
    return {"files": [{"name": n, "kind": k, "lines": l} for n, k, l in rows],
            "total": conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]}


@app.post("/api/clear")
async def clear():
    conn.execute("DELETE FROM entries")
    conn.execute("DELETE FROM files")
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
async def home():
    return HTML


HTML = r"""<!DOCTYPE html><html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Logs Checker</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Inter',sans-serif;background:#0b1220;color:#e2e8f0;min-height:100vh}
.wrap{max-width:1080px;margin:0 auto;padding:24px 18px 80px}
h1{font-size:1.5rem;font-weight:800;display:flex;align-items:center;gap:10px;color:#fff}
h1 .b{color:#22d3ee}
.sub{color:#64748b;font-size:.86rem;margin:4px 0 18px}
.drop{border:2px dashed #334155;border-radius:16px;padding:26px;text-align:center;cursor:pointer;transition:.15s;background:#0f1729}
.drop:hover,.drop.over{border-color:#22d3ee;background:#0f1d2e}
.drop .ic{font-size:1.8rem}
.drop b{color:#22d3ee}
.row{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:14px 0}
.stat{background:#0f1729;border:1px solid #1e293b;border-radius:12px;padding:9px 14px;font-size:.85rem}
.stat b{color:#22d3ee;font-family:'JetBrains Mono',monospace}
.searchbar{position:sticky;top:0;z-index:5;background:#0b1220;padding:10px 0}
.searchbar input{width:100%;padding:15px 18px;border-radius:13px;border:1px solid #334155;background:#0f1729;color:#fff;font-size:1.05rem;font-family:'JetBrains Mono',monospace;outline:none}
.searchbar input:focus{border-color:#22d3ee;box-shadow:0 0 0 3px rgba(34,211,238,.15)}
.meta{color:#64748b;font-size:.8rem;margin:6px 2px 12px;font-family:'JetBrains Mono',monospace}
.card{background:#0f1729;border:1px solid #1e293b;border-radius:12px;padding:12px 14px;margin-bottom:9px;display:flex;align-items:center;gap:12px;cursor:pointer;transition:.1s}
.card:hover{border-color:#334155;background:#111c30}
.card .fields{flex:1;min-width:0;display:flex;flex-direction:column;gap:5px}
.frow{display:flex;align-items:center;gap:8px}
.flabel{font-size:.6rem;text-transform:uppercase;letter-spacing:.5px;color:#64748b;width:74px;flex-shrink:0;font-weight:700}
.fval{font-family:'JetBrains Mono',monospace;font-size:.9rem;color:#e2e8f0;word-break:break-all;cursor:pointer;padding:2px 6px;border-radius:5px}
.fval:hover{background:#1e293b;color:#22d3ee}
.fval.next{box-shadow:inset 0 0 0 1px #22d3ee;color:#22d3ee}
.src{font-size:.62rem;color:#475569;font-family:'JetBrains Mono',monospace;flex-shrink:0}
.copybtn{flex-shrink:0;background:#0e7490;color:#fff;border:none;border-radius:10px;padding:11px 14px;font-weight:700;cursor:pointer;min-width:118px;text-align:center;font-size:.82rem}
.copybtn:hover{background:#0891b2}
.copybtn small{display:block;font-size:.62rem;opacity:.8;font-weight:500;font-family:'JetBrains Mono',monospace}
.empty{text-align:center;color:#475569;padding:50px}
.toast{position:fixed;bottom:24px;left:50%;transform:translateX(-50%) translateY(20px);background:#22d3ee;color:#06283d;padding:11px 22px;border-radius:30px;font-weight:800;opacity:0;transition:.2s;z-index:50;font-size:.9rem;box-shadow:0 8px 24px rgba(34,211,238,.4)}
.toast.show{opacity:1;transform:translateX(-50%) translateY(0)}
.spin{display:inline-block;width:14px;height:14px;border:2px solid #334155;border-top-color:#22d3ee;border-radius:50%;animation:s 1s linear infinite;vertical-align:-2px}
@keyframes s{to{transform:rotate(360deg)}}
.clearb{background:transparent;border:1px solid #334155;color:#94a3b8;border-radius:10px;padding:8px 12px;cursor:pointer;font-size:.8rem}
.clearb:hover{border-color:#ef4444;color:#ef4444}
.json .flabel{width:auto;min-width:64px}
.pager{display:flex;gap:6px;flex-wrap:wrap;justify-content:center;margin:18px 0 10px;align-items:center}
.pg{background:#0f1729;border:1px solid #334155;color:#cbd5e1;border-radius:9px;min-width:38px;padding:9px 11px;cursor:pointer;font-weight:700;font-family:'JetBrains Mono',monospace;font-size:.85rem}
.pg:hover:not(:disabled){border-color:#22d3ee;color:#22d3ee}
.pg.act{background:#22d3ee;color:#06283d;border-color:#22d3ee}
.pg:disabled{opacity:.35;cursor:default}
.pgdots{color:#475569;padding:0 2px}
</style></head><body>
<div class="wrap">
  <h1>🔎 Logs <span class="b">Checker</span></h1>
  <div class="sub">Feed raw <b>.txt</b> combolists (url:user:pass) or <b>.jsonl</b> files · live filter over millions of lines · 1-click 3-step copy.</div>

  <div class="drop" id="drop" onclick="fp.click()">
    <div class="ic">📂</div>
    <div>Drop files here or <b>click to upload</b> — .txt / .json / .jsonl (multiple ok)</div>
    <div id="upinfo" style="font-size:.78rem;color:#64748b;margin-top:8px"></div>
  </div>
  <input type="file" id="fp" multiple accept=".txt,.json,.jsonl,.ndjson,text/plain" style="display:none">

  <div class="row">
    <div class="stat">Loaded: <b id="stTotal">0</b> entries</div>
    <div class="stat">Files: <b id="stFiles">0</b></div>
    <button class="clearb" onclick="clearAll()">Clear all</button>
  </div>

  <div class="searchbar">
    <input id="q" placeholder="Type to filter live… e.g. dotm, netflix, 98512…" autocomplete="off" spellcheck="false">
  </div>
  <div class="meta" id="meta">Upload a file to begin.</div>
  <div id="out"></div>
  <div class="pager" id="pager"></div>
</div>
<div class="toast" id="toast"></div>

<script>
const $=id=>document.getElementById(id);
const fp=$('fp'), drop=$('drop');
let timer=null;

function toast(m){const t=$('toast');t.textContent=m;t.classList.add('show');clearTimeout(t._t);t._t=setTimeout(()=>t.classList.remove('show'),1100);}
function copyText(t){
  if(navigator.clipboard && window.isSecureContext){navigator.clipboard.writeText(t).catch(()=>fallback(t));}
  else fallback(t);
}
function fallback(t){const ta=document.createElement('textarea');ta.value=t;ta.style.position='fixed';ta.style.opacity=0;document.body.appendChild(ta);ta.select();try{document.execCommand('copy');}catch(e){}ta.remove();}
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}

/* ---- upload ---- */
fp.onchange=e=>upload(e.target.files);
['dragover','dragenter'].forEach(ev=>drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.add('over');}));
['dragleave','drop'].forEach(ev=>drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.remove('over');}));
drop.addEventListener('drop',e=>{if(e.dataTransfer.files.length)upload(e.dataTransfer.files);});
async function upload(files){
  if(!files||!files.length)return;
  $('upinfo').innerHTML='<span class="spin"></span> Ingesting '+files.length+' file(s)…';
  const fd=new FormData();[...files].forEach(f=>fd.append('files',f));
  try{
    const d=await (await fetch('/api/upload',{method:'POST',body:fd})).json();
    const li=(d.ingested||[]).map(x=>x.error?(x.name+': ERROR'):(x.name+' → '+x.lines.toLocaleString()+' '+x.kind+' lines')).join(' · ');
    $('upinfo').textContent='✅ '+li;
    refreshStats(); doSearch();
  }catch(e){$('upinfo').textContent='Upload failed: '+e.message;}
}
async function refreshStats(){
  const d=await (await fetch('/api/files')).json();
  $('stTotal').textContent=(d.total||0).toLocaleString();
  $('stFiles').textContent=(d.files||[]).length;
}
async function clearAll(){await fetch('/api/clear',{method:'POST'});refreshStats();$('out').innerHTML='';$('meta').textContent='Cleared.';}

/* ---- live search + pagination (50 / page) ---- */
const PER=50;
$('q').addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>doSearch(1),90);});
async function doSearch(page){
  page=page||1;
  const q=$('q').value.trim();
  $('meta').innerHTML='<span class="spin"></span> filtering…';
  try{
    const d=await (await fetch(`/api/search?per_page=${PER}&page=${page}&q=`+encodeURIComponent(q))).json();
    render(d); renderPager(d);
    window.scrollTo({top:0,behavior:'smooth'});
  }catch(e){$('meta').textContent='Error: '+e.message;}
}
function renderPager(d){
  const pages=d.pages||1, cur=d.page||1;
  if(pages<=1){$('pager').innerHTML='';return;}
  const btn=(p,label,dis,act)=>`<button class="pg${act?' act':''}" ${dis?'disabled':''} onclick="doSearch(${p})">${label||p}</button>`;
  let h=btn(1,'«',cur===1)+btn(cur-1,'‹',cur===1);
  let s=Math.max(1,cur-3), e=Math.min(pages,cur+3);
  if(s>1)h+='<span class="pgdots">…</span>';
  for(let p=s;p<=e;p++)h+=btn(p,null,false,p===cur);
  if(e<pages)h+='<span class="pgdots">…</span>';
  h+=btn(cur+1,'›',cur===pages)+btn(pages,'»',cur===pages);
  $('pager').innerHTML=h;
}
function render(d){
  const q=$('q').value.trim();
  const mtxt = typeof d.matches==='number' ? d.matches.toLocaleString() : d.matches;
  $('meta').textContent = q
    ? `${mtxt} match(es) for "${q}" · page ${d.page} of ${d.pages}`
    : `${d.total.toLocaleString()} total · page ${d.page} of ${d.pages}`;
  if(!d.results.length){$('out').innerHTML='<div class="empty">No matching lines.</div>';$('pager').innerHTML='';return;}
  $('out').innerHTML=d.results.map((r,i)=>{
    const fields=r.fields||[];
    const labels=fields.map(f=>f.label).join(' → ');
    const fhtml=fields.map((f,fi)=>`<div class="frow"><span class="flabel">${esc(f.label)}</span><span class="fval" data-i="${i}" data-f="${fi}" onclick="copyField(event,${i},${fi})">${esc(f.value)}</span></div>`).join('');
    return `<div class="card ${r.kind}" data-i="${i}" data-step="0" data-n="${fields.length}">
       <div class="fields">${fhtml}</div>
       <span class="src">${esc(r.source||'')}</span>
       <button class="copybtn" onclick="cycle(event,${i})">Copy ▶<small id="hint-${i}">${esc(labels)}</small></button>
    </div>`;
  }).join('');
  LAST=d.results;
  // mark first field as "next" on each card
  d.results.forEach((r,i)=>highlightNext(i,0));
}
let LAST=[];
function highlightNext(i,step){
  document.querySelectorAll(`.fval[data-i="${i}"]`).forEach(el=>el.classList.toggle('next', +el.dataset.f===step));
  const hint=$('hint-'+i); const f=(LAST[i]&&LAST[i].fields)||[];
  if(hint&&f[step])hint.textContent='next: '+f[step].label;
}
/* 3-step cycle: click ▶ copies URL, then Username, then Password, then repeats */
function cycle(ev,i){
  ev.stopPropagation();
  const card=document.querySelector(`.card[data-i="${i}"]`);
  const f=(LAST[i]&&LAST[i].fields)||[]; if(!f.length)return;
  let step=+card.dataset.step;
  copyText(f[step].value); toast('Copied '+f[step].label);
  step=(step+1)%f.length; card.dataset.step=step; highlightNext(i,step);
}
/* clicking a specific value copies just that field */
function copyField(ev,i,fi){
  ev.stopPropagation();
  const f=(LAST[i]&&LAST[i].fields)||[]; if(!f[fi])return;
  copyText(f[fi].value); toast('Copied '+f[fi].label);
  const card=document.querySelector(`.card[data-i="${i}"]`);
  card.dataset.step=(fi+1)%f.length; highlightNext(i,(fi+1)%f.length);
}
refreshStats();
</script>
</body></html>"""


def _load_startup_files():
    """Auto-ingest any files saved in logs_data/ so they survive restarts."""
    if not os.path.isdir(LOGS_DIR):
        return
    for fn in sorted(os.listdir(LOGS_DIR)):
        p = os.path.join(LOGS_DIR, fn)
        if not os.path.isfile(p):
            continue
        try:
            r = _ingest_path(p, fn)
            print(f"  loaded {fn}: {r['lines']:,} {r['kind']} lines")
        except Exception as e:
            print(f"  failed {fn}: {e}")


if __name__ == "__main__":
    print("Logs Checker → loading saved files from logs_data/ …")
    _load_startup_files()
    print(f"Total: {conn.execute('SELECT COUNT(*) FROM entries').fetchone()[0]:,} entries")
    print("Logs Checker → http://localhost:5555")
    uvicorn.run(app, host="0.0.0.0", port=5555, log_level="warning")
