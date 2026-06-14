from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

# ---------- Shared Navigation Bar HTML ----------
NAV_BAR = """
<div class="gov-strip">
    <div class="gov-left">
        <span class="gov-flag">&#127475;&#127477;</span>
        <span class="gov-org">नेपाल प्रहरी <span class="gov-sep">|</span> Nepal Police · Unified Information Portal</span>
    </div>
    <div class="gov-right">
        <span class="gov-pill"><i class="fas fa-lock"></i> SECURE CONNECTION</span>
        <span class="gov-pill gov-live"><span class="gov-dot"></span> SYSTEM ONLINE</span>
        <span class="gov-pill" id="govClock" title="Nepal Standard Time">NPT --:--:--</span>
    </div>
</div>
<nav class="nav">
    <a class="nav-brand" href="/">
        <img src="/static/np_police_logo.png" alt="Nepal Police" class="nav-logo">
        <span class="nav-brand-text">CRM<small>INFORMATION MANAGEMENT SYSTEM</small></span>
    </a>
    <div class="nav-links">
        <a href="/" class="nav-link">Search</a>
        <a href="/numbers" class="nav-link">Numbers</a>
        <a href="/camera" class="nav-link">CCTV Source</a>
        <a href="/camera/dashboard" class="nav-link">Dashboard</a>
        <a href="/vehicle" class="nav-link">Vehicle</a>
        <a href="/evidence" class="nav-link">Evidence</a>
        <a href="/graph" class="nav-link">Graph</a>
        <a href="/timeline" class="nav-link">Timeline</a>
        <a href="/deepfake" class="nav-link">Deepfake</a>
        <a href="/telegram" class="nav-link">Telegram</a>
        <a href="/logs" class="nav-link" target="_blank">Logs</a>
        <a href="/agent" class="nav-link">Assistant</a>
        <a href="/admin" class="nav-link">Admin</a>
        <a href="/org" class="nav-link">Org</a>
        <a href="/units" class="nav-link">Units</a>
        <a href="/updates" class="nav-link">Updates</a>
        <a href="#" class="nav-link" id="navBell" style="position:relative;display:none;">&#128276;<span id="bellCount" style="position:absolute;top:0;right:0;background:var(--np-red);color:#fff;border-radius:100px;font-size:0.6rem;padding:0 4px;display:none;">0</span></a>
        <a href="/login" class="nav-link" id="navAuth">Sign In</a>
    </div>
</nav>
<div id="bellPanel" style="display:none;position:fixed;top:72px;right:14px;width:320px;max-height:60vh;overflow-y:auto;background:white;border:1px solid var(--np-line);border-radius:var(--np-radius);box-shadow:var(--np-shadow);z-index:2000;padding:8px;"></div>
<script>
// Reflect auth state in the nav: show the signed-in officer + a Sign Out action.
(function(){
    var off = null;
    try { off = JSON.parse(localStorage.getItem('osint_officer') || 'null'); } catch(e){}
    var signedIn = localStorage.getItem('osint_token') && off;
    var el = document.getElementById('navAuth');
    if (el && signedIn) {
        el.textContent = 'Sign Out (' + (off.id || off.name || 'officer') + ')';
        el.href = '#';
        el.onclick = function(e){ e.preventDefault(); localStorage.removeItem('osint_token'); localStorage.removeItem('osint_officer'); location.href='/login'; };
    }
    // In-app notification bell (only for a signed-in officer).
    if (!signedIn) return;
    var bell = document.getElementById('navBell'), badge = document.getElementById('bellCount'), panel = document.getElementById('bellPanel');
    bell.style.display = 'inline-block';
    var myId = off.id;
    async function poll() {
        try {
            var r = await fetch('/api/notifications?officer_id=' + encodeURIComponent(myId), { cache:'no-store' });
            var d = await r.json();
            badge.textContent = d.unread; badge.style.display = d.unread ? 'inline-block' : 'none';
            panel.innerHTML = (d.notifications.length ? '' : '<div style="padding:10px;color:var(--np-muted);font-size:.7rem;font-family:inherit;text-transform:uppercase;">No notifications</div>');
            d.notifications.forEach(function(n){
                var div = document.createElement('div');
                div.style.cssText = 'padding:12px 10px;border-bottom:1px solid var(--np-line);font-family:inherit;' + (n.read?'':'background:rgba(10,42,94,0.03);');
                div.innerHTML = '<b style="font-size:.75rem;color:var(--np-navy);text-transform:uppercase;">'+n.title+'</b><div style="font-size:.7rem;color:var(--np-text);margin-top:4px;">'+n.body+'</div><div style="font-size:.6rem;color:var(--np-muted);margin-top:4px;">'+n.time_str+'</div>';
                panel.appendChild(div);
            });
        } catch(e){}
    }
    bell.onclick = function(e){
        e.preventDefault();
        var open = panel.style.display === 'block';
        panel.style.display = open ? 'none' : 'block';
        if (!open) { fetch('/api/notifications/read', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ officer_id: myId }) }).then(poll); }
    };
    poll(); setInterval(poll, 5000);
})();
</script>
"""

# ---------- Shared Navigation CSS (Formal Government Theme) ----------
NAV_CSS = """
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    :root {
        --np-bg: #f3f4f6;
        --np-card: #ffffff;
        --np-navy: #0a2a5e;
        --np-red: #c8102e;
        --np-text: #111827;
        --np-muted: #4b5563;
        --np-line: #d1d5db;
        --np-radius: 6px;
        --np-shadow: 0 1px 3px 0 rgb(0 0 0 / 0.1), 0 1px 2px -1px rgb(0 0 0 / 0.1);
    }
    body { font-family: 'Inter', system-ui, sans-serif; background: var(--np-bg); color: var(--np-text);
           -webkit-font-smoothing: antialiased; accent-color: var(--np-navy); margin: 0; }
    html { scroll-behavior: smooth; }
    ::selection { background: var(--np-navy); color: #fff; }
    /* Polished scrollbars */
    *::-webkit-scrollbar { width: 8px; height: 8px; }
    *::-webkit-scrollbar-thumb { background: var(--np-line); border-radius: 10px; }
    *::-webkit-scrollbar-thumb:hover { background: var(--np-muted); }
    *::-webkit-scrollbar-track { background: var(--np-bg); }
    
    .gov-strip {
        display: flex; justify-content: space-between; align-items: center;
        flex-wrap: wrap; gap: 8px;
        padding: 6px 24px; background: white;
        border-bottom: 1px solid var(--np-line);
        font-size: 0.65rem; color: var(--np-muted);
        text-transform: uppercase; letter-spacing: 0.5px; font-weight: 600;
    }
    .gov-org { color: var(--np-navy); }
    .gov-pill {
        display: inline-flex; align-items: center; gap: 6px;
        padding: 2px 10px; border: 1px solid var(--np-line);
        margin-left: 10px; font-weight: 700; border-radius: 4px;
    }
    .gov-live { color: #059669; border-color: #059669; }
    .gov-dot {
        width: 8px; height: 8px; background: #059669; border-radius: 50%;
    }
    
    .nav {
        display: flex; align-items: center; justify-content: space-between;
        flex-wrap: wrap; gap: 10px;
        padding: 8px 24px; background: white;
        border-bottom: 2px solid var(--np-navy);
        position: sticky; top: 0; z-index: 1000;
        min-height: 64px; height: auto;
        box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.05);
    }
    .nav-brand { display: flex; align-items: center; gap: 12px; text-decoration: none; }
    .nav-logo { height: 42px; width: 42px; }
    .nav-brand-text {
        display: flex; flex-direction: column; line-height: 1.1;
        font-weight: 800; font-size: 1.1rem; color: var(--np-navy); letter-spacing: -0.5px;
    }
    .nav-brand-text small {
        font-weight: 600; font-size: 0.55rem; letter-spacing: 0.5px; color: var(--np-muted); margin-top: 2px;
        text-transform: uppercase;
    }
    .nav-links { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; justify-content: flex-end; }
    .nav-link {
        color: var(--np-muted); text-decoration: none; font-weight: 700;
        font-size: 0.7rem; padding: 8px 12px; border-radius: 4px;
        transition: all 0.15s; white-space: nowrap; text-transform: uppercase;
    }
    .nav-link:hover { color: var(--np-navy); background: #f3f4f6; }
    .nav-link.active { color: white; background: var(--np-navy); }
    
    @media (max-width: 1100px) {
        .nav { padding: 12px 14px; justify-content: center; }
        .nav-brand-text small { display: none; }
        .nav-links { justify-content: center; width: 100%; gap: 2px; }
    }
"""

@router.get("/login", response_class=HTMLResponse)
async def login_page():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in · Nepal Police CRM &amp; OSINT</title>
<link rel="icon" href="/static/np_police_logo.png">
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;700&display=swap');
    * { box-sizing: border-box; }
    body {
        margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
        font-family: 'Inter', system-ui, sans-serif;
        -webkit-font-smoothing: antialiased;
        background: #eef2f8;
        padding: 20px;
    }
    .card { animation: rise .4s cubic-bezier(.2,.8,.2,1); }
    @keyframes rise { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: none; } }
    .card {
        width: 100%; max-width: 400px; background: white; border: 1px solid #d1d5db;
        padding: 48px 40px; border-radius: 20px; box-shadow: 0 10px 25px -5px rgba(0,0,0,0.1);
    }
    .brand { text-align: center; margin-bottom: 30px; }
    .brand img { height: 70px; width: 70px; margin-bottom: 15px; }
    .brand h1 { margin: 0 0 4px; font-size: 1.5rem; color: #0a2a5e; font-weight: 800; letter-spacing: -0.5px; }
    .brand p { margin: 0; font-size: 0.75rem; color: #64748b; font-weight: 500; text-transform: uppercase; letter-spacing: 0.5px; }
    label { display: block; font-size: 0.75rem; font-weight: 700; color: #1e293b; margin: 20px 0 6px; text-transform: uppercase; }
    input {
        width: 100%; padding: 12px 16px; background: #f8fafc; border: 1px solid #d1d5db;
        color: #1e293b; font-family: inherit; font-size: 0.95rem; border-radius: 10px; transition: 0.15s; outline: none;
    }
    input:focus { border-color: #0a2a5e; box-shadow: 0 0 0 3px rgba(10, 42, 94, 0.1); background: white; }
    button {
        width: 100%; margin-top: 30px; padding: 14px; border: none; background: #0a2a5e;
        color: white; font-weight: 700; font-size: 0.9rem; border-radius: 10px; cursor: pointer; transition: 0.15s;
    }
    button:hover { background: #123e86; transform: translateY(-1px); box-shadow: 0 4px 12px rgba(10, 42, 94, 0.2); }
    button:active { transform: translateY(0); }
    button:disabled { opacity: 0.5; cursor: default; }
    .err { display: none; margin-top: 20px; padding: 12px; border-radius: 8px; border: 1px solid #fee2e2;
           background: #fef2f2; color: #dc2626; font-size: 0.8rem; font-weight: 600; text-align: center; }
    .hint { margin-top: 30px; text-align: center; font-size: 0.7rem; color: #94a3b8; font-weight: 500; }
</style>
</head>
<body>
    <form class="card" id="loginForm" autocomplete="on">
        <div class="brand">
            <img src="/static/np_police_logo.png" alt="Nepal Police">
            <h1>Official Information System</h1>
            <p>Authorized Personnel Only</p>
        </div>
        <label for="pid">Officer ID</label>
        <input id="pid" name="username" type="text" placeholder="Enter ID number" required autofocus>
        <label for="pw">Password</label>
        <input id="pw" name="password" type="password" placeholder="••••••••" required>
        <button type="submit" id="btn">Log in to System</button>
        <div class="err" id="err"></div>
        <div class="hint">Government of Nepal · Nepal Police HQ<br>This system is for official use only. All activities are monitored.</div>
    </form>
<script>
if (localStorage.getItem('osint_token')) { location.href = '/'; }
const form = document.getElementById('loginForm');
const err = document.getElementById('err');
const btn = document.getElementById('btn');
const params = new URLSearchParams(location.search);
const next = params.get('next') || '/';
form.onsubmit = async (e) => {
    e.preventDefault();
    err.style.display = 'none';
    btn.disabled = true; btn.textContent = 'Authenticating...';
    try {
        const res = await fetch('/api/auth/login', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ police_id: document.getElementById('pid').value.trim(),
                                   password: document.getElementById('pw').value })
        });
        const data = await res.json();
        if (!res.ok || !data.success) throw new Error(data.error || 'Login failed');
        localStorage.setItem('osint_token', data.token);
        localStorage.setItem('osint_officer', JSON.stringify(data.officer || {}));
        location.href = next;
    } catch (ex) {
        err.textContent = ex.message; err.style.display = 'block';
        btn.disabled = false; btn.textContent = 'Sign in to System';
    }
};
</script>
</body>
</html>
    """

@router.get("/updates", response_class=HTMLResponse)
async def app_updates():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>App Updates (OTA) · Nepal Police</title>
<link rel="icon" href="/static/np_police_logo.png">
<style>
""" + NAV_CSS + """
    * { box-sizing: border-box; }
    body { margin: 0; font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); }
    .page { max-width: 800px; margin: 40px auto; padding: 0 20px; }
    .card { background: white; border: 1px solid var(--np-line); padding: 40px; margin-bottom: 24px; border-radius: var(--np-radius); box-shadow: var(--np-shadow); }
    h2 { color: var(--np-navy); font-weight: 800; margin: 0 0 10px; font-size: 1.4rem; letter-spacing: -0.5px; }
    .sub { color: var(--np-muted); font-size: 0.9rem; margin-bottom: 24px; line-height: 1.5; font-weight: 500; }
    label { font-size: 0.75rem; font-weight: 800; color: var(--np-muted); display: block; margin: 24px 0 8px; text-transform: uppercase; letter-spacing: 0.5px; }
    input[type=text], textarea, input[type=file] { 
        width: 100%; padding: 12px 16px; background: #f8fafc; border: 1px solid var(--np-line); 
        color: var(--np-text); border-radius: 10px; font-size: 0.95rem; outline: none; transition: 0.15s;
    }
    input:focus, textarea:focus { border-color: var(--np-navy); background: white; }
    button { 
        margin-top: 24px; padding: 14px 28px; border: none; 
        background: var(--np-navy); color: white; font-weight: 700; 
        cursor: pointer; border-radius: 10px; font-size: 0.9rem; transition: 0.15s;
    }
    button:hover { background: #123e86; transform: translateY(-1px); box-shadow: 0 4px 12px rgba(10,42,94,0.2); }
    button:disabled { opacity: 0.5; cursor: default; transform: none; box-shadow: none; }
    .msg { margin-top: 20px; font-size: 0.85rem; font-weight: 600; color: var(--np-navy); }
    .rel { border: 1px solid var(--np-line); background: #f8fafc; padding: 20px; margin-bottom: 16px; border-radius: 12px; }
    .rel b { color: var(--np-navy); font-weight: 800; font-size: 1.1rem; } 
    .rel .meta { font-size: 0.75rem; color: var(--np-muted); font-weight: 500; margin-top: 4px; }
    .rel a { display: inline-block; margin-top: 12px; color: var(--np-navy); font-weight: 700; text-decoration: none; font-size: 0.85rem; border-bottom: 2px solid rgba(10,42,94,0.1); transition: 0.15s; }
    .rel a:hover { border-bottom-color: var(--np-navy); }
    .gate { color: var(--np-red); font-weight: 600; font-size: 0.85rem; border: 1px solid #fee2e2; padding: 16px; background: #fef2f2; margin-bottom: 24px; border-radius: 10px; text-align: center; }
    .gate a { color: var(--np-red); text-decoration: underline; font-weight: 800; }
</style>
</head>
<body>
""" + NAV_BAR + """
<div class="page">
    <div class="card">
        <h2>App Distribution (OTA)</h2>
        <div class="sub">Deploy new <b>.apk</b> or <b>.zip</b> builds to field personnel. Devices will automatically prompt for update on the next sync.</div>
        <div id="gate" class="gate" style="display:none;">Administrative access required. Please <a href="/login">Sign In</a> as an admin to upload builds.</div>
        <form id="upForm">
            <label>Build Version</label>
            <input type="text" id="ver" placeholder="e.g. 1.4.0" required>
            <label>Release Notes</label>
            <textarea id="notes" rows="3" placeholder="Describe key changes and bug fixes..."></textarea>
            <label>Build Package</label>
            <input type="file" id="file" accept=".apk,.zip" required>
            <button type="submit" id="upBtn">Upload and Deploy Build</button>
            <div class="msg" id="msg"></div>
        </form>
    </div>
    <div class="card">
        <h2>Deployment History</h2>
        <div class="sub">Previous stable builds available for rollback or manual installation.</div>
        <div id="rels">Loading deployment history...</div>
    </div>
</div>
<script>
const token = localStorage.getItem('osint_token');
let officer = null; try { officer = JSON.parse(localStorage.getItem('osint_officer')||'null'); } catch(e){}
const isAdmin = token && officer && officer.role === 'admin';
if (!isAdmin) { document.getElementById('gate').style.display='block'; document.getElementById('upBtn').disabled = true; }

async function loadReleases() {
    try {
        const d = await (await fetch('/api/app/releases', { cache:'no-store' })).json();
        const box = document.getElementById('rels');
        if (!d.releases || !d.releases.length) { box.innerHTML = '<div class="sub">No builds uploaded yet.</div>'; return; }
        box.innerHTML = d.releases.map((r,i) =>
            '<div class="rel"><b>v'+r.version+'</b> '+(i===0?'<span style="color:#16a34a">(latest)</span>':'')+
            '<div class="meta">'+r.original+' · '+(r.size/1048576).toFixed(2)+' MB · '+r.time_str+' · by '+r.uploaded_by+'</div>'+
            (r.notes?'<div style="font-size:.82rem;margin:4px 0">'+r.notes+'</div>':'')+
            '<a href="'+r.url+'">⬇ Download '+r.ext.toUpperCase()+'</a> '+
            '<span class="meta">sha256 '+r.sha256.slice(0,16)+'…</span></div>').join('');
    } catch(e) { document.getElementById('rels').textContent = 'Failed to load.'; }
}
loadReleases();

document.getElementById('upForm').onsubmit = async (e) => {
    e.preventDefault();
    const msg = document.getElementById('msg');
    const f = document.getElementById('file').files[0];
    if (!f) { msg.textContent = 'Pick a file.'; return; }
    const fd = new FormData();
    fd.append('version', document.getElementById('ver').value.trim());
    fd.append('notes', document.getElementById('notes').value.trim());
    fd.append('file', f);
    msg.style.color='#334155'; msg.textContent = 'Uploading '+(f.size/1048576).toFixed(1)+' MB…';
    try {
        const r = await fetch('/api/app/upload', { method:'POST', headers:{ 'Authorization':'Bearer '+token }, body: fd });
        const d = await r.json();
        if (!r.ok || !d.success) throw new Error(d.error || 'Upload failed');
        msg.style.color='#16a34a'; msg.textContent = 'Published v'+d.release.version+' ✓';
        document.getElementById('upForm').reset(); loadReleases();
    } catch(ex) { msg.style.color='#c8102e'; msg.textContent = ex.message; }
};
</script>
</body>
</html>
    """

@router.get("/units", response_class=HTMLResponse)
@router.get("/map", response_class=HTMLResponse)
async def units_map():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Live Units · Nepal Police OSINT</title>
<link rel="icon" href="/static/np_police_logo.png">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<style>
""" + NAV_CSS + """
    * { box-sizing: border-box; }
    body { margin: 0; font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); }
    .wrap { display: flex; height: calc(100vh - 64px); }
    #map { flex: 1; border: 1px solid var(--np-line); border-left: none; }
    .side { width: 360px; background: white; border-left: 1px solid var(--np-line); overflow-y: auto; padding: 24px; box-shadow: -4px 0 15px rgba(0,0,0,0.05); z-index: 100; }
    .side h3 { 
        margin: 0 0 24px; color: var(--np-navy); font-weight: 800; text-transform: uppercase; 
        font-size: 0.85rem; border-bottom: 2px solid var(--np-line); padding-bottom: 12px; 
        display: flex; justify-content: space-between; align-items: center; letter-spacing: 0.5px;
    }
    .unit { 
        display: flex; gap: 14px; align-items: center; padding: 14px; border: 1px solid var(--np-line); 
        background: #f8fafc; margin-bottom: 10px; cursor: pointer; transition: all 0.2s; border-radius: 12px;
    }
    .unit:hover { border-color: var(--np-navy); background: white; transform: translateY(-1px); box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1); }
    .udot { width: 10px; height: 10px; flex: none; border-radius: 50%; }
    .on { background: #16a34a; box-shadow: 0 0 8px rgba(22, 163, 74, 0.4); } 
    .off { background: var(--np-muted); }
    .uinfo b { font-size: 0.9rem; color: var(--np-navy); font-weight: 700; } 
    .uinfo span { display: block; font-size: 0.7rem; color: var(--np-muted); text-transform: uppercase; margin-top: 4px; font-weight: 600; letter-spacing: 0.3px; }
    
    .share { 
        margin-top: 24px; padding: 20px; border: 1px solid var(--np-line); background: #f1f5f9; 
        position: relative; border-radius: 16px; 
    }
    .share label { font-size: 0.7rem; font-weight: 800; color: var(--np-navy); text-transform: uppercase; display: block; margin-bottom: 12px; letter-spacing: 0.5px; }
    .share input { 
        width: 100%; padding: 12px; margin-bottom: 12px; background: white; border: 1px solid var(--np-line); 
        color: var(--np-text); border-radius: 10px; font-size: 0.9rem; outline: none; transition: 0.15s;
    }
    .share input:focus { border-color: var(--np-navy); }
    .share button { 
        width: 100%; padding: 12px; border: none; background: var(--np-navy); color: white; 
        font-weight: 700; cursor: pointer; border-radius: 10px; font-size: 0.8rem; transition: 0.15s;
    }
    .share button:hover { background: #123e86; transform: translateY(-1px); }
    .share button.stop { background: var(--np-red); }
    .shint { font-size: 0.65rem; color: var(--np-muted); margin-top: 10px; line-height: 1.5; font-weight: 500; }
</style>
</head>
<body>
""" + NAV_BAR + """
<div class="wrap">
    <div id="map"></div>
    <div class="side">
        <h3>Live Units (<span id="count">0</span>)</h3>
        <div id="unitList"></div>
        <div class="share">
            <label>Field Officer Uplink</label>
            <input id="myId" placeholder="Enter Police ID">
            <button id="shareBtn">Start Sharing My GPS</button>
            <button id="pushBtn" style="background:#0a2a5e;margin-top:8px;">Enable Dispatch Notifications</button>
            <div class="shint" id="shareHint">Transmit your live location to command. Keep this browser tab active.</div>
        </div>
        <div class="share" style="border-color:rgba(10,42,94,0.15);background:rgba(10,42,94,0.03);">
            <label>Command / Dispatch</label>
            <input id="dispTarget" placeholder="Target Officer ID or Area">
            <input id="dispMsg" placeholder="Message content">
            <button id="dispBtn">Send Dispatch Order</button>
            <button id="assignBtn" style="background:#0a2a5e;margin-top:8px;">Assign Unit to Sector</button>
            <div class="shint" id="dispHint">Broadcast operational orders to field personnel or regional sectors.</div>
        </div>
    </div>
</div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const map = L.map('map').setView([27.7172, 85.3240], 12); // Kathmandu default
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(map);
const markers = {};
let centeredOnce = false;

// Build the police-personnel details card shown when a map dot is clicked.
function officerPopup(o){
    const esc = s => String(s==null?'':s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
    const roleLabel = { field_officer:'Field Officer', area_supervisor:'Area Supervisor', admin:'Administrator' }[o.role] || (o.role||'');
    const status = o.online ? '<span style="color:#16a34a;font-weight:600">● ON DUTY</span>'
                            : '<span style="color:#9ca3af;font-weight:600">○ OFFLINE</span>';
    const patrol = (o.status||'').replace(/_/g,' ');
    const acc = (o.accuracy!=null) ? ('±'+Math.round(o.accuracy)+' m') : '—';
    const seen = o.online ? 'live now' : ((o.age_sec!=null?o.age_sec:'?')+'s ago'+(o.last_seen?(' ('+esc(o.last_seen)+')'):''));
    const row = (k,v) => '<tr><td style="color:#6b7280;padding:1px 8px 1px 0;white-space:nowrap">'+k+'</td><td style="font-weight:600">'+v+'</td></tr>';
    return ''
      + '<div style="min-width:210px;font-size:12px;line-height:1.5">'
      +   '<div style="font-size:14px;font-weight:700;margin-bottom:2px">'+esc(o.name)+'</div>'
      +   '<div style="color:#6b7280;margin-bottom:6px">'+esc(o.rank||roleLabel)+'</div>'
      +   '<table style="border-collapse:collapse">'
      +     row('Status', status)
      +     row('Officer ID', esc(o.officer_id))
      +     (roleLabel ? row('Role', esc(roleLabel)) : '')
      +     row('Area', esc(o.area_name||'—')+(o.area_id?(' ('+esc(o.area_id)+')'):''))
      +     (o.supervisor_name ? row('Reports to', esc(o.supervisor_name)+(o.supervisor_id?(' ['+esc(o.supervisor_id)+']'):'')) : '')
      +     (patrol ? row('Patrol', esc(patrol)) : '')
      +     row('GPS accuracy', esc(acc))
      +     row('Last seen', seen)
      +     row('Coords', (o.lat!=null?o.lat.toFixed(5):'?')+', '+(o.lng!=null?o.lng.toFixed(5):'?'))
      +   '</table>'
      +   '<a href="#" onclick="showTrail(\\''+esc(o.officer_id)+'\\');return false;" style="display:inline-block;margin-top:6px;color:#c8102e;font-weight:600;text-decoration:none">Show patrol trail →</a>'
      + '</div>';
}

async function refresh() {
    try {
        const r = await fetch('/api/officers/locations', { cache:'no-store' });
        const d = await r.json();
        const list = document.getElementById('unitList');
        document.getElementById('count').textContent = d.officers.filter(o=>o.online).length;
        list.innerHTML = '';
        const bounds = [];
        d.officers.forEach(o => {
            const ll = [o.lat, o.lng];
            bounds.push(ll);
            const color = o.online ? '#16a34a' : '#9ca3af';
            if (markers[o.officer_id]) {
                markers[o.officer_id].setLatLng(ll);
            } else {
                markers[o.officer_id] = L.circleMarker(ll, { radius:9, color:'#fff', weight:2, fillColor:color, fillOpacity:1 }).addTo(map);
            }
            markers[o.officer_id].setStyle({ fillColor: color });
            markers[o.officer_id].bindPopup(officerPopup(o));
            const row = document.createElement('div');
            row.className = 'unit';
            row.innerHTML = '<div class="udot '+(o.online?'on':'off')+'"></div><div class="uinfo"><b>'+o.name+'</b><span>'+(o.rank||'')+' · '+(o.area_name||'no area')+' · '+(o.online?'live':o.age_sec+'s ago')+'</span></div>';
            row.onclick = () => { map.setView(ll, 16); markers[o.officer_id].openPopup(); showTrail(o.officer_id); };
            list.appendChild(row);
        });
        if (!centeredOnce && bounds.length) { map.fitBounds(bounds, { padding:[50,50], maxZoom:15 }); centeredOnce = true; }
    } catch(e) {}
}
refresh(); setInterval(refresh, 4000);

// --- Trail / history: draw an officer's recent path as a polyline ---
let trailLayer = null;
async function showTrail(pid) {
    try {
        const r = await fetch('/api/officer/track/'+pid+'?minutes=180', { cache:'no-store' });
        const d = await r.json();
        const pts = (d.points||[]).map(p => [p.lat, p.lng]);
        if (trailLayer) { map.removeLayer(trailLayer); trailLayer = null; }
        if (pts.length < 2) return;
        trailLayer = L.polyline(pts, { color:'#c8102e', weight:4, opacity:0.8, dashArray:'6 6' }).addTo(map);
        L.circleMarker(pts[0], { radius:5, color:'#fff', weight:2, fillColor:'#16a34a', fillOpacity:1 }).addTo(trailLayer);
        map.fitBounds(trailLayer.getBounds(), { padding:[60,60], maxZoom:16 });
    } catch(e) {}
}

// --- Officer side: share my GPS ---
let watchId = null;
const myId = document.getElementById('myId');
const btn = document.getElementById('shareBtn');
const hint = document.getElementById('shareHint');
try { const off = JSON.parse(localStorage.getItem('osint_officer')||'null'); if (off && off.id) myId.value = off.id; } catch(e){}
btn.onclick = () => {
    if (watchId !== null) {
        navigator.geolocation.clearWatch(watchId); watchId = null;
        btn.textContent = 'Start sharing my location'; btn.classList.remove('stop');
        hint.textContent = 'Stopped sharing.'; return;
    }
    const id = myId.value.trim();
    if (!id) { hint.textContent = 'Enter your Police ID first.'; return; }
    if (!navigator.geolocation) { hint.textContent = 'Geolocation not supported / needs HTTPS.'; return; }
    watchId = navigator.geolocation.watchPosition(async pos => {
        hint.textContent = 'Sharing… '+pos.coords.latitude.toFixed(5)+', '+pos.coords.longitude.toFixed(5);
        try {
            await fetch('/api/officer/location', { method:'POST', headers:{'Content-Type':'application/json'},
                body: JSON.stringify({ officer_id:id, lat:pos.coords.latitude, lng:pos.coords.longitude, accuracy:pos.coords.accuracy, status:'on_patrol' }) });
        } catch(e){}
    }, err => { hint.textContent = 'GPS error: '+err.message; }, { enableHighAccuracy:true, maximumAge:3000, timeout:10000 });
    btn.textContent = 'Stop sharing'; btn.classList.add('stop');
    hint.textContent = 'Requesting GPS…';
};

// --- Command: dispatch a message / assign to area ---
const dHint = document.getElementById('dispHint');
function dispTarget() {
    const t = document.getElementById('dispTarget').value.trim();
    return /^A\\d+$/i.test(t) ? { area_id: t.toUpperCase() } : { officer_id: t };
}
document.getElementById('dispBtn').onclick = async () => {
    const t = document.getElementById('dispTarget').value.trim();
    const msg = document.getElementById('dispMsg').value.trim();
    if (!t || !msg) { dHint.textContent = 'Enter a target and a message.'; return; }
    try {
        const r = await fetch('/api/notify', { method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify(Object.assign({ title:'Dispatch', body:msg }, dispTarget())) });
        const d = await r.json();
        dHint.textContent = d.success ? ('Sent to: '+d.delivered_to.join(', ')) : ('Error: '+(d.error||'failed'));
    } catch(e) { dHint.textContent = 'Network error.'; }
};
document.getElementById('assignBtn').onclick = async () => {
    const t = document.getElementById('dispTarget').value.trim();
    if (!/^A\\d+$/i.test(t)) { dHint.textContent = 'For assign, put an AREA code (A1/A2) in the target, and the officer ID in the message box.'; return; }
    const officer = document.getElementById('dispMsg').value.trim();
    if (!officer) { dHint.textContent = 'Put the officer ID in the message box to assign.'; return; }
    try {
        const r = await fetch('/api/officer/assign', { method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({ officer_id: officer, area_id: t.toUpperCase() }) });
        const d = await r.json();
        dHint.textContent = d.success ? (officer+' assigned to '+d.area_name+' (notified)') : ('Error: '+(d.error||'failed'));
    } catch(e) { dHint.textContent = 'Network error.'; }
};

// --- Web push: subscribe this device for the entered officer ID ---
function urlB64ToUint8(b64) {
    const pad = '='.repeat((4 - b64.length % 4) % 4);
    const s = (b64 + pad).replace(/-/g,'+').replace(/_/g,'/');
    const raw = atob(s); return Uint8Array.from([...raw].map(c => c.charCodeAt(0)));
}
document.getElementById('pushBtn').onclick = async () => {
    const id = myId.value.trim();
    if (!id) { hint.textContent = 'Enter your Police ID first (for push).'; return; }
    if (!('serviceWorker' in navigator) || !('PushManager' in window)) { hint.textContent = 'Push not supported on this browser.'; return; }
    try {
        const perm = await Notification.requestPermission();
        if (perm !== 'granted') { hint.textContent = 'Notification permission denied.'; return; }
        const reg = await navigator.serviceWorker.register('/sw.js');
        const key = (await (await fetch('/api/push/key')).json()).public_key;
        if (!key) { hint.textContent = 'Push key unavailable on server.'; return; }
        const sub = await reg.pushManager.subscribe({ userVisibleOnly:true, applicationServerKey: urlB64ToUint8(key) });
        await fetch('/api/push/subscribe', { method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({ officer_id:id, subscription: sub.toJSON() }) });
        hint.textContent = 'Push enabled for '+id+' on this device.';
    } catch(e) { hint.textContent = 'Push setup failed: '+e.message; }
};
</script>
</body>
</html>
    """

@router.get("/", response_class=HTMLResponse)
async def root():
    return HTMLResponse("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Nepal Police — CRM & Intelligence Platform</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <link rel="icon" href="/static/np_police_logo.png">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); overflow-x: hidden; }
        """ + NAV_CSS + """
        .wrap { max-width: 1400px; margin: 0 auto; padding: 32px 24px 80px; }
        
        /* Hero Section */
        .hero { 
            background: white; border: 1px solid var(--np-line); border-radius: var(--np-radius);
            padding: 40px; display: flex; align-items: center; gap: 32px; margin-bottom: 24px;
            box-shadow: var(--np-shadow);
        }
        .hero img { 
            height: 100px; width: 100px; border-radius: 0;
            filter: drop-shadow(0 4px 6px rgba(0,0,0,0.1));
        }
        .hero-text h1 { font-size: 2rem; font-weight: 800; color: var(--np-navy); letter-spacing: -1px; }
        .hero-text .np { font-size: 0.8rem; color: var(--np-muted); text-transform: uppercase; letter-spacing: 2px; font-weight: 600; margin-bottom: 4px; }
        .hero-text p { font-size: 0.95rem; color: var(--np-muted); margin-top: 10px; line-height: 1.5; max-width: 700px; }
        
        .hero-stats { margin-left: auto; display: flex; gap: 40px; }
        .hstat { border-left: 1px solid var(--np-line); padding-left: 24px; }
        .hstat .v { font-family: 'JetBrains Mono', monospace; font-size: 1.8rem; font-weight: 800; color: var(--np-navy); }
        .hstat .l { font-size: 0.7rem; text-transform: uppercase; color: var(--np-muted); font-weight: 700; letter-spacing: 0.5px; }

        /* Modern Search Bar */
        .search-container {
            background: white; border: 1px solid var(--np-line); border-radius: var(--np-radius);
            padding: 8px; display: flex; gap: 8px; align-items: center; margin-bottom: 32px;
            box-shadow: var(--np-shadow); transition: border-color 0.2s;
        }
        .search-container:focus-within { border-color: var(--np-navy); }
        .search-container i.lead { color: var(--np-muted); font-size: 1.2rem; margin-left: 16px; }
        .search-container input { 
            flex: 1; border: none; outline: none; font-size: 1.1rem; padding: 12px;
            color: var(--np-text); background: transparent; font-family: inherit;
        }
        .search-container input::placeholder { color: var(--np-muted); opacity: 0.6; }

        .btn { 
            border: 1px solid var(--np-line); background: white; color: var(--np-text);
            padding: 12px 24px; font-weight: 700; cursor: pointer; font-size: 0.85rem;
            display: inline-flex; align-items: center; gap: 8px; transition: all .15s;
            border-radius: 10px; font-family: inherit; text-transform: uppercase;
        }
        .btn:hover { background: #f8fafc; border-color: var(--np-muted); }
        .btn-primary { background: var(--np-navy); color: white; border: none; }
        .btn-primary:hover { background: #123e86; transform: translateY(-1px); box-shadow: 0 4px 12px rgba(10, 42, 94, 0.2); }
        .btn-red { background: var(--np-red); color: white; border: none; }

        .chips { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 24px; }
        .chip { 
            background: rgba(10, 42, 94, 0.05); border: 1px solid rgba(10, 42, 94, 0.1);
            padding: 8px 16px; font-size: 0.8rem; font-weight: 600; color: var(--np-navy);
            border-radius: 100px; display: flex; align-items: center; gap: 6px;
        }

        .section h2 { 
            font-size: 0.9rem; font-weight: 800;
            color: var(--np-navy); text-transform: uppercase; letter-spacing: 1px;
            display: flex; align-items: center; gap: 12px; margin-bottom: 20px;
            padding-bottom: 12px; border-bottom: 2px solid var(--np-line);
        }
        .section h2 .count { background: var(--np-navy); color: white; font-size: 0.7rem; padding: 2px 10px; border-radius: 100px; }

        /* Result Cards Grid */
        .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(400px, 1fr)); gap: 20px; }
        .card { background: white; padding: 24px; border-radius: var(--np-radius); border: 1px solid var(--np-line); transition: all .2s; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }
        .card:hover { transform: translateY(-2px); box-shadow: 0 10px 15px -3px rgba(0,0,0,0.1); border-color: var(--np-navy); }
        
        .person { display: flex; gap: 24px; align-items: flex-start; }
        .avatar { 
            width: 80px; height: 80px; border-radius: 12px; flex-shrink: 0;
            background: #f1f5f9; display: flex; align-items: center; justify-content: center;
            font-size: 1.5rem; font-weight: 700; color: var(--np-muted); border: 1px solid var(--np-line);
            overflow: hidden;
        }
        .avatar img { width: 100%; height: 100%; object-fit: cover; }
        
        .pname { font-weight: 800; font-size: 1.2rem; color: var(--np-navy); letter-spacing: -0.3px; }
        .pid { font-size: 0.75rem; color: var(--np-muted); font-weight: 600; margin: 4px 0 16px; text-transform: uppercase; letter-spacing: 0.5px; }
        
        .kv { display: flex; justify-content: space-between; font-size: 0.85rem; padding: 8px 0; border-bottom: 1px solid #f1f5f9; }
        .kv .k { color: var(--np-muted); font-weight: 500; }
        .kv .v { color: var(--np-text); font-weight: 600; }

        .pactions { display: flex; gap: 10px; margin-top: 24px; }
        .pactions a, .pactions button { 
            flex: 1; text-align: center; font-size: 0.75rem; padding: 10px;
            text-decoration: none; font-weight: 700; cursor: pointer; border: 1px solid var(--np-line);
            border-radius: 8px; background: #f8fafc; color: var(--np-navy); transition: all 0.15s;
            text-transform: uppercase; display: flex; align-items: center; justify-content: center; gap: 6px;
        }
        .pactions a:hover, .pactions button:hover { background: var(--np-navy); color: white; border-color: var(--np-navy); }
        .a-report:hover { background: var(--np-red) !important; border-color: var(--np-red) !important; }

        /* Table */
        .table-wrap { background: white; border: 1px solid var(--np-line); border-radius: var(--np-radius); overflow: hidden; box-shadow: var(--np-shadow); }
        table { width: 100%; border-collapse: collapse; }
        th, td { text-align: left; padding: 16px 20px; font-size: 0.9rem; border-bottom: 1px solid var(--np-line); }
        th { background: #f8fafc; color: var(--np-navy); font-weight: 800; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 1px; }
        tr:last-child td { border-bottom: none; }
        tr:hover td { background: rgba(10, 42, 94, 0.02); }
        .pw { font-family: 'JetBrains Mono', monospace; color: var(--np-red); font-weight: 600; }

        .tg-card { background: white; border: 1px solid var(--np-line); border-left: 4px solid #229ed9; padding: 20px; border-radius: var(--np-radius); box-shadow: var(--np-shadow); }
        .empty { padding: 80px 20px; text-align: center; color: var(--np-muted); background: white; border: 1px dashed var(--np-line); border-radius: var(--np-radius); }
        .empty i { font-size: 3rem; margin-bottom: 16px; opacity: 0.3; }
        
        /* Modal */
        .modal { display: none; position: fixed; inset: 0; background: rgba(10, 42, 94, 0.4); z-index: 3000; align-items: center; justify-content: center; padding: 20px; backdrop-filter: blur(8px); }
        .modal.on { display: flex; }
        .modal .box { background: white; border-radius: 20px; padding: 40px; max-width: 500px; width: 100%; position: relative; box-shadow: 0 25px 50px -12px rgba(0,0,0,0.25); }
        .modal h3 { font-size: 1.5rem; color: var(--np-navy); font-weight: 800; margin-bottom: 24px; letter-spacing: -0.5px; display: flex; align-items: center; gap: 12px; }
        .modal select { width: 100%; padding: 14px; border: 1px solid var(--np-line); border-radius: 12px; font-size: 1rem; margin-bottom: 24px; outline: none; }
        
        /* Forms */
        .fcard { background: white; border: 1px solid var(--np-line); border-radius: var(--np-radius); padding: 32px; margin-bottom: 32px; box-shadow: var(--np-shadow); }
        .frow { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; margin-bottom: 20px; }
        .fcard label { font-size: 0.7rem; font-weight: 800; text-transform: uppercase; color: var(--np-muted); margin-bottom: 8px; display: block; letter-spacing: 0.5px; }
        .fcard input, .fcard select { 
            width: 100%; padding: 12px; background: #f8fafc; border: 1px solid var(--np-line);
            color: var(--np-text); border-radius: 10px; font-size: 0.9rem; outline: none;
        }
        .fcard input:focus { border-color: var(--np-navy); background: white; }
        @media(max-width:760px){.hero{flex-direction:column;text-align:center}.hero-stats{margin:0}.search-container{flex-wrap:wrap}.frow{grid-template-columns:1fr}}
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/"]').classList.add('active');</script>
    <div class="wrap">
        <div class="hero">
            <img src="/static/np_police_logo.png" alt="Nepal Police">
            <div class="hero-text">
                <div class="np">Government of Nepal · Nepal Police</div>
                <h1>National Information Management System</h1>
                <p>Secure, centralized access to citizen records, specialized intelligence data, and operational resources for authorized personnel.</p>
            </div>
            <div class="hero-stats">
                <div class="hstat"><div class="v" id="stRecords">—</div><div class="l">Registered Citizens</div></div>
                <div class="hstat"><div class="v" id="stLeaks">93K+</div><div class="l">External Records</div></div>
                <div class="hstat"><div class="v">14</div><div class="l">District Units</div></div>
            </div>
        </div>

        <div class="search-container">
            <i class="fas fa-search lead"></i>
            <input id="q" placeholder="Enter name, phone, ID, or citizenship number to begin..." autofocus>
            <input type="file" id="faceInput" accept="image/*" style="display:none">
            <button class="btn" onclick="document.getElementById('faceInput').click()">Biometric Match</button>
            <button class="btn btn-primary" onclick="runSearch()">Execute Search</button>
        </div>
        
        <div style="margin: -16px 0 32px 8px; font-size: 0.85rem; color: var(--np-muted);">
            <i class="fas fa-circle-info"></i> Standard lookup across all databases. Use <a onclick="toggleFilters()" style="cursor:pointer;color:var(--np-navy);font-weight:700;text-decoration:underline">Advanced Filtering</a> for specific criteria.
        </div>

        <div id="filterPanel" style="display:none">
            <div class="fcard">
                <div class="frow">
                    <div><label>Full Name</label><input id="fl_name" placeholder="Search by name"></div>
                    <div><label>Father's Name</label><input id="fl_father" placeholder="Search by father's name"></div>
                    <div><label>Phone Number</label><input id="fl_phone" placeholder="98XXXXXXXX"></div>
                </div>
                <div class="frow">
                    <div><label>Citizenship Number</label><input id="fl_citizenship" placeholder="e.g. 27-1-99-12345"></div>
                    <div><label>National ID</label><input id="fl_id" placeholder="Applicant ID"></div>
                    <div><label>District</label><input id="fl_district" placeholder="Kathmandu"></div>
                </div>
                <div class="frow">
                    <div><label>DOB (BS)</label><input id="fl_dob" placeholder="2050 or 2050-01-15"></div>
                    <div><label>Status</label><select id="fl_status"><option value="">All Personnel</option><option value="wanted">Flagged / Wanted</option><option value="missing">Missing</option></select></div>
                    <div style="display:flex;align-items:flex-end;gap:10px">
                        <button class="btn btn-primary" style="flex:1" onclick="applyFilters()">Filter Records</button>
                        <button class="btn" onclick="clearFilters()">Reset</button>
                    </div>
                </div>
            </div>
        </div>

        <div id="results"></div>
    </div>

    <div class="modal" id="repModal"><div class="box">
        <h3>Official Case Documentation</h3>
        <select id="repCase">
            <option value="general">General Investigation</option>
            <option value="fraud">Financial Fraud</option>
            <option value="cybercrime">Cyber Intelligence</option>
            <option value="homicide">Major Crimes</option>
            <option value="missing">Missing Person</option>
            <option value="trafficking">Human Trafficking</option>
        </select>
        <div style="display:flex;gap:12px">
            <button class="btn" style="flex:1" onclick="closeRep()">Cancel</button>
            <button class="btn btn-red" style="flex:1" onclick="downloadReport()">Generate PDF</button>
        </div>
    </div></div>

<script>
const $=id=>document.getElementById(id);
let repCtx=null;
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function initials(n){return (n||'?').split(' ').filter(Boolean).slice(0,2).map(x=>x[0]).join('').toUpperCase();}

fetch('/api/stats').then(r=>r.json()).then(d=>{$('stRecords').textContent=(d.total_records||0).toLocaleString();});

$('q').addEventListener('keypress',e=>{if(e.key==='Enter')runSearch();});
$('faceInput').addEventListener('change',e=>{if(e.target.files[0])faceSearch(e.target.files[0]);});

function personCard(c){
    const av = c.has_photo
        ? `<div class="avatar"><img src="/image/${encodeURIComponent(c.id)}" onerror="this.parentNode.textContent='${initials(c.name)}'"></div>`
        : `<div class="avatar">${initials(c.name)}</div>`;
    const q=encodeURIComponent(c.id||c.name||'');
    return `<div class="card"><div class="person">${av}<div style="flex:1;min-width:0">
        <div class="pname">${esc(c.name)}</div>
        <div class="pid">Applicant ID ${esc(c.id||'N/A')}</div>
        <div class="kv"><span class="k">Phone</span><span class="v">${esc(c.phone||'—')}</span></div>
        <div class="kv"><span class="k">DOB (BS)</span><span class="v">${esc(c.dob||'—')}</span></div>
        <div class="kv"><span class="k">Citizenship</span><span class="v">${esc(c.citizenship_no||'—')}</span></div>
        <div class="kv"><span class="k">District</span><span class="v">${esc(c.district||'—')}</span></div>
        <div class="pactions">
            <a href="/graph?q=${q}"><i class="fas fa-project-diagram"></i> View Graph</a>
            <button class="a-report" onclick='openRep(${JSON.stringify(c).replace(/'/g,"&#39;")})'><i class="fas fa-file-pdf"></i> Case Report</button>
        </div>
    </div></div></div>`;
}

function render(d){
    const counts=d.summary.counts, src=d.summary.sources;
    let h='';
    h+='<div class="chips">';
    h+=`<div class="chip"><i class="fas fa-database"></i> <b>${src.length}</b> Data Sources Queried</div>`;
    if(counts.citizens) h+=`<div class="chip"><b>${counts.citizens}</b> Citizen Matches</div>`;
    if(counts.leaks) h+=`<div class="chip"><b>${counts.leaks}</b> External Hits</div>`;
    if(counts.telegram) h+=`<div class="chip"><b>${counts.telegram}</b> Network Profiles</div>`;
    if(counts.cctv) h+=`<div class="chip"><b>${counts.cctv}</b> Surveillance Matches</div>`;
    h+='</div>';

    if(!src.length){ $('results').innerHTML='<div class="empty"><p>No relevant records found across unified databases.</p></div>'; return; }

    if(d.citizens.length){
        h+=`<div class="section"><h2>National Citizen Registry <span class="count">${d.citizens.length}</span></h2><div class="cards">${d.citizens.map(personCard).join('')}</div></div>`;
    }
    if(d.leaks.length){
        h+=`<div class="section"><h2>External Data Verification <span class="count">${d.leaks.length}</span></h2><div class="table-wrap"><table><tr><th>Origin</th><th>Account Identifier</th><th>Associated Data</th></tr>`;
        h+=d.leaks.map(l=>`<tr><td>${esc(l.domain)}</td><td>${esc(l.user)}</td><td class="pw">${esc(l.password)}</td></tr>`).join('');
        h+='</table></div></div>';
    }
    if(d.telegram.length){
        h+=`<div class="section"><h2>Network Profile Data <span class="count">${d.telegram.length}</span></h2><div class="cards">`;
        h+=d.telegram.map(t=>`<div class="tg-card"><div class="pname">${esc(t.username||t.user_id)}</div>
            <div class="kv"><span class="k">Linked Phone</span><span class="v">${esc(t.phone||'—')}</span></div>
            <div class="kv"><span class="k">Account ID</span><span class="v">${esc(t.user_id||'—')}</span></div>
            <div class="kv"><span class="k">Service Provider</span><span class="v">${esc(t.carrier||'—')}</span></div>
            <div class="kv"><span class="k">Regional Zone</span><span class="v">${esc(t.country||'—')}</span></div></div>`).join('');
        h+='</div></div>';
    }
    if(d.cctv.length){
        h+=`<div class="section"><h2>Surveillance Matches <span class="count">${d.cctv.length}</span></h2><div class="cards">`;
        h+=d.cctv.map(c=>`<div class="card" style="border-left:4px solid var(--np-red)"><div class="pname">${esc(c.camera_id.toUpperCase())}</div><div class="kv"><span class="k">Identified Individual</span><span class="v">${esc(c.match)}</span></div></div>`).join('');
        h+='</div></div>';
    }
    const gq=encodeURIComponent(d.query);
    h+=`<div class="graph-cta">
        <div>
            <div style="font-weight:800;font-size:1.2rem;margin-bottom:4px">Information Relationship Mapping</div>
            <div style="opacity:0.9;font-size:0.9rem">Identified ${counts.graph_nodes} related entities and ${counts.graph_edges} verified data links.</div>
        </div>
        <a class="btn" href="/graph?q=${gq}" style="background:white;color:var(--np-navy);border:none">Access Information Graph</a>
    </div>`;

    $('results').innerHTML=h;
}

async function runSearch(){
    const q=$('q').value.trim();
    if(!q) return;
    $('results').innerHTML='<div class="loading"><i class="fas fa-spinner fa-spin fa-2x"></i><p style="margin-top:12px">Linking all sources…</p></div>';
    try{
        const r=await fetch('/api/intel/unified?q='+encodeURIComponent(q)+'&limit=12');
        render(await r.json());
    }catch(e){ $('results').innerHTML='<div class="empty">Search error: '+esc(e.message)+'</div>'; }
}

function toggleFilters(){const p=$('filterPanel');p.style.display=p.style.display==='none'?'block':'none';}
function clearFilters(){['fl_name','fl_father','fl_phone','fl_citizenship','fl_id','fl_district','fl_dob'].forEach(i=>$(i).value='');$('fl_status').value='';}
async function applyFilters(){
    const p=new URLSearchParams({name:$('fl_name').value,father_name:$('fl_father').value,phone:$('fl_phone').value,citizenship_no:$('fl_citizenship').value,applicant_id:$('fl_id').value,district:$('fl_district').value,dob:$('fl_dob').value,status:$('fl_status').value,limit:60});
    $('results').innerHTML='<div class="loading"><i class="fas fa-spinner fa-spin fa-2x"></i><p style="margin-top:12px">Filtering registry…</p></div>';
    try{
        const r=await fetch('/api/people/filter?'+p.toString()); const d=await r.json();
        if(d.error){ $('results').innerHTML='<div class="empty">'+esc(d.error)+'</div>'; return; }
        if(!d.results.length){ $('results').innerHTML='<div class="empty"><i class="fas fa-user-slash" style="font-size:1.8rem"></i><p style="margin-top:10px">No citizens match these filters.</p></div>'; return; }
        let h='<div class="chips"><div class="chip"><i class="fas fa-filter"></i> Matches: <b>'+d.results.length+'</b>'+(d.total>d.results.length?(' of '+d.total):'')+'</div></div>';
        h+='<div class="section"><h2><i class="fas fa-id-card"></i> Filtered Citizens <span class="count">'+d.results.length+'</span></h2><div class="cards">'+d.results.map(personCard).join('')+'</div></div>';
        $('results').innerHTML=h;
    }catch(e){ $('results').innerHTML='<div class="empty">Filter error: '+esc(e.message)+'</div>'; }
}

async function faceSearch(file){
    $('results').innerHTML='<div class="loading"><i class="fas fa-spinner fa-spin fa-2x"></i><p style="margin-top:12px">Matching face against registry…</p></div>';
    const fd=new FormData(); fd.append('file',file);
    try{
        const r=await fetch('/api/search/face?threshold=0.5',{method:'POST',body:fd});
        const d=await r.json();
        if(!d.success){ $('results').innerHTML='<div class="empty"><i class="fas fa-user-slash" style="font-size:1.8rem"></i><p style="margin-top:10px">'+esc(d.error||'No match')+'</p></div>'; return; }
        // Found a face -> pivot to a full unified search on that citizen ID.
        $('q').value=d.applicant_id;
        const sim=(d.similarity*100).toFixed(1);
        await runSearch();
        $('results').insertAdjacentHTML('afterbegin','<div class="chip" style="margin-bottom:14px;background:#fdeef0"><i class="fas fa-camera"></i> Face matched ID '+esc(d.applicant_id)+' at <b>'+sim+'%</b></div>');
    }catch(e){ $('results').innerHTML='<div class="empty">Face search error: '+esc(e.message)+'</div>'; }
}

function openRep(c){ repCtx=c; $('repModal').classList.add('on'); }
function closeRep(){ $('repModal').classList.remove('on'); }
async function downloadReport(){
    if(!repCtx) return;
    const body={query:repCtx.id||repCtx.name,case_type:$('repCase').value,citizens:[{id:repCtx.id,applicant_id:repCtx.id}]};
    const r=await fetch('/api/generate-report',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const blob=await r.blob();
    const a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download=($('repCase').value)+'_'+(repCtx.id||'report')+'.pdf'; a.click();
    closeRep();
}
</script>
</body>
</html>
    """)

@router.get("/camera", response_class=HTMLResponse)
@router.get("/camara", response_class=HTMLResponse)
@router.get("/camera/source/{camera_id}", response_class=HTMLResponse)
@router.get("/camara/source/{camera_id}", response_class=HTMLResponse)
async def camera_source(camera_id: str = "cam1"):
    camera_id = (camera_id or "cam1").lower().replace("camera", "cam")
    if camera_id not in ["cam1", "cam2", "cam3", "cam4"]:
        camera_id = "cam1"
    return """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>CCTV Source</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
    <style>
        * { box-sizing: border-box; }
        body { background: var(--np-bg); color: var(--np-text); margin: 0; font-family: 'Inter', sans-serif; }
        """ + NAV_CSS + """
        .wrap { max-width: 1100px; margin: 0 auto; padding: 32px 24px; }
        .top { display: flex; align-items: center; justify-content: space-between; gap: 24px; flex-wrap: wrap; margin-bottom: 24px; }
        .title h1 { margin: 0; font-size: 1.8rem; font-weight: 800; color: var(--np-navy); letter-spacing: -0.5px; }
        .title p { margin: 6px 0 0; color: var(--np-muted); font-size: 0.95rem; }
        .panel { background: white; border: 1px solid var(--np-line); border-radius: var(--np-radius); padding: 24px; margin-bottom: 24px; box-shadow: var(--np-shadow); }
        .controls { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; }
        button, select { 
            background: var(--np-navy); border: none; color: white; padding: 12px 20px; 
            border-radius: 10px; cursor: pointer; font-weight: 700; font-family: inherit; font-size: 0.9rem;
            transition: all 0.15s;
        }
        button:hover { background: #123e86; transform: translateY(-1px); }
        button:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }
        select { background: #f1f5f9; color: var(--np-text); border: 1px solid var(--np-line); }
        .status { padding: 12px 16px; border-radius: 10px; background: #f8fafc; color: var(--np-navy); border: 1px solid var(--np-line); font-weight: 600; font-size: 0.9rem; }
        .previewBox { position: relative; background: #000; border: 1px solid var(--np-line); border-radius: var(--np-radius); overflow: hidden; min-height: 360px; display: flex; align-items: center; justify-content: center; box-shadow: inset 0 2px 4px rgba(0,0,0,0.2); }
        video { width: 100%; max-height: 70vh; object-fit: contain; display: none; background: #000; }
        .stamp { position: absolute; top: 16px; left: 16px; background: rgba(0,0,0,0.7); backdrop-filter: blur(4px); padding: 8px 12px; border-radius: 8px; font-family: 'JetBrains Mono', monospace; color: #fff; font-size: 0.75rem; border: 1px solid rgba(255,255,255,0.1); }
        .log { height: 200px; overflow-y: auto; background: #f8fafc; border: 1px solid var(--np-line); border-radius: 12px; padding: 16px; font-family: 'JetBrains Mono', monospace; font-size: 0.75rem; color: var(--np-text); }
        .hint-text { color: var(--np-navy); font-size: 0.9rem; line-height: 1.5; font-weight: 500; }
        .gridlinks { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 16px; margin-top: 20px; }
        .gridlinks a { text-decoration: none; color: var(--np-navy); background: white; border: 1px solid var(--np-line); padding: 16px; border-radius: 12px; text-align: center; display: flex; flex-direction: column; align-items: center; gap: 12px; transition: all 0.15s; }
        .gridlinks a:hover { border-color: var(--np-navy); transform: translateY(-2px); box-shadow: var(--np-shadow); }
        .gridlinks a span { font-weight: 700; font-size: 0.85rem; }
        .qr { width: 120px; height: 120px; background: #fff; border-radius: 8px; padding: 8px; display: flex; align-items: center; justify-content: center; border: 1px solid var(--np-line); }
        .qr img, .qr canvas { width: 100%; height: 100%; display: block; }
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/camera"]').classList.add('active');</script>
    <div class="wrap">
        <div class="top">
            <div class="title">
                <h1>Phone Camera Source - <span id="camTitle"></span></h1>
                <p>This page turns the phone/browser camera into one CCTV channel.</p>
            </div>
            <div class="controls">
                <select id="cameraSelect">
                    <option value="cam1">Camera 1</option>
                    <option value="cam2">Camera 2</option>
                    <option value="cam3">Camera 3</option>
                    <option value="cam4">Camera 4</option>
                </select>
                <button id="startBtn">Start Streaming</button>
                <button id="stopBtn" disabled>Stop</button>
            </div>
        </div>
        <div class="panel hint-text">
            Use one phone per camera channel. Example: phone 1 opens <b>/camera/source/cam1</b>, phone 2 opens <b>/camera/source/cam2</b>. Dashboard shows all cameras.
            <div style="margin-top:8px;color:var(--np-muted);font-size:13px">Scan a code with another phone (same network) to open that channel and start streaming.</div>
            <div class="gridlinks">
                <a href="/camera/source/cam1"><div class="qr" id="qr-cam1"></div><span>Open Cam 1</span></a>
                <a href="/camera/source/cam2"><div class="qr" id="qr-cam2"></div><span>Open Cam 2</span></a>
                <a href="/camera/source/cam3"><div class="qr" id="qr-cam3"></div><span>Open Cam 3</span></a>
                <a href="/camera/source/cam4"><div class="qr" id="qr-cam4"></div><span>Open Cam 4</span></a>
                <a href="/camera/dashboard"><div class="qr" id="qr-dash"></div><span>Open Dashboard</span></a>
            </div>
        </div>
        <div class="panel">
            <div class="status" id="status">Not streaming</div>
            <div class="previewBox">
                <video id="preview" autoplay playsinline muted></video>
                <div class="stamp" id="stamp">NO SIGNAL</div>
            </div>
            <div class="log" id="logPanel"></div>
        </div>
    </div>
<script>
const INITIAL_CAMERA_ID = '""" + camera_id + """';
let cameraId = INITIAL_CAMERA_ID;
let stream = null;
let intervalId = null;
let capturing = false;
let videoElement = null;
let inFlight = false;
let sentFrames = 0;

const startBtn = document.getElementById('startBtn');
const stopBtn = document.getElementById('stopBtn');
const statusDiv = document.getElementById('status');
const logDiv = document.getElementById('logPanel');
const previewVideo = document.getElementById('preview');
const stamp = document.getElementById('stamp');
const cameraSelect = document.getElementById('cameraSelect');
const camTitle = document.getElementById('camTitle');

cameraSelect.value = cameraId;
camTitle.textContent = cameraId.toUpperCase();
cameraSelect.onchange = () => {
    const next = cameraSelect.value;
    if (stream) {
        addLog('Stop streaming before changing camera channel.', true);
        cameraSelect.value = cameraId;
        return;
    }
    location.href = '/camera/source/' + next;
};

const captureCanvas = document.createElement('canvas');
const captureCtx = captureCanvas.getContext('2d', { alpha:false });

function addLog(msg, isError=false) {
    const p = document.createElement('div');
    p.textContent = new Date().toLocaleTimeString() + ' - ' + msg;
    p.style.color = isError ? '#ff8a8a' : '#15803d';
    logDiv.appendChild(p);
    p.scrollIntoView({block:'end'});
    while (logDiv.children.length > 120) logDiv.removeChild(logDiv.firstChild);
}

function updateStamp() {
    stamp.textContent = `${cameraId.toUpperCase()} | ${new Date().toLocaleString()} | sent ${sentFrames}`;
}
setInterval(updateStamp, 1000);

startBtn.onclick = async () => {
    if (stream) return;
    addLog('Starting ' + cameraId + '...');
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        statusDiv.textContent = 'Camera API unavailable. Use HTTPS or localhost.';
        addLog('getUserMedia unavailable. Open via HTTPS.', true);
        return;
    }
    try {
        stream = await navigator.mediaDevices.getUserMedia({
            video: {
                // Request 720p so the camera DELIVERS HD: the live feed is still
                // downscaled to 480 (light), but a periodic full-res frame is sent for
                // sharp admin zoom. Phones honour 'ideal' and fall back gracefully.
                width: { ideal: 1280 },
                height: { ideal: 720 },
                facingMode: 'environment',
                frameRate: { ideal: 10, max: 15 }
            },
            audio: false
        });
        videoElement = document.createElement('video');
        videoElement.srcObject = stream;
        videoElement.autoplay = true;
        videoElement.playsInline = true;
        videoElement.muted = true;
        await videoElement.play();
        previewVideo.srcObject = stream;
        previewVideo.style.display = 'block';

        capturing = true;
        captureLoop(); // adaptive self-pacing loop (sends next frame as soon as prev completes)
        startHiRes();  // periodic 720p frame for sharp admin zoom (separate from live feed)
        startBtn.disabled = true;
        stopBtn.disabled = false;
        statusDiv.textContent = `${cameraId.toUpperCase()} streaming (adaptive FPS)`;
        addLog('Streaming started. Dashboard should show this camera.');
    } catch (err) {
        statusDiv.textContent = 'Camera error: ' + err.message;
        addLog(err.name + ': ' + err.message, true);
    }
};

const MIN_FRAME_GAP = 50;  // ms floor between sends (~20 FPS cap)
function captureLoop() {
    if (!capturing) return;
    const started = performance.now();
    if (!videoElement || !videoElement.videoWidth) {
        setTimeout(captureLoop, MIN_FRAME_GAP);
        return;
    }
    let width = videoElement.videoWidth, height = videoElement.videoHeight;
    const maxDim = 480;
    if (width > height && width > maxDim) { height = Math.round(height * maxDim / width); width = maxDim; }
    else if (height > maxDim) { width = Math.round(width * maxDim / height); height = maxDim; }
    captureCanvas.width = width;
    captureCanvas.height = height;
    captureCtx.drawImage(videoElement, 0, 0, width, height);
    updateStamp();
    captureCanvas.toBlob(async (blob) => {
        if (blob) {
            const formData = new FormData();
            formData.append('file', blob, cameraId + '.jpg');
            try {
                const res = await fetch('/api/upload_frame/' + cameraId, { method:'POST', body:formData });
                const data = await res.json();
                sentFrames++;
                if (data.match) addLog('MATCH: ' + data.match, true);
            } catch (err) {
                statusDiv.textContent = 'Upload/network error';
            }
        }
        // Pace the next frame: fire immediately once the round-trip is done,
        // but never faster than the FPS cap. Adapts to server + network speed.
        const elapsed = performance.now() - started;
        const wait = Math.max(0, MIN_FRAME_GAP - elapsed);
        if (capturing) setTimeout(captureLoop, wait);
    }, 'image/jpeg', 0.55);
}

// ---- High-res frame for admin zoom (sent ~1/sec, independent of the live feed) ----
const hiCanvas = document.createElement('canvas');
const hiCtx = hiCanvas.getContext('2d', { alpha:false });
let hiTimer = null, hiInFlight = false;
function startHiRes() {
    if (hiTimer) clearInterval(hiTimer);
    hiTimer = setInterval(sendHiResFrame, 1200);
}
function stopHiRes() {
    if (hiTimer) { clearInterval(hiTimer); hiTimer = null; }
}
function sendHiResFrame() {
    if (!capturing || hiInFlight || !videoElement || !videoElement.videoWidth) return;
    let w = videoElement.videoWidth, h = videoElement.videoHeight;
    const maxDim = 1280;   // keep native HD detail for zoom
    if (w > h && w > maxDim) { h = Math.round(h * maxDim / w); w = maxDim; }
    else if (h > maxDim) { w = Math.round(w * maxDim / h); h = maxDim; }
    hiCanvas.width = w; hiCanvas.height = h;
    hiCtx.drawImage(videoElement, 0, 0, w, h);
    hiCanvas.toBlob(async (blob) => {
        if (!blob) return;
        hiInFlight = true;
        try {
            const fd = new FormData();
            fd.append('file', blob, cameraId + '_hi.jpg');
            await fetch('/api/upload_full/' + cameraId, { method:'POST', body:fd });
        } catch (e) { /* best-effort */ }
        finally { hiInFlight = false; }
    }, 'image/jpeg', 0.72);
}

stopBtn.onclick = () => {
    capturing = false;
    stopHiRes();
    if (intervalId) clearInterval(intervalId);
    if (stream) stream.getTracks().forEach(t => t.stop());
    stream = null;
    previewVideo.srcObject = null;
    previewVideo.style.display = 'none';
    startBtn.disabled = false;
    stopBtn.disabled = true;
    statusDiv.textContent = 'Stopped';
    addLog('Streaming stopped.');
};
updateStamp();

// QR codes: another phone on the same network can scan one to open that channel.
// We encode location.origin so the code points at the exact host:port this page
// was reached on. If the CDN lib didn't load, the text links still work.
(function makeQRCodes(){
    if (!window.QRCode) { addLog('QR library unavailable — use the text links instead.', true); return; }
    const targets = {
        'qr-cam1': '/camera/source/cam1',
        'qr-cam2': '/camera/source/cam2',
        'qr-cam3': '/camera/source/cam3',
        'qr-cam4': '/camera/source/cam4',
        'qr-dash': '/camera/dashboard'
    };
    for (const id in targets) {
        const el = document.getElementById(id);
        if (el) new QRCode(el, { text: location.origin + targets[id], width:92, height:92, correctLevel: QRCode.CorrectLevel.M });
    }
})();
</script>
</body>
</html>
    """

@router.get("/camera/dashboard", response_class=HTMLResponse)
@router.get("/camara/dashboard", response_class=HTMLResponse)
async def camera_dashboard():
    return """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Hikvision Style CCTV Dashboard</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <style>
        * { box-sizing: border-box; }
        body { margin: 0; background: var(--np-bg); color: var(--np-text); font-family: 'Inter', sans-serif; overflow: hidden; }
        """ + NAV_CSS + """
        .shell { display: grid; grid-template-columns: 260px 1fr 320px; height: calc(100vh - 64px); }
        .sidebar, .rightbar { background: white; border-color: var(--np-line); border-style: solid; overflow-y: auto; }
        .sidebar { border-width: 0 1px 0 0; padding: 20px; }
        .rightbar { border-width: 0 0 0 1px; padding: 20px; }
        
        .brandBox { background: #f8fafc; border: 1px solid var(--np-line); border-radius: 12px; padding: 16px; margin-bottom: 20px; }
        .brandBox h2 { margin: 0; font-size: 1rem; color: var(--np-navy); font-weight: 800; }
        .brandBox p { margin: 4px 0 0; color: var(--np-muted); font-size: 0.75rem; font-weight: 500; }
        
        .camButton { 
            display: flex; justify-content: space-between; align-items: center; width: 100%; 
            background: white; border: 1px solid var(--np-line); color: var(--np-navy); 
            padding: 12px 16px; margin-bottom: 8px; border-radius: 10px; cursor: pointer; 
            text-align: left; font-family: inherit; font-size: 0.85rem; font-weight: 600;
            transition: all 0.15s;
        }
        .camButton:hover { border-color: var(--np-navy); background: #f8fafc; }
        .camButton.active { background: rgba(10, 42, 94, 0.05); border-color: var(--np-navy); box-shadow: 0 0 0 1px var(--np-navy); }
        
        .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--np-muted); }
        .dot.online { background: #16a34a; box-shadow: 0 0 8px rgba(22, 163, 74, 0.4); }
        .dot.alert { background: var(--np-red); box-shadow: 0 0 8px rgba(200, 16, 46, 0.4); }
        
        .main { padding: 20px; min-width: 0; display: flex; flex-direction: column; gap: 16px; }
        .toolbar { 
            height: 56px; background: white; border: 1px solid var(--np-line); border-radius: 12px; 
            display: flex; align-items: center; justify-content: space-between; padding: 0 16px;
            box-shadow: var(--np-shadow);
        }
        .toolbar strong { color: var(--np-navy); font-size: 0.9rem; font-weight: 800; }
        .toolbar .actions { display: flex; gap: 8px; }
        
        button { 
            border: none; background: var(--np-navy); color: #fff; padding: 8px 16px; 
            border-radius: 8px; cursor: pointer; font-weight: 700; font-family: inherit; font-size: 0.8rem;
            transition: all 0.15s;
        }
        button:hover { background: #123e86; transform: translateY(-1px); }
        button.red { background: var(--np-red); }
        button.red:hover { background: #a50d26; }
        
        .grid { flex: 1; min-height: 0; display: grid; grid-template-columns: repeat(2, 1fr); grid-template-rows: repeat(2, 1fr); gap: 12px; }
        .tile { 
            position: relative; background: #000; border: 1px solid var(--np-line); 
            border-radius: 12px; overflow: hidden; cursor: pointer; transition: all 0.2s;
        }
        .tile:hover { border-color: var(--np-navy); box-shadow: var(--np-shadow); }
        .tile canvas { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
        
        .tileHeader { 
            position: absolute; top: 0; left: 0; right: 0; height: 40px; 
            display: flex; align-items: center; justify-content: space-between; padding: 0 16px; 
            background: linear-gradient(to bottom, rgba(0,0,0,0.8), transparent); 
            font-size: 0.8rem; font-weight: 700; color: white; pointer-events: none;
        }
        .tileFooter { 
            position: absolute; bottom: 0; left: 0; right: 0; height: 32px; 
            display: flex; align-items: center; justify-content: space-between; padding: 0 16px; 
            background: linear-gradient(to top, rgba(0,0,0,0.8), transparent); 
            font-size: 0.7rem; color: rgba(255,255,255,0.8); pointer-events: none;
        }
        
        .card { background: white; border: 1px solid var(--np-line); border-radius: 12px; padding: 16px; margin-bottom: 16px; box-shadow: 0 1px 2px rgba(0,0,0,0.05); }
        .card h3 { margin: 0 0 12px; font-size: 0.85rem; font-weight: 800; color: var(--np-navy); text-transform: uppercase; letter-spacing: 0.5px; }
        
        .kv { display: flex; justify-content: space-between; gap: 10px; font-size: 0.75rem; padding: 8px 0; border-bottom: 1px solid #f1f5f9; }
        .kv:last-child { border-bottom: none; }
        .kv .k { color: var(--np-muted); font-weight: 500; }
        .kv .v { color: var(--np-text); font-weight: 700; }
        
        .alert-item { 
            display: flex; gap: 12px; background: #f8fafc; border: 1px solid var(--np-line); 
            border-left: 4px solid var(--np-red); border-radius: 12px; padding: 12px; margin-bottom: 12px; 
            animation: alertIn 0.3s ease; 
        }
        @keyframes alertIn { from { opacity: 0; transform: translateY(-8px); } to { opacity: 1; transform: none; } }
        .alert-photo { width: 48px; height: 48px; border-radius: 8px; flex-shrink: 0; overflow: hidden; background: #e2e8f0; }
        .alert-photo img { width: 100%; height: 100%; object-fit: cover; }
        .alert-body { flex: 1; min-width: 0; font-size: 0.75rem; }
        .alert-name { font-weight: 800; font-size: 0.9rem; color: var(--np-navy); margin-bottom: 2px; }
        .alert-loc { color: var(--np-red); font-weight: 700; font-size: 0.7rem; margin-top: 4px; }
        
        @media(max-width: 1100px) { 
            .shell { grid-template-columns: 1fr; height: auto; }
            .sidebar, .rightbar { border: none; }
            .grid { height: 600px; }
        }
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/camera/dashboard"]').classList.add('active');</script>
    <style>
        .tileDel { position:absolute; top:6px; right:8px; z-index:6; width:24px; height:24px; border:none; border-radius:6px; background:rgba(220,38,38,.85); color:#fff; font-size:15px; line-height:1; cursor:pointer; display:none; }
        .tile:hover .tileDel { display:block; }
        .addBox { background:#fff; max-width:440px; margin:8vh auto; padding:22px; border-radius:16px; }
        .addBox h2 { color:#0a2a5e; margin-bottom:12px; }
        .addBox label { display:block; font-size:12px; font-weight:700; color:#64748b; margin:10px 0 4px; }
        .addBox input, .addBox select, .addBox textarea { width:100%; padding:10px; border:1px solid #cbd5e1; border-radius:9px; font-size:14px; font-family:inherit; }
    </style>
    <div class="shell">
        <aside class="sidebar">
            <div class="brandBox"><h2>HIK-VIEW CCTV</h2><p>Multi-camera live monitor</p></div>
            <div id="camButtons"></div>
            <button class="camButton" style="justify-content:center;font-weight:800;color:#0a7d2c;border-color:#86efac;background:#f0fdf4" onclick="openAddCamera()">＋ Add Camera</button>
            <div class="card"><h3>Open phone sources</h3>
                <div id="sourceLinks">loading…</div>
            </div>
            <div class="card"><h3>RTMP Push <span id="rtmpDot" class="dot"></span></h3>
                <div style="font-size:11px;color:#64748b;margin-bottom:6px">Push from OBS / Larix / RTMP camera. Streams to cam1–4 auto-appear above.</div>
                <div id="rtmpUrls" style="font-family:monospace;font-size:11px;color:#0a2a5e;word-break:break-all;line-height:1.7">loading…</div>
            </div>
            <div class="card"><h3>RTSP for selected camera</h3>
                <input class="rtspInput" id="rtspInput" placeholder="rtsp://user:pass@192.168.1.50:554/stream1">
                <div class="miniRow">
                    <button class="green" onclick="startRtsp(selectedCam)">Start RTSP</button>
                    <button class="red" onclick="stopRtsp(selectedCam)">Stop RTSP</button>
                </div>
                <div class="kv"><span>Mode</span><b id="infoSource">idle</b></div>
            </div>
        </aside>
        <main class="main">
            <div class="toolbar">
                <div><strong id="selectedTitle">Camera 1</strong> <span id="selectedStatus">connecting...</span></div>
                <div class="actions">
                    <button class="green" onclick="startRecording(selectedCam)">Start REC</button>
                    <button class="red" onclick="stopRecording(selectedCam)">Stop REC</button>
                    <button onclick="openFullscreen(selectedCam)">Full Screen</button>
                </div>
            </div>
            <section class="grid" id="grid"><!-- tiles rendered from /api/cameras --></section>
        </main>
        <aside class="rightbar">
            <div class="card alertsCard"><h3><i class="fas fa-triangle-exclamation"></i> Active Alerts <span id="alertCount" class="alertCount">0</span></h3>
                <div id="alertsList"><div class="noAlerts">No watchlist detections yet. Wanted / Missing subjects appear here the moment a camera spots them.</div></div>
            </div>
            <div class="card"><h3>Selected Camera</h3>
                <div class="kv"><span>Camera</span><b id="infoCam">cam1</b></div>
                <div class="kv"><span>Status</span><b id="infoStatus">offline</b></div>
                <div class="kv"><span>Frames</span><b id="infoFrames">0</b></div>
                <div class="kv"><span>Match</span><b id="infoMatch">none</b></div>
                <div class="kv"><span>Recording</span><b id="infoRec">off</b></div>
            </div>
            <div class="card"><h3>Event Log</h3><div class="log" id="logPanel"></div></div>
        </aside>
    </div>
    <style>
        /* Admin PTZ zoom control (server-side sharp zoom). Gemini to refine styling. */
        .ptz{position:absolute;left:50%;bottom:14px;transform:translateX(-50%);z-index:10;display:flex;align-items:center;gap:6px;background:rgba(7,16,38,.86);border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:7px 10px;backdrop-filter:blur(6px);box-shadow:0 10px 30px rgba(0,0,0,.5)}
        .ptz button{min-width:34px;height:34px;border:none;border-radius:9px;background:#0a2a5e;color:#fff;font-weight:800;font-size:15px;cursor:pointer;padding:0 9px;line-height:1}
        .ptz button:hover{background:#123e86}
        .ptz button.red{background:#c8102e}
        .ptz .ptz-lvl{min-width:46px;text-align:center;color:#fff;font-weight:800;font-size:14px;font-variant-numeric:tabular-nums}
        .ptz .ptz-sep{width:1px;height:24px;background:rgba(255,255,255,.18);margin:0 3px}
        .ptz .ptz-msg{color:#fcd34d;font-size:12px;font-weight:700;margin-left:4px;max-width:160px}
    </style>
    <div class="modal" id="modal">
        <div class="modalTop"><h2 id="modalTitle">Camera</h2><span class="zoomBadge" id="zoom-fs"></span><div><button class="green" onclick="startRecording(fullscreenCam)">Start REC</button> <button class="red" onclick="stopRecording(fullscreenCam)">Stop REC</button> <button onclick="closeFullscreen()">Close</button></div></div>
        <div class="fsWrap" id="fsWrap">
            <canvas id="fullscreenCanvas"></canvas>
            <img id="zoomImg" alt="zoomed view" style="display:none;position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#000">
            <div class="ptz" id="ptz">
                <button onclick="zStep(-0.5)" title="Zoom out">&minus;</button>
                <span class="ptz-lvl" id="ptzLevel">1.0&times;</span>
                <button onclick="zStep(0.5)" title="Zoom in">+</button>
                <span class="ptz-sep"></span>
                <button onclick="zPan(0,-0.07)" title="Pan up">&#9650;</button>
                <button onclick="zPan(-0.07,0)" title="Pan left">&#9664;</button>
                <button onclick="zPan(0.07,0)" title="Pan right">&#9654;</button>
                <button onclick="zPan(0,0.07)" title="Pan down">&#9660;</button>
                <span class="ptz-sep"></span>
                <button onclick="zReset()" title="Reset to 1&times;">&#8635;</button>
                <button onclick="zSnap()" title="Save full-res snapshot">&#10515; Snap</button>
                <span class="ptz-msg" id="ptzMsg"></span>
            </div>
        </div>
    </div>
    <div class="modal" id="addModal">
        <div class="addBox">
            <h2>Add Camera</h2>
            <label>Label</label><input id="acLabel" placeholder="e.g. Front Gate">
            <label>Location</label><input id="acLocation" placeholder="e.g. Main Gate">
            <label>Alert area (officers notified)</label>
            <select id="acArea"><option value="">— Station-wide (all officers) —</option></select>
            <label>Source</label>
            <select id="acSource" onchange="acToggle()">
                <option value="rtmp">RTMP push (OBS / phone app)</option>
                <option value="rtsp">RTSP URL (IP camera)</option>
                <option value="browser">Browser / phone camera</option>
            </select>
            <div id="acUrlWrap" style="display:none"><label>RTSP URL(s) — one per line for bulk</label>
                <textarea id="acUrl" rows="3" placeholder="rtsp://user:pass@192.168.1.50:554/stream1"></textarea></div>
            <div id="acHint" style="font-size:12px;color:#64748b;margin:8px 0"></div>
            <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:12px">
                <button class="red" onclick="closeAddCamera()">Cancel</button>
                <button class="green" onclick="submitAddCamera()">Add Camera</button>
            </div>
        </div>
    </div>
<script>
let cams = [];                 // populated from /api/cameras
let areas = [];                // org areas [{id,name}] — alert routing targets
const camMeta = {};            // id -> {label, location, source, area_id, ...}
const removedCams = new Set(); // stop auto-reconnect for deleted cameras
let selectedCam = 'cam1';
let fullscreenCam = null;
const wsMap = {};
const lastSeen = {};
const frameCounts = {};
const faceMap = {};
const alertMap = {};
const matchMap = {};
const recMap = {};
const sourceMap = {};
const rtspMap = {};
const wsLastSeen = {};   // last time a WebSocket frame arrived (per cam)
const pollMap = {};      // active HTTP-poll fallback timers (per cam)

function label(cam){ return (camMeta[cam] && camMeta[cam].label) || ('Camera ' + cam.replace('cam','')); }
function addLog(msg, type='ok') {
    const box = document.getElementById('logPanel');
    const p = document.createElement('div');
    p.textContent = new Date().toLocaleTimeString() + ' - ' + msg;
    p.style.color = type === 'err' ? '#ff8a8a' : type === 'alert' ? '#fbbf24' : '#15803d';
    box.appendChild(p); p.scrollIntoView({block:'end'});
    while (box.children.length > 160) box.removeChild(box.firstChild);
}
function drawToCanvas(canvas, img) {
    const ctx = canvas.getContext('2d');
    canvas.width = img.width; canvas.height = img.height;
    ctx.drawImage(img,0,0);
}
function setSelected(cam) {
    selectedCam = cam;
    document.querySelectorAll('.camButton').forEach(b => b.classList.toggle('active', b.dataset.cam === cam));
    document.getElementById('selectedTitle').textContent = label(cam);
    updateInfoPanel(cam);
}
// camButtons are built dynamically by renderCameras(); their onclick is set inline.

function connectCam(cam) {
    if (removedCams.has(cam)) return;
    const protocol = location.protocol === 'https:' ? 'wss://' : 'ws://';
    const url = protocol + location.host + '/ws/stream/' + cam;
    const ws = new WebSocket(url);
    wsMap[cam] = ws;
    ws.onopen = () => addLog(label(cam) + ' WebSocket connected');
    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (!data.image) return;
        lastSeen[cam] = Date.now();
        wsLastSeen[cam] = Date.now();   // WS is delivering -> watchdog will stop polling
        stopPolling(cam);
        frameCounts[cam] = data.frame_count || 0;
        faceMap[cam] = data.faces || 0;
        alertMap[cam] = data.matches || 0;
        matchMap[cam] = data.match || '';
        recMap[cam] = data.recording || {};
        sourceMap[cam] = data.source || data.rtsp?.source || '';
        rtspMap[cam] = data.rtsp || {};
        // Fast path: decode JPEG off the main thread with createImageBitmap.
        try {
            const bytes = Uint8Array.from(atob(data.image), c => c.charCodeAt(0));
            createImageBitmap(new Blob([bytes], {type:'image/jpeg'})).then(bmp => {
                drawToCanvas(document.getElementById('canvas-' + cam), bmp);
                document.getElementById('nosignal-' + cam).style.display = 'none';
                if (fullscreenCam === cam) drawToCanvas(document.getElementById('fullscreenCanvas'), bmp);
                bmp.close();
            }).catch(() => {});
        } catch (e) {
            const img = new Image();
            img.onload = () => {
                drawToCanvas(document.getElementById('canvas-' + cam), img);
                document.getElementById('nosignal-' + cam).style.display = 'none';
                if (fullscreenCam === cam) drawToCanvas(document.getElementById('fullscreenCanvas'), img);
            };
            img.src = 'data:image/jpeg;base64,' + data.image;
        }
        updateTile(cam);
        if (selectedCam === cam) updateInfoPanel(cam);
        if (data.match) addLog(label(cam) + ' MATCH: ' + data.match, 'alert');
    };
    ws.onerror = () => addLog(label(cam) + ' WebSocket error', 'err');
    ws.onclose = () => { if (removedCams.has(cam)) return; addLog(label(cam) + ' disconnected. Reconnecting...', 'err'); setTimeout(() => connectCam(cam), 2000); };
}

// HTTP-polling fallback: used when the WebSocket can't deliver frames (proxy not
// upgrading the connection, wss/cert issues, container networking...). It hits the
// plain-HTTP /api/stream_frame endpoint, which works wherever frame uploads work.
function startPolling(cam) {
    if (pollMap[cam]) return;
    addLog(label(cam) + ' WebSocket not delivering — switching to HTTP polling', 'err');
    pollMap[cam] = setInterval(async () => {
        try {
            const res = await fetch('/api/stream_frame/' + cam + '?t=' + Date.now(), { cache: 'no-store' });
            if (!res.ok) return;
            const fc = parseInt(res.headers.get('X-Frame-Count') || '0', 10);
            if (!fc) return;                               // 0 frames = idle placeholder, nothing live yet
            const blob = await res.blob();
            if (!blob || blob.size < 200) return;          // skip empty / fallback placeholder
            if (fc !== frameCounts[cam]) lastSeen[cam] = Date.now();  // only "live" if advancing
            frameCounts[cam] = fc;
            matchMap[cam] = res.headers.get('X-Match') || '';
            const bmp = await createImageBitmap(blob);
            drawToCanvas(document.getElementById('canvas-' + cam), bmp);
            document.getElementById('nosignal-' + cam).style.display = 'none';
            if (fullscreenCam === cam) drawToCanvas(document.getElementById('fullscreenCanvas'), bmp);
            bmp.close();
            updateTile(cam);
            if (selectedCam === cam) updateInfoPanel(cam);
        } catch (e) { /* keep trying */ }
    }, 150);  // ~6-7 fps fallback
}
function stopPolling(cam) {
    if (pollMap[cam]) { clearInterval(pollMap[cam]); pollMap[cam] = null; addLog(label(cam) + ' WebSocket restored', 'ok'); }
}
function updateTile(cam) {
    const online = lastSeen[cam] && Date.now() - lastSeen[cam] < 3500;
    const dot = document.getElementById('dot-' + cam);
    dot.className = 'dot ' + (matchMap[cam] ? 'alert' : online ? 'online' : '');
    // Show which transport is feeding the tile: WS (preferred) vs HTTP polling fallback.
    const wsFresh = wsLastSeen[cam] && Date.now() - wsLastSeen[cam] < 3500;
    const liveTxt = wsFresh ? 'LIVE·WS' : pollMap[cam] ? 'LIVE·HTTP' : 'LIVE';
    document.getElementById('head-' + cam).textContent = matchMap[cam] ? 'ALERT' : online ? liveTxt : 'OFFLINE';
    const fc = faceMap[cam] || 0, ac = alertMap[cam] || 0;
    document.getElementById('foot-' + cam).textContent = online
        ? `Frames: ${frameCounts[cam] || 0} · Faces: ${fc}${ac ? ' · ALERTS: ' + ac : ''}`
        : 'Waiting...';
    document.getElementById('rec-' + cam).textContent = recMap[cam]?.enabled ? 'REC ON' : 'REC OFF';
    document.getElementById('nosignal-' + cam).style.display = online ? 'none' : 'flex';
}
function updateInfoPanel(cam) {
    const online = lastSeen[cam] && Date.now() - lastSeen[cam] < 3500;
    document.getElementById('selectedStatus').textContent = online ? 'LIVE' : 'OFFLINE';
    document.getElementById('infoCam').textContent = cam;
    document.getElementById('infoStatus').textContent = online ? 'online' : 'offline';
    document.getElementById('infoFrames').textContent = frameCounts[cam] || 0;
    document.getElementById('infoMatch').textContent = matchMap[cam] || 'none';
    document.getElementById('infoRec').textContent = recMap[cam]?.enabled ? 'on' : 'off';
    const srcEl = document.getElementById('infoSource');
    if (srcEl) srcEl.textContent = sourceMap[cam] || (rtspMap[cam]?.running ? 'rtsp' : 'idle');
}
async function startRecording(cam) {
    const res = await fetch('/api/recording/start/' + cam, {method:'POST'});
    recMap[cam] = await res.json();
    updateTile(cam); updateInfoPanel(cam);
    addLog(label(cam) + ' recording started');
}
async function stopRecording(cam) {
    const res = await fetch('/api/recording/stop/' + cam, {method:'POST'});
    recMap[cam] = await res.json();
    updateTile(cam); updateInfoPanel(cam);
    addLog(label(cam) + ' recording stopped');
}

async function startRtsp(cam) {
    const input = document.getElementById('rtspInput');
    const url = input.value.trim();
    if (!url) {
        addLog('Paste an RTSP URL first for ' + label(cam), 'err');
        return;
    }
    try {
        const res = await fetch('/api/rtsp/start/' + cam, {
            method: 'POST',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify({rtsp_url: url})
        });
        const data = await res.json();
        if (!res.ok || data.success === false) {
            addLog(label(cam) + ' RTSP start failed: ' + (data.detail || data.error || 'unknown'), 'err');
            return;
        }
        sourceMap[cam] = 'rtsp';
        rtspMap[cam] = data.rtsp || {};
        updateInfoPanel(cam);
        addLog(label(cam) + ' RTSP started');
    } catch (e) {
        addLog(label(cam) + ' RTSP network error: ' + e.message, 'err');
    }
}
async function stopRtsp(cam) {
    try {
        const res = await fetch('/api/rtsp/stop/' + cam, {method:'POST'});
        const data = await res.json();
        sourceMap[cam] = 'idle';
        rtspMap[cam] = data.rtsp || {};
        updateInfoPanel(cam);
        addLog(label(cam) + ' RTSP stopped');
    } catch (e) {
        addLog(label(cam) + ' RTSP stop error: ' + e.message, 'err');
    }
}
function openFullscreen(cam) {
    fullscreenCam = cam;
    document.getElementById('modalTitle').textContent = label(cam) + ' - Full Screen';
    document.getElementById('modal').classList.add('active');
    setSelected(cam);
    stopZoomView();
    loadZoomLevel(cam);   // shows the saved level; enters zoom view if level > 1
}
function closeFullscreen() {
    stopZoomView();
    fullscreenCam = null;
    document.getElementById('modal').classList.remove('active');
}

// ================= Admin PTZ zoom (server-side sharp zoom) =================
// Buttons drive the camera's persistent zoom LEVEL via the admin API; the modal then
// shows /api/zoom (cropped+enhanced from the full-res frame) instead of the live canvas.
// Setting the level needs an admin token (saved at login in localStorage.osint_token).
let zLevel = 1.0, zMode = false, zPoll = null;
function zAuthHdr(){ const t = localStorage.getItem('osint_token'); return t ? {'Authorization':'Bearer '+t} : {}; }
function zSetLevelLabel(){ const e = document.getElementById('ptzLevel'); if (e) e.textContent = zLevel.toFixed(1) + '×'; }
function zMsg(m){ const e = document.getElementById('ptzMsg'); if (e){ e.textContent = m; setTimeout(()=>{ if(e) e.textContent=''; }, 2500); } }
async function loadZoomLevel(cam){
    try {
        const d = await (await fetch('/api/camera/'+cam+'/zoom')).json();
        zLevel = (d.zoom_state && d.zoom_state.zoom) || 1.0;
        zSetLevelLabel();
        if (zLevel > 1.001) startZoomView(); else stopZoomView();
    } catch(e){}
}
function startZoomView(){
    zMode = true;
    const c = document.getElementById('fullscreenCanvas'), img = document.getElementById('zoomImg');
    if (c) c.style.display = 'none';
    if (img) img.style.display = 'block';
    if (zPoll) clearInterval(zPoll);
    // poll the server zoom (no params -> renders the admin-set level), ~5 fps
    zPoll = setInterval(()=>{ if (fullscreenCam && zMode) document.getElementById('zoomImg').src = '/api/zoom/'+fullscreenCam+'?t='+Date.now(); }, 200);
}
function stopZoomView(){
    zMode = false;
    if (zPoll){ clearInterval(zPoll); zPoll = null; }
    const c = document.getElementById('fullscreenCanvas'), img = document.getElementById('zoomImg');
    if (img){ img.style.display = 'none'; img.src = ''; }
    if (c) c.style.display = 'block';
}
async function zPost(path, body){
    const r = await fetch(path, {method:'POST', headers:Object.assign({'Content-Type':'application/json'}, zAuthHdr()), body:JSON.stringify(body)});
    if (r.status === 403){ zMsg('Sign in as admin to control zoom'); return null; }
    try { return await r.json(); } catch(e){ return null; }
}
async function zStep(d){
    if (!fullscreenCam) return;
    const j = await zPost('/api/camera/'+fullscreenCam+'/zoom/step', {dzoom:d});
    if (!j) return;
    zLevel = j.zoom_state.zoom; zSetLevelLabel();
    if (zLevel > 1.001){ if (!zMode) startZoomView(); } else { stopZoomView(); }
}
async function zPan(dx, dy){
    if (!fullscreenCam) return;
    await zPost('/api/camera/'+fullscreenCam+'/zoom/step', {dx:dx, dy:dy});
}
async function zReset(){
    if (!fullscreenCam) return;
    const j = await zPost('/api/camera/'+fullscreenCam+'/zoom', {zoom:1, cx:0.5, cy:0.5});
    if (!j) return;
    zLevel = 1.0; zSetLevelLabel(); stopZoomView();
}
function zSnap(){ if (fullscreenCam) window.open('/api/snapshot/'+fullscreenCam+'?enhance=0', '_blank'); }
// scroll wheel over the fullscreen view = zoom in/out
(function(){
    const w = document.getElementById('fsWrap');
    if (w) w.addEventListener('wheel', e => { e.preventDefault(); zStep(e.deltaY < 0 ? 0.5 : -0.5); }, {passive:false});
})();
setInterval(() => {
    cams.forEach(updateTile);
    updateInfoPanel(selectedCam);
    // Watchdog: if the WebSocket hasn't delivered a frame in 3s, fall back to polling.
    const now = Date.now();
    cams.forEach(cam => {
        const wsStale = !wsLastSeen[cam] || (now - wsLastSeen[cam] > 3000);
        if (wsStale) startPolling(cam); else stopPolling(cam);
    });
}, 1000);
// ---- Dynamic camera roster (render grid + sidebar from /api/cameras) ----
function tileHTML(c){
    const loc = c.location ? ' · ' + escA(c.location) : '';
    return `<div class="tile" data-cam="${c.id}" onclick="openFullscreen('${c.id}')">
        <button class="tileDel" title="Remove camera" onclick="event.stopPropagation();removeCamera('${c.id}')">×</button>
        <canvas id="canvas-${c.id}"></canvas>
        <div class="zoomBadge" id="zoom-${c.id}" title="Reset zoom">1.0×</div>
        <div class="nosignal" id="nosignal-${c.id}">NO SIGNAL</div>
        <div class="tileHeader"><span>${escA(c.label||c.id)}${loc}</span><span id="head-${c.id}">OFFLINE</span></div>
        <div class="tileFooter"><span id="foot-${c.id}">Waiting...</span><span id="rec-${c.id}">REC OFF</span></div>
    </div>`;
}
function camButtonHTML(c){
    return `<button class="camButton" data-cam="${c.id}" onclick="setSelected('${c.id}')"><span>${escA(c.label||c.id)}</span><span class="dot" id="dot-${c.id}"></span></button>`;
}
function areaOptions(sel){
    return '<option value="">Station-wide</option>' + areas.map(a =>
        `<option value="${escA(a.id)}"${a.id===sel?' selected':''}>${escA(a.name)}</option>`).join('');
}
function fillAddAreaSelect(){
    const el = document.getElementById('acArea');
    if (el) el.innerHTML = '<option value="">— Station-wide (all officers) —</option>' +
        areas.map(a => `<option value="${escA(a.id)}">${escA(a.name)}</option>`).join('');
}
async function setCamArea(cam, area){
    try {
        const d = await (await fetch('/api/cameras/' + cam + '/area', {method:'POST',
            headers:{'Content-Type':'application/json'}, body:JSON.stringify({area_id:area})})).json();
        if (d.areas) areas = d.areas;
        renderCameras(d.cameras || []);
        const an = area ? ((areas.find(a=>a.id===area)||{}).name || area) : 'station-wide (all officers)';
        addLog('🎯 ' + label(cam) + ' alerts now go to ' + an);
    } catch (e) { addLog('Set area failed: ' + e.message, 'err'); }
}
function renderCameras(list){
    list = list || [];
    cams = list.map(c => c.id);
    list.forEach(c => { camMeta[c.id] = c; });
    document.getElementById('grid').innerHTML = list.map(tileHTML).join('') || '<div style="color:#64748b;margin:auto">No cameras. Click ＋ Add Camera.</div>';
    document.getElementById('camButtons').innerHTML = list.map(camButtonHTML).join('');
    const cols = Math.max(1, Math.ceil(Math.sqrt(list.length || 1)));
    const grid = document.getElementById('grid');
    grid.style.gridTemplateColumns = `repeat(${cols}, minmax(0,1fr))`;
    grid.style.gridTemplateRows = 'unset';
    grid.style.gridAutoRows = '1fr';
    const links = list.map(c => `<div class="kv" style="gap:6px;flex-wrap:wrap"><span>${escA(c.label||c.id)}</span>
        <select class="camArea" title="Officers notified on a watchlist hit" onclick="event.stopPropagation()" onchange="setCamArea('${c.id}', this.value)">${areaOptions(c.area_id)}</select>
        <a style="color:#0a2a5e" href="/camera/source/${c.id}">source</a></div>`).join('');
    const sl = document.getElementById('sourceLinks'); if (sl) sl.innerHTML = links || '—';
    fillAddAreaSelect();
    if (!cams.includes(selectedCam) && cams.length) selectedCam = cams[0];
    if (cams.length) setSelected(selectedCam);
}
function connectNew(){ cams.forEach(c => { removedCams.delete(c); if (!wsMap[c]) connectCam(c); }); }
async function initCameras(){
    try {
        const d = await (await fetch('/api/cameras')).json();
        areas = d.areas || [];
        renderCameras(d.cameras || []);
        connectNew();
    } catch (e) { addLog('Failed to load cameras: ' + e.message, 'err'); }
}
async function removeCamera(cam){
    if (!confirm('Remove ' + label(cam) + '?')) return;
    removedCams.add(cam);
    try { if (wsMap[cam]) wsMap[cam].close(); } catch (e) {}
    delete wsMap[cam]; stopPolling(cam);
    try {
        const d = await (await fetch('/api/cameras/' + cam, {method:'DELETE'})).json();
        renderCameras(d.cameras || []); connectNew();
        addLog(label(cam) + ' removed');
    } catch (e) { addLog('Remove failed: ' + e.message, 'err'); }
}
// ---- Add-camera modal ----
function openAddCamera(){ document.getElementById('addModal').classList.add('active'); acToggle(); }
function closeAddCamera(){ document.getElementById('addModal').classList.remove('active'); }
function acToggle(){
    const src = document.getElementById('acSource').value;
    document.getElementById('acUrlWrap').style.display = src === 'rtsp' ? 'block' : 'none';
    const hint = document.getElementById('acHint');
    if (src === 'rtmp') hint.textContent = 'After adding, push to ' + (window._rtmpBase || 'rtmp://<server>:1935') + '/<id> from OBS/Larix.';
    else if (src === 'browser') hint.textContent = 'After adding, open the camera source link in the sidebar on a phone to stream its camera.';
    else hint.textContent = 'Paste one RTSP URL, or several (one per line) to bulk-add.';
}
async function postCam(body){
    const r = await fetch('/api/cameras', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    if (!r.ok) { const e = await r.json().catch(()=>({})); throw new Error(e.detail || 'error'); }
    return r.json();
}
async function submitAddCamera(){
    const lbl = document.getElementById('acLabel').value.trim();
    const loc = document.getElementById('acLocation').value.trim();
    const src = document.getElementById('acSource').value;
    const area = document.getElementById('acArea').value;
    try {
        let d;
        if (src === 'rtsp') {
            const urls = document.getElementById('acUrl').value.split(/\\n+/).map(s=>s.trim()).filter(Boolean);
            if (!urls.length) { alert('Enter at least one RTSP URL'); return; }
            if (urls.length > 1)
                d = await (await fetch('/api/cameras/bulk', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({rtsp_urls:urls, location:loc})})).json();
            else
                d = await postCam({label:lbl, location:loc, source_type:'rtsp', source_url:urls[0], area_id:area});
        } else {
            d = await postCam({label:lbl, location:loc, source_type:src, area_id:area});
        }
        if (d.areas) areas = d.areas;
        renderCameras(d.cameras || []); connectNew(); closeAddCamera();
        document.getElementById('acLabel').value = ''; document.getElementById('acLocation').value = ''; document.getElementById('acUrl').value = '';
        addLog('Camera added');
    } catch (e) { alert('Add failed: ' + e.message); }
}
initCameras();
addLog('Dashboard ready. Add cameras with ＋ Add Camera, then feed them via RTSP/RTMP/phone.');

// ---- Suspect / Missing alert feed ----
function escA(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function initialsA(n){return (n||'?').split(' ').filter(Boolean).slice(0,2).map(x=>x[0]).join('').toUpperCase();}
function alertCard(a){
    const missing = (a.status||'').toLowerCase()==='missing';
    const cls = missing?'missing':'';
    const name = a.name || a.label || 'Unknown Subject';
    const photo = a.has_photo
        ? `<div class="alert-photo"><img src="/image/${encodeURIComponent(a.person_id)}" onerror="this.parentNode.textContent='${initialsA(name)}'"></div>`
        : `<div class="alert-photo">${initialsA(name)}</div>`;
    const q = encodeURIComponent(a.person_id || name);
    return `<div class="alert-item ${cls}">${photo}<div class="alert-body">
        <span class="alert-badge ${cls}">${missing?'MISSING':'WANTED'}</span>
        <div class="alert-name">${escA(name)}</div>
        <div class="alert-kv">ID <b>${escA(a.person_id||'N/A')}</b>${a.phone?(' · '+escA(a.phone)):''}</div>
        ${a.dob?`<div class="alert-kv">DOB (BS): <b>${escA(a.dob)}</b></div>`:''}
        ${a.citizenship_no?`<div class="alert-kv">Citizenship: <b>${escA(a.citizenship_no)}</b></div>`:''}
        ${a.district?`<div class="alert-kv">District: <b>${escA(a.district)}</b></div>`:''}
        <div class="alert-loc"><i class="fas fa-location-dot"></i> Spotted at ${escA(a.location)} (${escA((a.camera_id||'').toUpperCase())})</div>
        <div class="alert-kv"><i class="fas fa-clock"></i> ${escA(a.time_str)} · ${Math.round((a.similarity||0)*100)}% match</div>
        <div class="alert-actions"><a href="/?q=${q}" target="_blank">Full profile</a><a href="/graph?q=${q}" target="_blank">Graph</a></div>
    </div></div>`;
}
let lastAlertKey='';
async function pollAlerts(){
    try{
        const r=await fetch('/api/alerts?limit=25'); const d=await r.json();
        document.getElementById('alertCount').textContent=d.count||0;
        const list=document.getElementById('alertsList');
        if(!d.alerts || !d.alerts.length){ list.innerHTML='<div class="noAlerts">No watchlist detections yet. Wanted / Missing subjects appear here the moment a camera spots them.</div>'; return; }
        const key=d.alerts[0].ts+'_'+d.alerts[0].person_id;
        if(key!==lastAlertKey){ // new top alert -> log it
            lastAlertKey=key;
            addLog('🚨 '+(d.alerts[0].status||'').toUpperCase()+' '+(d.alerts[0].name||d.alerts[0].label)+' @ '+d.alerts[0].location, 'alert');
        }
        list.innerHTML=d.alerts.map(alertCard).join('');
    }catch(e){}
}
setInterval(pollAlerts, 2000); pollAlerts();

async function loadRtmp(){
    try{
        const d=await (await fetch('/api/rtmp/info')).json();
        window._rtmpBase = d.push_base || window._rtmpBase;
        const dot=document.getElementById('rtmpDot');
        if(dot) dot.className='dot '+(d.running?'online':'');
        const el=document.getElementById('rtmpUrls');
        if(el) el.innerHTML=(d.examples||[]).map(u=>'• '+u).join('<br>')+ (d.active&&d.active.length?('<br><span style="color:#15803d">▶ live: '+d.active.map(a=>a.name).join(', ')+'</span>'):'');
    }catch(e){}
}
setInterval(loadRtmp, 5000); loadRtmp();
</script>
</body>
</html>
    """


# ==================== RELATIONSHIP GRAPH PAGE ====================
@router.get("/graph", response_class=HTMLResponse)
async def relationship_graph_page():
    return HTMLResponse("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Relationship Graph – Nepal Police OSINT</title>
    <script src="https://unpkg.com/cytoscape@3.28.1/dist/cytoscape.min.js"></script>
    <style>
        * { box-sizing: border-box; }
        body { margin: 0; background: var(--np-bg); color: var(--np-text); font-family: 'Inter', sans-serif; overflow: hidden; }
        """ + NAV_CSS + """
        .graph-shell { display: grid; grid-template-columns: 1fr 380px; height: calc(100vh - 64px); }
        #cy { width: 100%; height: 100%; background: radial-gradient(circle at center, #ffffff 0, #f8fafc 100%); }
        .panel { background: white; border-left: 1px solid var(--np-line); padding: 24px; overflow-y: auto; box-shadow: -4px 0 15px rgba(0,0,0,0.02); }
        .searchBox { 
            position: absolute; top: 80px; left: 24px; z-index: 50; background: white; 
            border: 1px solid var(--np-line); border-radius: 14px; padding: 12px; 
            display: flex; gap: 8px; box-shadow: var(--np-shadow);
        }
        .searchBox input { 
            width: 320px; max-width: 45vw; background: #f8fafc; border: 1px solid var(--np-line); 
            color: var(--np-navy); border-radius: 10px; padding: 12px; outline: none; font-weight: 600;
        }
        .searchBox input:focus { border-color: var(--np-navy); background: white; }
        .searchBox button, .panel button { 
            border: none; background: var(--np-navy); color: #fff; padding: 12px 16px; 
            border-radius: 10px; cursor: pointer; font-weight: 700; font-family: inherit; font-size: 0.85rem;
            transition: all 0.15s;
        }
        .searchBox button:hover, .panel button:hover { background: #123e86; transform: translateY(-1px); }
        
        .title { font-size: 1.2rem; font-weight: 800; color: var(--np-navy); margin-bottom: 8px; letter-spacing: -0.5px; }
        .sub { color: var(--np-muted); font-size: 0.85rem; line-height: 1.5; margin-bottom: 20px; font-weight: 500; }
        .detail { background: #f8fafc; border: 1px solid var(--np-line); border-radius: 12px; padding: 14px; margin-bottom: 12px; font-size: 0.85rem; overflow-wrap: anywhere; }
        .detail b { color: var(--np-navy); font-weight: 700; display: block; margin-bottom: 4px; font-size: 0.75rem; text-transform: uppercase; }
        
        .legend { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 24px; }
        .legendItem { 
            display: flex; gap: 8px; align-items: center; background: white; border: 1px solid var(--np-line); 
            border-radius: 10px; padding: 10px; font-size: 0.75rem; font-weight: 700; color: var(--np-navy);
        }
        .swatch { width: 12px; height: 12px; border-radius: 4px; display: inline-block; }
        
        .stats { display: flex; gap: 10px; margin-bottom: 20px; }
        .stat { flex: 1; text-align: center; background: #f8fafc; border: 1px solid var(--np-line); border-radius: 12px; padding: 12px; }
        .stat b { display: block; color: var(--np-navy); font-size: 1.4rem; font-weight: 800; }
        .stat span { font-size: 0.7rem; color: var(--np-muted); font-weight: 700; text-transform: uppercase; }
        
        .empty { color: var(--np-muted); text-align: center; margin-top: 60px; font-weight: 500; }
        @media(max-width:900px){ body{overflow:auto}.graph-shell{grid-template-columns:1fr;height:auto}.panel{border-left:0}.searchBox{position:static;margin:20px;padding:16px;}.searchBox input{max-width:none;width:100%;}#cy{height:70vh}.nav{position:relative} }
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/graph"]')?.classList.add('active');</script>
    <div class="searchBox">
        <input id="queryInput" placeholder="Phone / ID / name / username / domain">
        <button onclick="loadGraph()">Build Graph</button>
        <button onclick="fitGraph()">Fit</button>
    </div>
    <div class="graph-shell">
        <div id="cy"><div class="empty">Enter a phone, ID, name, username, or domain to build graph.</div></div>
        <aside class="panel" id="sidePanel">
            <div class="title">Relationship Details</div>
            <div class="sub">Click any node to inspect the linked evidence. This graph connects registry, Telegram cache, leak database, and live CCTV match signals when available.</div>
            <div class="legend">
                <div class="legendItem"><span class="swatch" style="background:#0a2a5e"></span>Subject</div>
                <div class="legendItem"><span class="swatch" style="background:#123e86"></span>Person</div>
                <div class="legendItem"><span class="swatch" style="background:#16a34a"></span>Phone</div>
                <div class="legendItem"><span class="swatch" style="background:#7c3aed"></span>National ID</div>
                <div class="legendItem"><span class="swatch" style="background:#0891b2"></span>Telegram</div>
                <div class="legendItem"><span class="swatch" style="background:#ea580c"></span>Domain</div>
                <div class="legendItem"><span class="swatch" style="background:#dc2626"></span>Leak</div>
                <div class="legendItem"><span class="swatch" style="background:#b91c1c"></span>Camera</div>
            </div>
            <div class="detail">No node selected.</div>
        </aside>
    </div>
<script>
let cy = null;

function colorFor(type) {
    const colors = {
        query: '#0a2a5e', person: '#123e86', phone: '#16a34a', national_id: '#7c3aed',
        citizenship: '#9333ea', dob: '#64748b', telegram: '#0891b2', telegram_id: '#0e7490',
        domain: '#ea580c', leak_user: '#dc2626', camera: '#b91c1c', case: '#ca8a04', recording: '#475569'
    };
    return colors[type] || '#64748b';
}

function shapeFor(type) {
    if (type === 'person') return 'ellipse';
    if (type === 'telegram') return 'hexagon';
    if (type === 'leak_user') return 'diamond';
    if (type === 'camera') return 'vee';
    if (type === 'query') return 'star';
    return 'round-rectangle';
}

function safeText(value) {
    if (value === null || value === undefined || value === '') return 'N/A';
    return String(value).replace(/[&<>]/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[m]));
}

function showDetails(data) {
    const panel = document.getElementById('sidePanel');
    let html = `<div class="title">${safeText(data.label || data.id)}</div>`;
    html += `<div class="stats"><div class="stat"><b>${safeText(data.type || 'node')}</b><span>Type</span></div></div>`;
    html += `<div class="detail"><b>ID:</b><br>${safeText(data.id)}</div>`;
    const details = data.details || {};
    for (const [key, value] of Object.entries(details)) {
        html += `<div class="detail"><b>${safeText(key)}:</b><br>${safeText(value)}</div>`;
    }
    html += `<button onclick="copyNode('${String(data.id).replace(/'/g, "\\'")}')">Copy Node ID</button>`;
    panel.innerHTML = html;
}

function copyNode(text) {
    navigator.clipboard?.writeText(text);
}

function fitGraph() {
    if (cy) cy.fit(undefined, 45);
}

async function loadGraph() {
    const params = new URLSearchParams(window.location.search);
    const qFromUrl = params.get('q') || '';
    const q = (document.getElementById('queryInput').value.trim() || qFromUrl).trim();
    if (!q) { alert('Enter phone, ID, name, username, or domain'); return; }
    document.getElementById('queryInput').value = q;

    const cyDiv = document.getElementById('cy');
    cyDiv.innerHTML = '<div class="empty">Building relationship graph...</div>';

    const res = await fetch(`/api/relationship-graph?q=${encodeURIComponent(q)}`);
    const graph = await res.json();
    if (!graph.success) { alert(graph.error || 'Graph failed'); return; }

    const elements = [];
    graph.nodes.forEach(n => elements.push({ data: { id:n.id, label:n.label, type:n.type, details:n.details || {} } }));
    graph.edges.forEach(e => elements.push({ data: { id:e.id || `${e.source}->${e.target}`, source:e.source, target:e.target, label:e.label || '' } }));

    cyDiv.innerHTML = '';
    if (cy) cy.destroy();
    cy = cytoscape({
        container: cyDiv,
        elements,
        style: [
            { selector:'node', style:{
                'label':'data(label)', 'background-color': ele => colorFor(ele.data('type')),
                'shape': ele => shapeFor(ele.data('type')), 'width':'label', 'height':'label',
                'padding':'13px', 'color':'#ffffff', 'font-size':'11px', 'font-weight':700,
                'text-valign':'center', 'text-halign':'center',
                'border-width':2.5, 'border-color':'#ffffff',
                'text-outline-color':'#0a1f3d', 'text-outline-width':2.4,
                'text-max-width':'130px', 'text-wrap':'ellipsis'
            }},
            { selector:'edge', style:{
                'label':'data(label)', 'font-size':'9px', 'font-weight':600, 'color':'#334155',
                'text-background-color':'#ffffff', 'text-background-opacity':0.9, 'text-background-padding':3, 'text-background-shape':'roundrectangle',
                'width':2, 'line-color':'#aab8cc', 'target-arrow-shape':'triangle', 'target-arrow-color':'#aab8cc',
                'curve-style':'bezier', 'opacity':0.95, 'arrow-scale':1.1
            }},
            { selector:'node:selected', style:{ 'border-color':'#c8102e', 'border-width':5 } }
        ],
        layout: { name:'cose', idealEdgeLength:135, nodeOverlap:35, refresh:20, fit:true, padding:55, randomize:true, componentSpacing:110, nodeRepulsion:520000, edgeElasticity:110, gravity:75, numIter:1200 }
    });
    cy.on('tap', 'node', evt => showDetails(evt.target.data()));

    document.getElementById('sidePanel').innerHTML = `<div class="title">Graph Summary</div><div class="stats"><div class="stat"><b>${graph.stats?.nodes || graph.nodes.length}</b><span>Nodes</span></div><div class="stat"><b>${graph.stats?.edges || graph.edges.length}</b><span>Edges</span></div></div><div class="detail"><b>Query:</b><br>${safeText(q)}</div><div class="detail">Click a node to see full details.</div>`;
}

document.getElementById('queryInput').addEventListener('keypress', e => { if (e.key === 'Enter') loadGraph(); });
window.addEventListener('load', () => {
    const q = new URLSearchParams(window.location.search).get('q');
    if (q) { document.getElementById('queryInput').value = q; loadGraph(); }
});
</script>
</body>
</html>
    """)

@router.get("/telegram", response_class=HTMLResponse)
async def telegram_page():
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Telegram Intelligence – Nepal Police</title>
        <link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,300;400;500;600;700&display=swap" rel="stylesheet">
        <style>
            * { margin: 0; padding: 0; box-sizing: border-box; }
            body { font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); }
            """ + NAV_CSS + """
            .main { display: flex; align-items: center; justify-content: center; padding: 40px 24px; min-height: calc(100vh - 64px); }
            .container {
                width: 100%; max-width: 880px; background: white; border: 1px solid var(--np-line); border-radius: var(--np-radius);
                padding: 48px; box-shadow: var(--np-shadow);
            }
            .title { font-size: 2rem; font-weight: 800; color: var(--np-navy); margin-bottom: 8px; letter-spacing: -1px; }
            .subtitle { color: var(--np-muted); font-size: 1rem; font-weight: 500; margin-bottom: 32px; }
            .tabs { display: flex; gap: 10px; margin-bottom: 32px; background: #f1f5f9; border-radius: 14px; padding: 6px; }
            .tab {
                flex: 1; background: transparent; border: none; padding: 12px 20px;
                border-radius: 10px; color: var(--np-muted); font-weight: 700; font-size: 0.9rem;
                cursor: pointer; transition: all 0.2s; text-align: center; text-transform: uppercase; letter-spacing: 0.5px;
            }
            .tab.active { background: white; color: var(--np-navy); box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
            .tab:hover:not(.active) { color: var(--np-navy); }
            .search-box { display: flex; gap: 12px; margin-bottom: 32px; }
            .search-input {
                flex: 1; padding: 16px 20px; background: #f8fafc; border: 1px solid var(--np-line);
                border-radius: 12px; color: var(--np-text); font-size: 1rem; outline: none;
                transition: all 0.2s; font-family: inherit; font-weight: 600;
            }
            .search-input:focus { border-color: var(--np-navy); background: white; box-shadow: 0 0 0 3px rgba(10, 42, 94, 0.1); }
            .search-btn {
                background: var(--np-navy); border: none; padding: 16px 32px; border-radius: 12px; color: white;
                font-weight: 800; font-size: 0.95rem; cursor: pointer; transition: all 0.15s; text-transform: uppercase; letter-spacing: 1px;
            }
            .search-btn:hover { background: #123e86; transform: translateY(-1px); box-shadow: 0 4px 12px rgba(10, 42, 94, 0.2); }
            .results-area { min-height: 80px; }
            .result-item {
                background: white; border: 1px solid var(--np-line); border-radius: 16px; padding: 24px; margin-bottom: 16px;
                border-left: 4px solid #229ed9; transition: all 0.2s; box-shadow: 0 1px 2px rgba(0,0,0,0.05);
            }
            .result-item:hover { transform: translateY(-2px); box-shadow: 0 8px 15px -3px rgba(0,0,0,0.1); border-color: #229ed9; }
            .result-row { display: flex; justify-content: space-between; margin-bottom: 8px; font-size: 0.95rem; }
            .result-label { color: var(--np-muted); font-weight: 700; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.5px; }
            .result-value { color: var(--np-navy); font-weight: 700; text-align: right; }
            .no-results { text-align: center; padding: 60px; color: var(--np-muted); font-size: 1rem; background: #f8fafc; border-radius: 16px; border: 1px dashed var(--np-line); font-weight: 500; }
            @media (max-width: 640px) { .container { padding: 32px 20px; } .search-box { flex-direction: column; } .search-btn { width: 100%; } }
        </style>
    </head>
    <body>
        """ + NAV_BAR + """
        <script>document.querySelector('.nav-link[href="/telegram"]').classList.add('active');</script>
        <div class="main">
            <div class="container">
                <div class="title">Telegram Intelligence</div>
                <div class="subtitle">Search local cache for usernames, phones, and user IDs.</div>

                <div class="tabs">
                    <button class="tab active" data-type="username">Username</button>
                    <button class="tab" data-type="phone">Phone Number</button>
                    <button class="tab" data-type="user_id">User ID</button>
                </div>

                <div class="search-box">
                    <input type="text" class="search-input" id="query" placeholder="Enter username" autofocus>
                    <button class="search-btn" onclick="doSearch()">Search</button>
                </div>

                <div class="results-area" id="results"></div>
            </div>
        </div>

        <script>
            let currentType = 'username';
            const tabs = document.querySelectorAll('.tab');
            tabs.forEach(tab => {
                tab.addEventListener('click', () => {
                    tabs.forEach(t => t.classList.remove('active'));
                    tab.classList.add('active');
                    currentType = tab.dataset.type;
                    const input = document.getElementById('query');
                    input.placeholder = `Enter ${currentType === 'phone' ? 'phone number' : currentType === 'user_id' ? 'user ID' : 'username'}`;
                    input.value = '';
                    document.getElementById('results').innerHTML = '';
                });
            });

            document.getElementById('query').addEventListener('keyup', (e) => {
                if (e.key === 'Enter') doSearch();
            });

            async function doSearch() {
                const q = document.getElementById('query').value.trim();
                if (!q) return;

                const res = await fetch(`/api/telegram/search?q=${encodeURIComponent(q)}&type=${currentType}`);
                const data = await res.json();
                const container = document.getElementById('results');

                if (data.results.length === 0) {
                    container.innerHTML = '<div class="no-results">No records match this query</div>';
                    return;
                }

                let html = '';
                data.results.forEach(r => {
                    html += `
                    <div class="result-item">
                        <div class="result-row"><span class="result-label">Username</span><span class="result-value">${r.username}</span></div>
                        <div class="result-row"><span class="result-label">User ID</span><span class="result-value">${r.user_id || '—'}</span></div>
                        <div class="result-row"><span class="result-label">Phone</span><span class="result-value">${r.phone || '—'}</span></div>
                        <div class="result-row"><span class="result-label">Name</span><span class="result-value">${r.name || '—'}</span></div>
                        <div class="result-row"><span class="result-label">Carrier</span><span class="result-value">${r.carrier || '—'}</span></div>
                        <div class="result-row"><span class="result-label">Country</span><span class="result-value">${r.country || '—'}</span></div>
                        <div class="result-row"><span class="result-label">Format</span><span class="result-value">${r.format || '—'}</span></div>
                    </div>`;
                });
                container.innerHTML = html;
            }
        </script>
    </body>
    </html>
    """

# ==================== INTELLIGENCE AGENT PAGE (with case-type dropdown) ====================
@router.get("/agent", response_class=HTMLResponse)
async def agent_page():
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Intelligence Agent – Nepal Police</title>
        <link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { margin: 0; font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); display: flex; flex-direction: column; height: 100vh; overflow: hidden; }
        """ + NAV_CSS + """
        .container { max-width: 1000px; margin: 0 auto; flex: 1; display: flex; flex-direction: column; min-height: 0; width: 100%; padding: 20px; }
        
        .chat-box { 
            background: white; border: 1px solid var(--np-line); flex: 1; display: flex; 
            flex-direction: column; position: relative; overflow: hidden; border-radius: var(--np-radius);
            box-shadow: var(--np-shadow);
        }
        .messages { flex: 1; overflow-y: auto; padding: 24px; display: flex; flex-direction: column; gap: 20px; background: #f8fafc; }
        .message { display: flex; gap: 16px; max-width: 85%; }
        .message.user { align-self: flex-end; flex-direction: row-reverse; }
        .message.agent { align-self: flex-start; }
        .message img { width: 40px; height: 40px; border-radius: 50%; border: 1px solid var(--np-line); background: white; flex-shrink: 0; }
        
        .bubble { 
            padding: 16px 20px; font-size: 0.95rem; line-height: 1.6;
            border-radius: 18px; position: relative; box-shadow: 0 1px 2px rgba(0,0,0,0.05);
        }
        .user .bubble { background: var(--np-navy); color: white; border-bottom-right-radius: 4px; }
        .agent .bubble { background: white; color: var(--np-text); border: 1px solid var(--np-line); border-bottom-left-radius: 4px; }
        
        .input-area { 
            padding: 24px; border-top: 1px solid var(--np-line); background: white; 
            display: flex; gap: 12px; align-items: center;
        }
        input[type="text"] { 
            flex: 1; padding: 14px 20px; background: #f1f5f9; border: 1px solid var(--np-line); 
            color: var(--np-text); border-radius: 12px; font-size: 1rem; outline: none; transition: 0.15s;
            font-family: inherit; font-weight: 500;
        }
        input:focus { border-color: var(--np-navy); background: white; box-shadow: 0 0 0 3px rgba(10, 42, 94, 0.1); }
        
        button { 
            padding: 14px 28px; border: none; background: var(--np-navy); 
            color: white; font-weight: 800; text-transform: uppercase; letter-spacing: 1px;
            cursor: pointer; transition: 0.15s; border-radius: 12px; font-family: inherit; font-size: 0.9rem;
        }
        button:hover { background: #123e86; transform: translateY(-1px); box-shadow: 0 4px 12px rgba(10, 42, 94, 0.2); }
        .report-btn { background: #16a34a; }
        .report-btn:hover { background: #15803d; }
        
        .controls { display: flex; gap: 20px; margin: 12px 0; align-items: center; justify-content: center; flex-wrap: wrap; }
        .toggle { display: flex; background: #f1f5f9; border-radius: 10px; padding: 4px; border: 1px solid var(--np-line); }
        .toggle-option { 
            padding: 8px 16px; font-size: 0.75rem; font-weight: 800;
            text-transform: uppercase; cursor: pointer; border: none; background: transparent; color: var(--np-muted);
            display: flex; align-items: center; gap: 6px; border-radius: 8px; transition: 0.15s;
        }
        .toggle-option.active { background: white; color: var(--np-navy); box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
        
        .case-type { display: flex; align-items: center; gap: 10px; font-size: 0.75rem; color: var(--np-muted); text-transform: uppercase; font-weight: 800; }
        .case-type select { background: white; border: 1px solid var(--np-line); color: var(--np-navy); padding: 8px 12px; border-radius: 8px; font-family: inherit; font-weight: 700; margin: 0; width: auto; }
        
        table { width: 100%; border-collapse: collapse; margin-top: 12px; background: white; border-radius: 8px; overflow: hidden; border: 1px solid var(--np-line); }
        th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid #f1f5f9; font-size: 0.85rem; }
        th { background: #f8fafc; color: var(--np-navy); font-weight: 800; text-transform: uppercase; font-size: 0.7rem; }
        
        .summary { background: #f0f9ff; border-left: 4px solid #0ea5e9; margin-top: 12px; padding: 12px 16px; border-radius: 0 12px 12px 0; font-size: 0.9rem; color: #0369a1; font-weight: 500; }
    </style>
            }
            .brief {
                background: linear-gradient(135deg,#eff6ff,#f5f3ff);
                border: 1px solid #dbe4f5;
                border-left: 4px solid #0a2a5e;
                margin-top: 8px;
                padding: 12px 14px;
                border-radius: 0 14px 14px 0;
                font-size: 0.93rem;
                line-height: 1.5;
                color: #1e293b;
            }
            .brief .brief-head {
                display:flex; align-items:center; gap:7px;
                font-weight:700; color:#0a2a5e; margin-bottom:6px; font-size:0.85rem;
                text-transform:uppercase; letter-spacing:.4px;
            }
            /* ---------- POLICE SUBJECT DOSSIER ---------- */
            .dossier{ width:100%; max-width:560px; background:#fff; border:1px solid #d8e0ec;
                border-radius:16px; overflow:hidden; box-shadow:0 12px 34px rgba(10,42,94,.14); margin-top:6px; }
            .d-head{ display:flex; gap:14px; align-items:center; padding:16px 18px;
                background:linear-gradient(135deg,#0a2a5e,#123e86); color:#fff; border-bottom:3px solid #c8102e; }
            .d-head.wanted{ background:linear-gradient(135deg,#7f1d1d,#c8102e); }
            .d-head.missing{ background:linear-gradient(135deg,#b45309,#f59e0b); }
            .d-photo{ position:relative; width:66px; height:66px; border-radius:13px; overflow:hidden;
                flex-shrink:0; border:2px solid rgba(255,255,255,.28); }
            .d-photo img{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }
            .d-photo-ini{ position:absolute; inset:0; display:flex; align-items:center; justify-content:center;
                font-weight:800; font-size:1.55rem; color:#fff; background:#06183a; }
            .d-idblock{ min-width:0; flex:1; }
            .d-name{ font-size:1.32rem; font-weight:800; line-height:1.18; }
            .d-nid{ font-family:'SFMono-Regular',Consolas,monospace; font-size:.76rem; opacity:.88;
                margin-top:3px; letter-spacing:.6px; }
            .d-badges{ display:flex; gap:6px; flex-wrap:wrap; margin-top:9px; }
            .d-badge{ font-size:.6rem; font-weight:800; text-transform:uppercase; letter-spacing:.6px;
                padding:3px 9px; border-radius:20px; }
            .d-badge.verified{ background:rgba(255,255,255,.16); color:#eafff0; border:1px solid rgba(255,255,255,.4); }
            .d-badge.wanted{ background:#fff; color:#c8102e; }
            .d-badge.missing{ background:#fff; color:#b45309; }
            .d-grid{ display:grid; grid-template-columns:1fr 1fr; gap:1px; background:#eef2f7; }
            .d-field{ background:#fff; padding:10px 14px; }
            .d-k{ font-size:.58rem; text-transform:uppercase; letter-spacing:.7px; color:#8190a5; font-weight:800; }
            .d-v{ font-size:.95rem; color:#0f172a; font-weight:600; margin-top:2px; word-break:break-word; }
            .d-breach{ padding:11px 16px; font-size:.84rem; font-weight:700; display:flex; align-items:center; gap:8px; }
            .d-breach.exposed{ background:#fef2f2; color:#b91c1c; border-top:1px solid #fecaca; }
            .d-breach.clear{ background:#ecfdf5; color:#15803d; border-top:1px solid #bbf7d0; }
            .d-note{ padding:8px 16px; font-size:.77rem; color:#b45309; background:#fffbeb; border-top:1px solid #fde68a; }
            .d-actions{ display:flex; gap:10px; padding:14px 16px; border-top:1px solid #eef2f7; }
            .d-btn{ flex:1; text-align:center; padding:11px; border-radius:11px; background:#eef2f8;
                color:#0a2a5e; font-weight:700; font-size:.85rem; text-decoration:none; transition:.15s; }
            .d-btn.primary{ background:#0a2a5e; color:#fff; }
            .d-btn:hover{ filter:brightness(1.06); }
            .d-btn:active{ transform:scale(.98); }
            .d-phone{ padding:10px 16px; font-size:.84rem; background:#f0f9ff; color:#0c4a6e;
                border-top:1px solid #e0f2fe; display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
            .d-phone .d-phone-lbl{ font-size:.58rem; font-weight:800; letter-spacing:.6px; color:#0369a1;
                background:#e0f2fe; padding:2px 7px; border-radius:6px; }
            /* ---------- MR.HOLMES SOCIAL FOOTPRINT ---------- */
            .osint-card{ width:100%; max-width:560px; background:#fff; border:1px solid #d8e0ec;
                border-radius:14px; overflow:hidden; box-shadow:0 6px 18px rgba(10,42,94,.08); margin-top:6px; }
            .osint-head{ background:linear-gradient(135deg,#0a2a5e,#1e3a8a); color:#fff; padding:11px 15px;
                display:flex; flex-direction:column; gap:2px; border-bottom:3px solid #c8102e; }
            .osint-head>span:first-child{ font-weight:800; font-size:.9rem; letter-spacing:.3px; }
            .osint-head .osint-sub{ font-size:.72rem; opacity:.85; font-family:monospace; }
            .osint-grid{ display:grid; grid-template-columns:1fr 1fr; gap:1px; background:#eef2f7; }
            .osint-hit{ background:#fff; padding:10px 13px; text-decoration:none; display:flex; flex-direction:column;
                gap:1px; transition:.12s; }
            .osint-hit:hover{ background:#f0f7ff; }
            .osint-site{ font-weight:700; color:#0a2a5e; font-size:.86rem; }
            .osint-url{ font-size:.7rem; color:#64748b; font-family:monospace; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
            .osint-empty{ padding:16px; text-align:center; color:#64748b; font-size:.86rem; }
            .logbody{ padding:8px 10px; display:flex; flex-direction:column; gap:6px; max-height:340px; overflow:auto; }
            .logrow{ display:flex; flex-wrap:wrap; gap:6px; align-items:center; padding:6px; border-radius:8px; }
            .logrow:hover{ background:#f6f9fd; }
            .logsrc{ font-size:.6rem; color:#94a3b8; font-family:monospace; }
            .logchip{ font-size:.78rem; font-family:'SFMono-Regular',Consolas,monospace; background:#eef2f8; border:1px solid #dbe4f0; border-radius:7px; padding:4px 9px; cursor:pointer; color:#0f172a; word-break:break-all; transition:.12s; }
            .logchip b{ font-size:.58rem; text-transform:uppercase; letter-spacing:.4px; color:#0e7490; margin-right:5px; }
            .logchip:hover{ border-color:#0e7490; }
            .web-dorks{ display:flex; flex-wrap:wrap; gap:7px; padding:12px 14px; border-top:1px solid #eef2f7; background:#fafbfd; }
            .web-dork{ font-size:.78rem; font-weight:700; color:#0a2a5e; background:#eef2f8; border:1px solid #d8e0ec; padding:7px 12px; border-radius:9px; text-decoration:none; transition:.12s; }
            .web-dork:hover{ background:#0a2a5e; color:#fff; }
            /* ---------- RESULT CARDS (leaks / telegram) ---------- */
            .result-card{ width:100%; max-width:560px; background:#fff; border:1px solid #d8e0ec;
                border-radius:14px; overflow:hidden; box-shadow:0 6px 18px rgba(10,42,94,.08); margin-top:6px; }
            .result-card .rc-head{ background:#0a2a5e; color:#fff; padding:9px 14px; font-weight:700;
                font-size:.78rem; text-transform:uppercase; letter-spacing:.6px; display:flex; justify-content:space-between; }
            .result-card .rc-head .rc-count{ opacity:.8; font-weight:600; }
            .result-card table{ margin:0; }
            .result-card th{ background:#f1f5fa; color:#64748b; font-size:.62rem; text-transform:uppercase; letter-spacing:.4px; }
            .result-card th, .result-card td{ padding:8px 12px; }
            .result-card tr:nth-child(even) td{ background:#fafbfd; }
            .typing { color: #94a3b8; font-style: italic; margin-left: 10px; }
            .thinking .bubble { color:#64748b; font-style:italic; display:flex; align-items:center; gap:8px; }
            .thinking .dot { width:7px; height:7px; border-radius:50%; background:#94a3b8; animation: blink 1.2s infinite both; }
            .thinking .dot:nth-child(2){ animation-delay:.2s } .thinking .dot:nth-child(3){ animation-delay:.4s }
            @keyframes blink { 0%,80%,100%{opacity:.25} 40%{opacity:1} }
        </style>
    </head>
    <body>
        """ + NAV_BAR + """
        <script>document.querySelector('.nav-link[href="/agent"]').classList.add('active');</script>
        <div class="container">
            <div class="header">
                <img src="/static/chatbot.jpeg" alt="Agent Avatar">
                <h1>Intelligence Agent</h1>
            </div>
            <div class="controls">
                <div class="toggle">
                    <div class="toggle-group">
                        <button class="toggle-option active" id="btnInstant" onclick="switchMode('instant')">
                            <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M13.6516 6.87891L6.85747 15.2114C6.60065 15.5263 6.09224 15.302 6.15178 14.9L6.8431 10.2324C6.87889 9.99077 6.69167 9.77378 6.44742 9.77378L2.65846 9.77378C2.32132 9.77378 2.1354 9.38229 2.34845 9.121L9.14256 0.788538C9.39938 0.473563 9.90779 0.697894 9.84825 1.09992L9.15693 5.76753C9.12114 6.00914 9.30836 6.22613 9.55261 6.22613L13.3416 6.22613C13.6787 6.22613 13.8646 6.61762 13.6516 6.87891Z" fill="currentColor"></path></svg>
                            Instant
                        </button>
                        <button class="toggle-option" id="btnExpert" onclick="switchMode('expert')">
                            <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M7.99969 2.14671H10.7951C11.4603 2.14671 12.082 2.47747 12.4537 3.02915L14.4258 5.95608C14.6806 6.33422 14.6474 6.83683 14.3449 7.17809L8.74814 13.4937C8.35021 13.9427 7.64919 13.9427 7.25128 13.4937L1.65509 7.17801C1.35274 6.83679 1.31945 6.33426 1.57416 5.95614L3.54568 3.02935C3.91738 2.47755 4.53914 2.14671 5.20445 2.14671H7.99969Z" stroke="currentColor" stroke-width="1.3"></path><path d="M3.84998 6.08791H12.1504" stroke="currentColor" stroke-width="1.3"></path></svg>
                            Expert
                        </button>
                    </div>
                </div>
                <div class="case-type">
                    <label for="caseType">Case:</label>
                    <select id="caseType">
                        <option value="general">General Inquiry</option>
                        <option value="fraud">Fraud / Financial Crime</option>
                        <option value="homicide">Homicide</option>
                        <option value="missing">Missing Person</option>
                        <option value="cybercrime">Cybercrime</option>
                        <option value="trafficking">Human Trafficking</option>
                        <option value="other">Other</option>
                    </select>
                </div>
            </div>
            <div class="messages" id="messages"></div>
            <div class="input-area">
                <input type="text" id="queryInput" placeholder="Name · phone · ID · domain · @username (social scan)…" autofocus>
                <button onclick="sendQuery()">Send</button>
                <button class="report-btn" onclick="downloadReport()">Report</button>
            </div>
        </div>
        <script>
            let currentMode = 'instant';
            let chatHistory = [];
            const agentAvatar = '<img src="/static/chatbot.jpeg">';
            const CASE_TYPES = {
                general: "You are a general OSINT assistant. Answer professionally.",
                fraud: "You are an OSINT fraud investigator. Focus on financial crimes, identity theft, and leaked credentials. Answer in the context of a fraud case.",
                homicide: "You are an OSINT homicide investigator. Focus on suspect identification, location tracing, and evidence gathering for a homicide case.",
                missing: "You are an OSINT missing persons investigator. Focus on locating individuals, last known contacts, and social media footprints.",
                cybercrime: "You are a cybercrime OSINT investigator. Focus on digital evidence, leaked data, hacking patterns, and online criminal activity.",
                trafficking: "You are an OSINT investigator specialized in human trafficking cases. Focus on communication networks, financial trails, and cross‑border movements.",
                other: "You are a specialized OSINT investigator. Adapt your answers to the specific case context provided by the user."
            };

            function switchMode(mode) {
                currentMode = mode;
                document.getElementById('btnInstant').classList.toggle('active', mode==='instant');
                document.getElementById('btnExpert').classList.toggle('active', mode==='expert');
            }

            function renderMessages() {
                const container = document.getElementById('messages');
                container.innerHTML = '';
                chatHistory.forEach(msg => {
                    const div = document.createElement('div');
                    div.className = `message ${msg.role}${msg.cls ? ' ' + msg.cls : ''}`;
                    if (msg.role === 'agent') {
                        div.innerHTML = agentAvatar + msg.content;
                    } else {
                        div.innerHTML = msg.content;
                    }
                    container.appendChild(div);
                });
                container.scrollTop = container.scrollHeight;
            }

            function addMessage(role, content) {
                chatHistory.push({ role, content });
                renderMessages();
            }

            async function sendQuery() {
                const q = document.getElementById('queryInput').value.trim();
                if (!q) return;
                document.getElementById('queryInput').value = '';
                addMessage('user', `<div class="bubble">${escapeHtml(q)}</div>`);

                const caseType = document.getElementById('caseType').value;
                const endpoint = currentMode === 'instant' ? '/api/agent/instant' : '/api/agent/expert';
                showThinking(true);
                let data;
                try {
                    const res = await fetch(endpoint, {
                        method:'POST',
                        headers:{'Content-Type':'application/json'},
                        body:JSON.stringify({q: q, case_type: caseType})
                    });
                    data = await res.json();
                } catch (e) {
                    showThinking(false);
                    addMessage('agent', '<div class="bubble">Network error — please try again.</div>');
                    return;
                }
                showThinking(false);

                if (data.response) {
                    addMessage('agent', `<div class="bubble">${nl2br(escapeHtml(data.response))}</div>`);
                } else {
                    let html = '';
                    // Standalone phone intelligence (number not in registry)
                    if (data.phone_intel && !data.dossier) html += renderPhoneIntel(data.phone_intel, data.query, data.note);
                    // Mr.Holmes social footprint (from @handle search)
                    if (data.osint_username) html += renderOsintUsername(data.osint_username);
                    if (data.results && Object.keys(data.results).length > 0) {
                        for (const [source, records] of Object.entries(data.results)) {
                            if (source === 'citizens') {
                                html += data.dossier ? renderDossier(data.dossier)
                                      : `<div class="result-card"><div class="rc-head"><span>Registry Match</span></div>${formatRecords(records)}</div>`;
                                continue;
                            }
                            html += `<div class="result-card"><div class="rc-head"><span>${SOURCE_LABELS[source] || source}</span><span class="rc-count">${records.length} record(s)</span></div>`;
                            html += formatRecords(records);
                            html += '</div>';
                            if (data.summary && source === 'leaks') {
                                html += `<div class="summary"><strong>⚠ Impact:</strong> ${escapeHtml(data.summary)}</div>`;
                            }
                        }
                    }
                    // Number → linked social media (Telegram cache), shown first
                    if (data.phone_social) html += renderPhoneSocial(data.phone_social);
                    // Phone web footprint (live internet search + reverse-lookup links)
                    if (data.phone_web) html += renderPhoneWeb(data.phone_web);
                    // Logs Checker hits (uploaded combolists / contacts)
                    if (data.logs) html += renderLogs(data.logs);
                    addMessage('agent', html || '<div class="bubble">No matching records.</div>');
                }
            }

            const SOURCE_LABELS = { citizens: 'Registry Match', leaks: 'Breach / Leak Records', telegram: 'Telegram Accounts' };
            function nl2br(s){ return s.replace(/\\n/g, '<br>'); }
            function showThinking(on){
                chatHistory = chatHistory.filter(m => !m.temp);
                if (on) chatHistory.push({ role:'agent', temp:true,
                    content:'<div class="bubble"><span class="dot"></span><span class="dot"></span><span class="dot"></span> Searching registry &amp; OSINT sources…</div>',
                    cls:'thinking' });
                renderMessages();
            }

            async function downloadReport() {
                // Collect the last investigation results from chat history
                let leaks = [], telegram = [], citizens = [], analysis = "", query = "";
                // Get the last user message as query
                for (let i = chatHistory.length - 1; i >= 0; i--) {
                    if (chatHistory[i].role === 'user') {
                        query = chatHistory[i].content.replace(/<[^>]*>/g, '');
                        break;
                    }
                }
                // Parse the last agent message that contains table(s)
                for (let i = chatHistory.length - 1; i >= 0; i--) {
                    let msg = chatHistory[i];
                    if (msg.role === 'agent' && msg.content.includes('<table>')) {
                        let parser = new DOMParser();
                        let doc = parser.parseFromString(msg.content, 'text/html');
                        let tables = doc.querySelectorAll('table');
                        tables.forEach(table => {
                            let rows = table.querySelectorAll('tr');
                            if (rows.length > 1) {
                                let headerCells = rows[0].querySelectorAll('th');
                                let cols = [];
                                headerCells.forEach(th => cols.push(th.textContent.trim().toLowerCase()));
                                if (cols.includes('domain') || cols.includes('user') || cols.includes('password')) {
                                    for (let r = 1; r < rows.length; r++) {
                                        let cells = rows[r].querySelectorAll('td');
                                        if (cells.length >= 3) {
                                            leaks.push({
                                                domain: cells[0].textContent,
                                                user: cells[1].textContent,
                                                password: cells[2].textContent
                                            });
                                        }
                                    }
                                } else if (cols.includes('first_name') || cols.includes('last_name') || cols.includes('phone')) {
                                    for (let r = 1; r < rows.length; r++) {
                                        let cells = rows[r].querySelectorAll('td');
                                        if (cells.length >= 6) {
                                            citizens.push({
                                                first_name: cells[0].textContent,
                                                middle_name: cells[1].textContent,
                                                last_name: cells[2].textContent,
                                                phone: cells[3].textContent,
                                                applicant_id: cells[4].textContent,
                                                date_of_birth: cells[5].textContent
                                            });
                                        }
                                    }
                                } else if (cols.includes('username') || cols.includes('user_id')) {
                                    for (let r = 1; r < rows.length; r++) {
                                        let cells = rows[r].querySelectorAll('td');
                                        if (cells.length >= 3) {
                                            telegram.push({
                                                username: cells[0].textContent,
                                                phone: cells[1].textContent,
                                                user_id: cells[2].textContent
                                            });
                                        }
                                    }
                                }
                            }
                        });
                        let summaryDiv = doc.querySelector('.summary');
                        if (summaryDiv) analysis = summaryDiv.textContent;
                        break;
                    }
                }

                const res = await fetch('/api/generate-report', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        query: query,
                        leaks: leaks,
                        telegram: telegram,
                        citizens: citizens,
                        sherlock: [],
                        analysis: analysis,
                        case_type: document.getElementById('caseType').value
                    })
                });
                if (res.ok) {
                    const blob = await res.blob();
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = 'case_brief.pdf';
                    a.click();
                    URL.revokeObjectURL(url);
                } else {
                    const err = await res.json();
                    alert('Error generating report: ' + (err.detail || err.error || 'Unknown error'));
                }
            }

            function escapeHtml(s) { return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

            function iniName(n){ return (n||'?').split(' ').filter(Boolean).slice(0,2).map(x=>x[0]).join('').toUpperCase(); }
            function renderDossier(d){
                const wl = (d.watchlist||'').toLowerCase();
                const wlBadge = wl==='wanted' ? '<span class="d-badge wanted">⚠ WANTED</span>'
                              : wl==='missing' ? '<span class="d-badge missing">⚠ MISSING</span>' : '';
                const fields = (d.fields||[]).map(f =>
                    `<div class="d-field"><div class="d-k">${escapeHtml(f.label)}</div><div class="d-v">${escapeHtml(f.value)}</div></div>`).join('');
                let pintel = '';
                if (d.phone_intel){
                    const p = d.phone_intel;
                    const bits = [p.carrier, p.region, p.line_type].filter(Boolean).join(' · ');
                    pintel = `<div class="d-phone"><span class="d-phone-lbl">📞 PHONE INTEL</span> ${escapeHtml(bits || p.international || '')}${p.valid===false?' <span style="color:#b91c1c;font-weight:700">(invalid number)</span>':''}</div>`;
                }
                let breach = '';
                if (d.breach && d.breach.checked){
                    breach = d.breach.exposed
                      ? `<div class="d-breach exposed">⚠ BREACH EXPOSURE — phone found in ${d.breach.count} leak record(s)</div>`
                      : `<div class="d-breach clear">✔ NO BREACH EXPOSURE — phone not seen in leak database</div>`;
                }
                const note = d.match_count>1
                    ? `<div class="d-note">⚠ ${d.match_count} registry records matched this query — verify identity before acting.</div>` : '';
                const q = encodeURIComponent(d.id || d.name || '');
                const ini = iniName(d.name);
                return `<div class="dossier">
                    <div class="d-head ${wl}">
                        <div class="d-photo"><div class="d-photo-ini">${ini}</div><img src="/image/${encodeURIComponent(d.photo_id||'')}" onerror="this.style.display='none'" onload="this.previousElementSibling.style.display='none'"></div>
                        <div class="d-idblock">
                            <div class="d-name">${escapeHtml(d.name||'Unknown')}</div>
                            <div class="d-nid">NATIONAL ID · ${escapeHtml(d.id||'N/A')}</div>
                            <div class="d-badges"><span class="d-badge verified">✔ Verified Registry Match</span>${wlBadge}</div>
                        </div>
                    </div>
                    <div class="d-grid">${fields}</div>
                    ${pintel}${breach}${note}
                    <div class="d-actions">
                        <a href="/?q=${q}" target="_blank" class="d-btn primary">📁 Full Profile</a>
                        <a href="/timeline?q=${q}" target="_blank" class="d-btn">🕑 Timeline</a>
                        <a href="/graph?q=${q}" target="_blank" class="d-btn">🕸 Graph</a>
                    </div>
                </div>`;
            }
            function renderPhoneIntel(p, q, note){
                if(!p) return '';
                const rows = [
                    ['Number', p.international || q],
                    ['Valid', p.valid ? 'Yes' : 'No'],
                    ['Carrier', p.carrier],
                    ['Region', p.region],
                    ['Line type', p.line_type],
                    ['Timezone', (p.timezones||[]).join(', ')],
                ].filter(r => r[1]);
                const grid = rows.map(r => `<div class="d-field"><div class="d-k">${escapeHtml(r[0])}</div><div class="d-v">${escapeHtml(String(r[1]))}</div></div>`).join('');
                const noteHtml = note ? `<div class="d-note">${escapeHtml(note)}</div>` : '';
                return `<div class="dossier">
                    <div class="d-head"><div class="d-photo"><div class="d-photo-ini">☎</div></div>
                    <div class="d-idblock"><div class="d-name">${escapeHtml(p.e164 || q)}</div>
                    <div class="d-nid">PHONE INTELLIGENCE · Mr.Holmes</div></div></div>
                    <div class="d-grid">${grid}</div>${noteHtml}</div>`;
            }
            function renderLogs(L){
                if(!L || !L.results || !L.results.length) return '';
                const rows = L.results.map(r => {
                    const chips = (r.fields||[]).map(f =>
                        `<span class="logchip" title="Click to copy ${escapeHtml(f.label)}" onclick="copyLog(this,'${encodeURIComponent(f.value)}','${escapeHtml(f.label)}')"><b>${escapeHtml(f.label)}</b> ${escapeHtml(f.value)}</span>`).join('');
                    return `<div class="logrow"><span class="logsrc">${escapeHtml(r.source||'')}</span>${chips}</div>`;
                }).join('');
                const more = (typeof L.matches==='number' && L.matches>L.results.length)
                    ? ` · <a href="${escapeHtml(L.url||'#')}" target="_blank" style="color:#67e8f9">open all ${L.matches.toLocaleString()} in Logs Checker ↗</a>` : '';
                return `<div class="osint-card logs">
                    <div class="osint-head" style="background:linear-gradient(135deg,#0e7490,#155e75)"><span>📂 Combolist / Leaked Credentials</span><span class="osint-sub">${(typeof L.matches==='number'?L.matches.toLocaleString():L.matches)} hit(s) in uploaded logs${more}</span></div>
                    <div class="logbody">${rows}</div>
                </div>`;
            }
            function copyLog(el, encVal, label){
                const v=decodeURIComponent(encVal);
                if(navigator.clipboard && window.isSecureContext){navigator.clipboard.writeText(v).catch(()=>{});}
                else{const ta=document.createElement('textarea');ta.value=v;document.body.appendChild(ta);ta.select();try{document.execCommand('copy');}catch(e){}ta.remove();}
                const o=el.textContent; el.style.background='#22d3ee'; el.style.color='#06283d';
                setTimeout(()=>{el.style.background='';el.style.color='';},500);
            }
            function renderPhoneSocial(s){
                if(!s) return '';
                const tg = s.telegram || [];
                const web = s.web_social || [];
                let hits = [];
                // Telegram from the local cache (most reliable)
                tg.forEach(t => {
                    const u = (t.username||'').replace(/^@/,'');
                    const meta = [ (t.name && t.name!=='N/A')?t.name:'', (t.carrier && t.carrier!=='N/A')?t.carrier:'', (t.country && t.country!=='N/A')?t.country:'' ].filter(Boolean).join(' · ');
                    hits.push(`<a class="osint-hit" href="https://t.me/${encodeURIComponent(u)}" target="_blank" rel="noopener"><span class="osint-site">✈️ Telegram · ${escapeHtml(t.username||'')}</span><span class="osint-url">${escapeHtml(meta || ('ID '+(t.user_id||'')))}</span></a>`);
                });
                // Live social-media profiles found mentioning the number
                web.forEach(w => {
                    hits.push(`<a class="osint-hit" href="${escapeHtml(w.url)}" target="_blank" rel="noopener"><span class="osint-site">${escapeHtml(w.platform||'Web')}</span><span class="osint-url">${escapeHtml(w.title || (w.url||'').replace(/^https?:\\/\\//,''))}</span></a>`);
                });
                const body = hits.length ? hits.join('')
                    : '<div class="osint-empty">No social-media accounts found tied to this number (checked Telegram cache + live platform search).</div>';
                const wa = s.whatsapp_url ? `<a class="web-dork" href="${escapeHtml(s.whatsapp_url)}" target="_blank" rel="noopener">🟢 Check WhatsApp</a>` : '';
                const total = tg.length + web.length;
                return `<div class="osint-card">
                    <div class="osint-head"><span>📱 Linked Social Media</span><span class="osint-sub">${total} account(s) tied to this number · Telegram cache + live search</span></div>
                    <div class="osint-grid">${body}</div>
                    ${wa ? `<div class="web-dorks">${wa}</div>` : ''}
                </div>`;
            }
            function renderPhoneWeb(w){
                if(!w) return '';
                const mentions = w.mentions || [];
                const dorks = w.dorks || [];
                const m = mentions.length
                    ? mentions.map(x => `<a class="osint-hit" href="${escapeHtml(x.url)}" target="_blank" rel="noopener"><span class="osint-site">${escapeHtml(x.site||'')}</span><span class="osint-url">${escapeHtml(x.title||'')}</span></a>`).join('')
                    : '<div class="osint-empty">No direct web mentions surfaced — use the reverse-lookup links below.</div>';
                const links = dorks.map(d => `<a class="web-dork" href="${escapeHtml(d.url)}" target="_blank" rel="noopener">🔗 ${escapeHtml(d.label)}</a>`).join('');
                return `<div class="osint-card">
                    <div class="osint-head"><span>🌐 Web Footprint · ${escapeHtml(w.number||'')}</span><span class="osint-sub">${mentions.length} live web mention(s) · reverse-lookup links</span></div>
                    <div class="osint-grid">${m}</div>
                    <div class="web-dorks">${links}</div>
                </div>`;
            }
            function renderOsintUsername(o){
                if(!o) return '';
                const found = o.found || [];
                const head = `<div class="osint-head"><span>🔎 ${escapeHtml(o.engine||'OSINT')} · Social Footprint</span><span class="osint-sub">@${escapeHtml(o.username||'')} · ${found.length} account(s) across ${o.checked||0} platforms</span></div>`;
                if(!found.length) return `<div class="osint-card">${head}<div class="osint-empty">No public profiles found on the scanned platforms.</div></div>`;
                const chips = found.map(f =>
                    `<a class="osint-hit" href="${escapeHtml(f.url)}" target="_blank" rel="noopener"><span class="osint-site">${escapeHtml(f.site)}</span><span class="osint-url">${escapeHtml((f.url||'').replace(/^https?:\\/\\//,''))}</span></a>`).join('');
                return `<div class="osint-card">${head}<div class="osint-grid">${chips}</div></div>`;
            }
            function cell(v){
                if (v === null || v === undefined || String(v).toLowerCase() === 'nan' || String(v).trim() === '') return '—';
                return escapeHtml(String(v));
            }
            function formatRecords(records) {
                if (!records || records.length === 0) return 'No matching records.';
                let html = '<table><tr>';
                Object.keys(records[0]).forEach(k => html += `<th>${escapeHtml(k)}</th>`);
                html += '</tr>';
                records.forEach(r => {
                    html += '<tr>';
                    Object.values(r).forEach(v => html += `<td>${cell(v)}</td>`);
                    html += '</tr>';
                });
                html += '</table>';
                return html;
            }

            document.getElementById('queryInput').addEventListener('keypress', (e) => {
                if (e.key === 'Enter') sendQuery();
            });
        </script>
    </body>
    </html>
    """


# ==================== Vehicle / Number-Plate Lookup ====================
@router.get("/vehicle", response_class=HTMLResponse)
async def vehicle_page():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Vehicle Lookup – Nepal Police</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <script src="https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/tesseract.min.js"></script>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); }
        """ + NAV_CSS + """
        .wrap { max-width: 900px; margin: 0 auto; padding: 40px 24px; }
        h1 { font-size: 2rem; font-weight: 800; color: var(--np-navy); margin-bottom: 8px; letter-spacing: -1px; }
        .sub { color: var(--np-muted); margin-bottom: 32px; font-size: 0.95rem; font-weight: 500; }
        .card { background: white; border: 1px solid var(--np-line); border-radius: var(--np-radius); padding: 32px; margin-bottom: 24px; box-shadow: var(--np-shadow); }
        .plate { display: grid; grid-template-columns: 1fr 1fr 1fr 1.2fr; gap: 16px; margin-bottom: 12px; }
        .plate label { font-size: 0.75rem; font-weight: 800; color: var(--np-muted); display: block; margin-bottom: 8px; text-transform: uppercase; letter-spacing: 0.5px; }
        input { 
            width: 100%; padding: 14px; background: #f8fafc; border: 1px solid var(--np-line); 
            border-radius: 12px; color: var(--np-navy); font-size: 1.4rem; font-weight: 800; text-align: center;
            transition: all 0.15s; outline: none;
        }
        input:focus { border-color: var(--np-navy); background: white; box-shadow: 0 0 0 3px rgba(10, 42, 94, 0.1); }
        .chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
        .chip { 
            background: #f1f5f9; border: 1px solid var(--np-line); border-radius: 8px; 
            padding: 8px 16px; cursor: pointer; font-size: 1.1rem; font-weight: 700; color: var(--np-navy);
            transition: all 0.15s;
        }
        .chip:hover { background: var(--np-navy); color: white; border-color: var(--np-navy); transform: translateY(-1px); }
        .chip-label { font-size: 0.7rem; font-weight: 700; color: var(--np-muted); text-transform: uppercase; width: 100%; margin: 12px 0 8px; letter-spacing: 0.5px; }
        button.go { 
            margin-top: 24px; width: 100%; background: var(--np-navy); border: none; 
            padding: 16px; border-radius: 12px; color: #fff; font-weight: 800; font-size: 1rem; 
            cursor: pointer; transition: all 0.15s; text-transform: uppercase; letter-spacing: 1px;
        }
        button.go:hover { background: #123e86; transform: translateY(-1px); box-shadow: 0 4px 12px rgba(10, 42, 94, 0.2); }
        .preview { text-align: center; font-size: 2.2rem; letter-spacing: 6px; margin: 20px 0; color: var(--np-red); font-weight: 800; }
        #result { margin-top: 24px; }
        .kv { display: flex; justify-content: space-between; padding: 12px 0; border-bottom: 1px solid #f1f5f9; font-size: 0.9rem; }
        .kv:last-child { border-bottom: none; }
        .kv .k { color: var(--np-muted); font-weight: 500; }
        .kv .v { color: var(--np-navy); font-weight: 700; }
        pre { background: #f8fafc; border: 1px solid var(--np-line); border-radius: 12px; padding: 16px; overflow: auto; font-size: 0.8rem; color: #16a34a; font-family: 'JetBrains Mono', monospace; }
        .err { color: #dc2626; background: #fef2f2; border: 1px solid #fee2e2; padding: 16px; border-radius: 12px; font-weight: 600; font-size: 0.9rem; }
        .scan-modes { display: flex; gap: 12px; margin-bottom: 24px; }
        .mode-btn { 
            flex: 1; border: 1px solid var(--np-line); background: white; color: var(--np-navy); 
            border-radius: 12px; padding: 16px; font-weight: 700; cursor: pointer; 
            display: flex; align-items: center; justify-content: center; gap: 10px; font-size: 0.95rem;
            transition: all 0.15s;
        }
        .mode-btn:hover { background: #f8fafc; border-color: var(--np-navy); transform: translateY(-1px); }
        .scan-stage { display: none; margin-top: 8px; }
        .scan-stage.on { display: block; }
        #plateVideo, #platePreview { width: 100%; max-height: 400px; object-fit: contain; background: #000; border-radius: 16px; border: 1px solid var(--np-line); box-shadow: inset 0 2px 4px rgba(0,0,0,0.1); }
        .scan-actions { display: flex; gap: 12px; margin-top: 16px; }
        .scan-actions button { flex: 1; border: none; border-radius: 12px; padding: 14px; font-weight: 700; cursor: pointer; font-size: 0.9rem; transition: 0.15s; }
        .b-cap { background: var(--np-navy); color: #fff; }
        .b-ocr { background: var(--np-red); color: #fff; }
        .b-x { background: #f1f5f9; color: var(--np-navy); }
        .ocr-status { margin-top: 12px; font-size: 0.85rem; color: var(--np-muted); font-weight: 600; }
        .ocr-bar { height: 8px; background: #e2e8f0; border-radius: 4px; overflow: hidden; margin-top: 8px; display: none; }
        .ocr-bar > div { height: 100%; width: 0; background: var(--np-navy); transition: width 0.2s; }
        .ocr-raw { font-family: 'JetBrains Mono', monospace; font-size: 1.6rem; text-align: center; color: var(--np-navy); font-weight: 800; margin-top: 12px; letter-spacing: 4px; }
        .divider { text-align: center; color: var(--np-muted); font-size: 0.75rem; margin: 12px 0 20px; text-transform: uppercase; letter-spacing: 2px; font-weight: 700; }
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/vehicle"]').classList.add('active');</script>
    <div class="wrap">
        <h1><i class="fas fa-car"></i> Vehicle / Number-Plate Lookup</h1>
        <div class="sub">Embossed plate format: &lt;code&gt; &lt;lot&gt; &lt;symbol&gt; &lt;licence&gt; — e.g. बा १ च ०१२३. Queries the national vehicle registry.</div>

        <div class="card">
            <h3 style="color:#0a2a5e;margin-bottom:14px;font-size:1.05rem"><i class="fas fa-camera"></i> Scan Number Plate</h3>
            <div class="scan-modes">
                <button class="mode-btn" onclick="startCamera()"><i class="fas fa-video"></i> Live Camera</button>
                <button class="mode-btn" onclick="document.getElementById('plateFile').click()"><i class="fas fa-upload"></i> Upload Photo</button>
            </div>
            <input type="file" id="plateFile" accept="image/*" style="display:none">
            <div class="scan-stage" id="scanStage">
                <video id="plateVideo" autoplay playsinline muted></video>
                <img id="platePreview">
                <canvas id="plateCanvas" style="display:none"></canvas>
                <div class="scan-actions">
                    <button class="b-cap" id="capBtn" onclick="capturePlate()"><i class="fas fa-crosshairs"></i> Capture</button>
                    <button class="b-ocr" id="ocrBtn" onclick="readPlate()" style="display:none"><i class="fas fa-magnifying-glass"></i> Read Plate</button>
                    <button class="b-x" onclick="closeScan()">Cancel</button>
                </div>
                <div class="ocr-bar" id="ocrBar"><div></div></div>
                <div class="ocr-status" id="ocrStatus"></div>
                <div class="ocr-raw" id="ocrRaw"></div>
            </div>
            <div class="divider">— or enter manually —</div>
        </div>

        <div class="card">
            <div class="plate">
                <div><label>Code</label><input id="code" placeholder="बा"></div>
                <div><label>Lot No</label><input id="lotno" placeholder="1"></div>
                <div><label>Symbol</label><input id="symbol" placeholder="च"></div>
                <div><label>Licence (4 digits)</label><input id="licenceno" placeholder="0123" maxlength="4"></div>
            </div>
            <div class="chips" id="codeChips"></div>
            <div class="chip-label">Quick codes ↑ &nbsp; · &nbsp; symbols ↓</div>
            <div class="chips" id="symChips"></div>
            <div class="preview" id="preview">— — — —</div>
            <button class="go" onclick="lookup()"><i class="fas fa-search"></i> Look up vehicle</button>
        </div>
        <div id="result"></div>
    </div>
<script>
const codes = ['बा','को','लु','ग','सी','ना','मे','सु','प्र','का'];
const syms  = ['च','प','ख','ब','क','ज','घ','य','द','ह'];
const $ = id => document.getElementById(id);
function chip(val, target){const c=document.createElement('span');c.className='chip';c.textContent=val;c.onclick=()=>{$(target).value=val;updatePreview();};return c;}
codes.forEach(c=>$('codeChips').appendChild(chip(c,'code')));
syms.forEach(s=>$('symChips').appendChild(chip(s,'symbol')));
function updatePreview(){$('preview').textContent=`${$('code').value||'—'} ${$('lotno').value||'—'} ${$('symbol').value||'—'} ${$('licenceno').value||'—'}`;}
['code','lotno','symbol','licenceno'].forEach(id=>$(id).addEventListener('input',updatePreview));
async function lookup(){
    const body={code:$('code').value,lotno:$('lotno').value,symbol:$('symbol').value,licenceno:$('licenceno').value};
    $('result').innerHTML='<div class="card">Looking up…</div>';
    try{
        const res=await fetch('/api/vehicle/lookup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        const data=await res.json();
        if(!data.ok){
            let msg=(data.details&&data.details.join? data.details.join('<br>'):data.error)||'Lookup failed';
            $('result').innerHTML=`<div class="card"><div class="err"><b>${data.error||'Error'}</b><br>${msg}</div></div>`;
            return;
        }
        const j=data.api_response_json;
        let inner='';
        if(j && typeof j==='object'){
            for(const [k,v] of Object.entries(j)){
                if(typeof v==='object') continue;
                inner+=`<div class="kv"><span class="k">${k}</span><span>${v}</span></div>`;
            }
        }
        let html=`<div class="card"><h3 style="margin-bottom:12px;color:#0a2a5e"><i class="fas fa-circle-check"></i> Registry Result</h3>${inner}<pre>${escapeHtml(JSON.stringify(j||data.api_response_text,null,2))}</pre></div>`;
        html+=renderOsint(data.osint);
        $('result').innerHTML=html;
    }catch(e){$('result').innerHTML=`<div class="card"><div class="err">Network error: ${e.message}</div></div>`;}
}
function citizenCard(c){
    const name=[c.first_name,c.middle_name,c.last_name].filter(Boolean).join(' ')||'Unknown';
    const q=encodeURIComponent(c.id||name);
    return `<div class="card" style="border-left:3px solid #22c55e">
        <div style="font-weight:700;font-size:1.05rem;color:#1e293b">${escapeHtml(name)}</div>
        <div class="kv"><span class="k">National ID</span><span>${escapeHtml(c.id||'N/A')}</span></div>
        <div class="kv"><span class="k">Phone</span><span>${escapeHtml(c.phone||'N/A')}</span></div>
        <div class="kv"><span class="k">Citizenship No</span><span>${escapeHtml(c.citizenship_no||'N/A')}</span></div>
        <div class="kv"><span class="k">District</span><span>${escapeHtml(c.district||'N/A')}</span></div>
        <a href="/graph?q=${q}" style="display:inline-block;margin-top:8px;color:#0a2a5e;font-weight:600">open OSINT graph →</a>
    </div>`;
}
function renderOsint(o){
    if(!o) return '';
    const cz=o.by_citizenship||[], nm=o.by_name||[];
    if(!cz.length && !nm.length) return '';
    let h='<div style="margin-top:16px">';
    if(o.owner_name) h+=`<div style="color:#94a3b8;margin-bottom:6px">Registered owner: <b style="color:#1e293b">${escapeHtml(o.owner_name)}</b></div>`;
    if(cz.length){h+=`<div style="color:#15803d;font-weight:600;margin:6px 0">${o.linked_demo?'🔗 Linked registered owner':'✔ Verified by Citizenship No.'}</div>`+cz.map(citizenCard).join('');}
    if(nm.length){h+=`<div style="color:#fbbf24;font-weight:600;margin:6px 0">~ Name match (verify manually)</div>`+nm.map(citizenCard).join('');}
    h+='</div>';
    return h;
}
function escapeHtml(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}

/* ============ Plate scan: live camera / upload + Tesseract OCR ============ */
let plateStream=null;
const DEV_DIGITS={'०':'0','१':'1','२':'2','३':'3','४':'4','५':'5','६':'6','७':'7','८':'8','९':'9'};
function showStage(){$('scanStage').classList.add('on');}
async function startCamera(){
    showStage();
    $('platePreview').style.display='none'; $('plateVideo').style.display='block';
    $('capBtn').style.display=''; $('ocrBtn').style.display='none';
    $('ocrStatus').textContent=''; $('ocrRaw').textContent='';
    try{
        plateStream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment',width:{ideal:1280}}});
        $('plateVideo').srcObject=plateStream;
    }catch(e){ $('ocrStatus').textContent='Camera unavailable ('+e.message+'). Use Upload Photo or HTTPS.'; }
}
function capturePlate(){
    const v=$('plateVideo'); if(!v.videoWidth) return;
    const c=$('plateCanvas'); c.width=v.videoWidth; c.height=v.videoHeight;
    c.getContext('2d').drawImage(v,0,0);
    stopCam();
    $('plateVideo').style.display='none';
    const img=$('platePreview'); img.src=c.toDataURL('image/jpeg',0.9); img.style.display='block';
    $('capBtn').style.display='none'; $('ocrBtn').style.display='';
    $('ocrStatus').textContent='Captured. Tap “Read Plate” to recognise.';
}
$('plateFile').addEventListener('change',e=>{
    const f=e.target.files[0]; if(!f) return;
    showStage(); stopCam(); $('plateVideo').style.display='none';
    const img=$('platePreview'); img.src=URL.createObjectURL(f); img.style.display='block';
    img.onload=()=>{const c=$('plateCanvas');c.width=img.naturalWidth;c.height=img.naturalHeight;c.getContext('2d').drawImage(img,0,0);};
    $('capBtn').style.display='none'; $('ocrBtn').style.display='';
    $('ocrStatus').textContent='Photo loaded. Tap “Read Plate” to recognise.';
});
function stopCam(){ if(plateStream){plateStream.getTracks().forEach(t=>t.stop()); plateStream=null;} }
function closeScan(){ stopCam(); $('scanStage').classList.remove('on'); }
async function readPlate(){
    // Server-side EasyOCR (CRAFT detector + CRNN) — locates and reads the plate far
    // more accurately than the old in-browser Tesseract. Backend: POST /api/ocr/plate.
    const bar=$('ocrBar'); bar.style.display='block'; bar.firstElementChild.style.width='35%';
    $('ocrStatus').textContent='Reading plate (server ANPR)…';
    try{
        const blob=await new Promise(res=>$('plateCanvas').toBlob(res,'image/jpeg',0.92));
        const fd=new FormData(); fd.append('file',blob,'plate.jpg');
        const r=await fetch('/api/ocr/plate',{method:'POST',body:fd});
        bar.firstElementChild.style.width='100%';
        const d=await r.json();
        if(!d.ok){ $('ocrStatus').textContent='OCR failed: '+(d.error||'no plate detected — try a tighter, sharper shot'); return; }
        $('ocrRaw').textContent=d.raw||'(no text found)';
        if(d.code)     $('code').value=d.code;
        if(d.symbol)   $('symbol').value=d.symbol;
        if(d.lot)      $('lotno').value=d.lot;
        if(d.licence)  $('licenceno').value=d.licence;
        // resilience: if the structured parse missed, fall back to the raw string
        if(!d.licence && !d.lot && d.raw) parsePlate(d.raw);
        updatePreview();
        const filled=['code','lotno','symbol','licenceno'].filter(id=>$(id).value).length;
        const conf=(typeof d.confidence==='number')?(' · '+Math.round(d.confidence*100)+'% conf'):'';
        $('ocrStatus').innerHTML=`<b style="color:#15803d">Filled ${filled}/4 fields${conf}</b> via ${d.engine||'ANPR'}. Check &amp; correct, then “Look up vehicle”.`;
    }catch(e){ $('ocrStatus').textContent='OCR failed: '+e.message; }
}
function parsePlate(raw){
    // normalise Devanagari digits to ASCII, keep Devanagari letters
    let t=raw.replace(/[०-९]/g,d=>DEV_DIGITS[d]||d);
    const devTokens=(t.match(/[ऀ-ॿ]+/g)||[]).filter(x=>x.trim());
    const numTokens=(t.match(/[0-9]+/g)||[]);
    if(devTokens[0]) $('code').value=devTokens[0];
    if(devTokens[1]) $('symbol').value=devTokens[1];
    if(numTokens.length){
        // 4-digit group => licence; the shorter one => lot
        const four=numTokens.find(n=>n.length>=4);
        const lot=numTokens.find(n=>n.length<4);
        if(four) $('licenceno').value=four.slice(-4);
        if(lot) $('lotno').value=lot;
        else if(numTokens[0] && !four) $('lotno').value=numTokens[0];
    }
    updatePreview();
    const filled=['code','lotno','symbol','licenceno'].filter(id=>$(id).value).length;
    $('ocrStatus').innerHTML=`<b style="color:#15803d">Filled ${filled}/4 fields.</b> Check & correct below, then “Look up vehicle”.`;
}

updatePreview();
</script>
</body>
</html>
    """


# ==================== Evidence Chain (tamper-evident CCTV ledger) ====================
@router.get("/evidence", response_class=HTMLResponse)
async def evidence_page():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Evidence Chain – Nepal Police</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); }
        """ + NAV_CSS + """
        .wrap { max-width: 1100px; margin: 0 auto; padding: 40px 24px; }
        h1 { font-size: 2rem; font-weight: 800; color: var(--np-navy); margin-bottom: 8px; letter-spacing: -1px; }
        .sub { color: var(--np-muted); margin-bottom: 32px; font-size: 0.95rem; font-weight: 500; line-height: 1.5; }
        .bar { display: flex; gap: 16px; flex-wrap: wrap; align-items: center; margin-bottom: 24px; }
        .statbox { background: white; border: 1px solid var(--np-line); border-radius: 14px; padding: 16px 24px; box-shadow: var(--np-shadow); }
        .statbox .v { font-size: 1.6rem; font-weight: 800; color: var(--np-navy); }
        .statbox .l { font-size: 0.75rem; color: var(--np-muted); text-transform: uppercase; font-weight: 700; letter-spacing: 0.5px; margin-top: 4px; }
        button { 
            background: var(--np-navy); border: none; padding: 16px 24px; border-radius: 12px; 
            color: #fff; font-weight: 800; cursor: pointer; transition: all 0.15s; text-transform: uppercase; letter-spacing: 1px;
        }
        button:hover { background: #123e86; transform: translateY(-1px); box-shadow: 0 4px 12px rgba(10, 42, 94, 0.2); }
        #verdict { margin: 16px 0 24px; padding: 16px 20px; border-radius: 12px; font-weight: 700; display: none; font-size: 0.9rem; }
        .ok { background: #ecfdf5; border: 1px solid #bbf7d0; color: #15803d; }
        .bad { background: #fef2f2; border: 1px solid #fee2e2; color: #dc2626; }
        .block { background: white; border: 1px solid var(--np-line); border-left: 4px solid var(--np-navy); border-radius: 12px; padding: 20px; margin-bottom: 12px; font-size: 0.9rem; box-shadow: 0 1px 2px rgba(0,0,0,0.05); }
        .block .h { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
        .idx { font-weight: 800; color: var(--np-navy); }
        .hash { font-family: 'JetBrains Mono', monospace; color: var(--np-muted); font-size: 0.75rem; word-break: break-all; margin-top: 8px; padding: 8px; background: #f8fafc; border-radius: 6px; border: 1px solid #f1f5f9; }
        .mono { font-family: 'JetBrains Mono', monospace; color: var(--np-navy); font-weight: 700; }
        .empty { color: var(--np-muted); padding: 80px; text-align: center; background: white; border: 1px dashed var(--np-line); border-radius: var(--np-radius); }
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/evidence"]').classList.add('active');</script>
    <div class="wrap">
        <h1><i class="fas fa-link"></i> CCTV Evidence Chain</h1>
        <div class="sub">Every sealed recording segment is SHA-256 hashed and chained to the previous block. Any edit, deletion, or reorder breaks the chain — proving footage integrity for court.</div>
        <div class="bar">
            <div class="statbox"><div class="v" id="sBlocks">—</div><div class="l">Blocks</div></div>
            <div class="statbox"><div class="v" id="sCams">—</div><div class="l">Cameras</div></div>
            <div class="statbox" style="flex:1"><div class="v mono" id="sHead" style="font-size:0.85rem">—</div><div class="l">Chain Head Hash</div></div>
            <button onclick="verify()"><i class="fas fa-shield-halved"></i> Verify Integrity</button>
        </div>
        <div id="verdict"></div>
        <div id="blocks"><div class="empty">Loading chain…</div></div>
    </div>
<script>
const $=id=>document.getElementById(id);
function short(h){return h?h.slice(0,16)+'…'+h.slice(-8):'—';}
async function load(){
    const res=await fetch('/api/chain');const data=await res.json();
    $('sBlocks').textContent=data.stats.blocks;
    $('sCams').textContent=(data.stats.cameras||[]).length;
    $('sHead').textContent=short(data.stats.latest_hash);
    if(!data.blocks.length){$('blocks').innerHTML='<div class="empty">No sealed segments yet. Start a CCTV recording on the Dashboard — each closed segment is sealed here.</div>';return;}
    $('blocks').innerHTML=data.blocks.map(b=>`
        <div class="block">
            <div class="h"><span class="idx">#${b.index} · ${b.camera_id||'?'}</span><span style="color:#94a3b8">${b.timestamp_utc||''}</span></div>
            <div>📁 <span class="mono">${b.filename||b.data_sha256.slice(0,16)}</span> ${b.size_bytes?('· '+(b.size_bytes/1048576).toFixed(2)+' MB'):''}</div>
            <div class="hash">data: ${b.data_sha256}</div>
            <div class="hash">hash: ${b.block_hash} · prev: ${(b.prev_hash||'').slice(0,12)}…</div>
        </div>`).join('');
}
async function verify(){
    const v=$('verdict');v.style.display='block';v.className='';v.textContent='Verifying…';
    const res=await fetch('/api/chain/verify');const r=await res.json();
    if(r.valid){v.className='ok';v.innerHTML=`<i class="fas fa-circle-check"></i> CHAIN INTACT — ${r.blocks} blocks verified, no tampering detected. (${r.verified_at})`;}
    else{v.className='bad';v.innerHTML=`<i class="fas fa-triangle-exclamation"></i> TAMPERING DETECTED — ${r.errors.length} issue(s):<br>`+r.errors.map(e=>`#${e.index} ${e.type}: ${e.detail}`).join('<br>');}
}
load();
</script>
</body>
</html>
    """


# ==================== Deepfake Detector ====================
@router.get("/deepfake", response_class=HTMLResponse)
async def deepfake_page():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Deepfake Detector – Nepal Police</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); }
        """ + NAV_CSS + """
        .wrap { max-width: 800px; margin: 0 auto; padding: 40px 24px; }
        h1 { font-size: 2rem; font-weight: 800; color: var(--np-navy); margin-bottom: 8px; letter-spacing: -1px; }
        .sub { color: var(--np-muted); margin-bottom: 32px; font-size: 0.95rem; font-weight: 500; line-height: 1.5; }
        .drop { 
            border: 2px dashed var(--np-line); border-radius: 20px; padding: 48px; 
            text-align: center; cursor: pointer; transition: all 0.2s; background: white;
            box-shadow: var(--np-shadow);
        }
        .drop:hover { border-color: var(--np-navy); background: rgba(10, 42, 94, 0.02); transform: translateY(-2px); }
        .drop i { font-size: 3rem; color: var(--np-navy); margin-bottom: 16px; }
        .drop div { font-size: 1rem; color: var(--np-text); font-weight: 600; }
        .drop b { color: var(--np-navy); }
        img#prev { max-width: 100%; max-height: 400px; border-radius: 16px; margin-top: 24px; display: none; border: 1px solid var(--np-line); box-shadow: var(--np-shadow); }
        #result { margin-top: 32px; display: none; background: white; padding: 32px; border-radius: var(--np-radius); border: 1px solid var(--np-line); box-shadow: var(--np-shadow); }
        .gauge { height: 32px; border-radius: 16px; background: #f1f5f9; overflow: hidden; margin: 16px 0; border: 1px solid var(--np-line); }
        .gauge > div { height: 100%; transition: width 0.6s cubic-bezier(0.4, 0, 0.2, 1); }
        .verdict { font-size: 1.6rem; font-weight: 800; text-align: center; margin: 12px 0; letter-spacing: -0.5px; }
        .kv { display: flex; justify-content: space-between; padding: 12px 0; border-bottom: 1px solid #f1f5f9; font-size: 0.95rem; }
        .kv:last-child { border-bottom: none; }
        .kv .k { color: var(--np-muted); font-weight: 500; }
        .kv .v { color: var(--np-navy); font-weight: 700; }
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/deepfake"]').classList.add('active');</script>
    <div class="wrap">
        <h1><i class="fas fa-wand-magic-sparkles"></i> Deepfake / AI-Face Detector</h1>
        <div class="sub">Offline ensemble (neural + forensic) for AI-generated &amp; face-swap detection. <b>Image</b> for a single face, or <b>Video</b> for DFDC-style frame-by-frame deepfake analysis.</div>
        <div class="drop" id="drop" onclick="document.getElementById('f').click()">
            <i class="fas fa-image"></i><div>Click or drop a face <b>image</b> to analyze</div>
        </div>
        <div class="drop" id="dropv" style="margin-top:14px" onclick="document.getElementById('fv').click()">
            <i class="fas fa-video"></i><div>Click or drop a <b>video</b> — samples frames, scores each face, aggregates (DFDC-style)</div>
            <div style="font-size:.78rem;color:#94a3b8;margin-top:6px">CPU analysis ~30–60s for a short clip · runs without freezing the site</div>
        </div>
        <input type="file" id="f" accept="image/*" style="display:none">
        <input type="file" id="fv" accept="video/*" style="display:none">
        <img id="prev">
        <video id="prevv" controls style="max-width:100%;max-height:320px;border-radius:14px;margin-top:18px;display:none"></video>
        <div id="result"></div>
    </div>
<script>
const $=id=>document.getElementById(id);
$('f').onchange=e=>{if(e.target.files[0])analyze(e.target.files[0]);};
const drop=$('drop');
['dragover','dragenter'].forEach(ev=>drop.addEventListener(ev,e=>{e.preventDefault();drop.style.borderColor='#0a2a5e';}));
['dragleave','drop'].forEach(ev=>drop.addEventListener(ev,e=>{e.preventDefault();drop.style.borderColor='#d5dde8';}));
drop.addEventListener('drop',e=>{if(e.dataTransfer.files[0])analyze(e.dataTransfer.files[0]);});
async function analyze(file){
    $('prevv').style.display='none';
    $('prev').src=URL.createObjectURL(file);$('prev').style.display='block';
    $('result').style.display='block';$('result').innerHTML='<div style="text-align:center;color:#94a3b8">Analyzing frequency spectrum…</div>';
    const fd=new FormData();fd.append('file',file);
    try{
        const res=await fetch('/api/deepfake/analyze',{method:'POST',body:fd});
        const d=await res.json();
        if(d.error){$('result').innerHTML=`<div style="color:#fca5a5;text-align:center">${d.error}</div>`;return;}
        const pct=Math.round(d.fake_probability*100);
        const col=pct>60?'#ef4444':pct>35?'#f59e0b':'#22c55e';
        $('result').innerHTML=`
            <div class="verdict" style="color:${col}">${d.verdict}</div>
            <div class="gauge"><div style="width:${pct}%;background:${col}"></div></div>
            <div style="text-align:center;color:#94a3b8;margin-bottom:14px">${pct}% likely AI-generated</div>
            <div class="kv"><span class="k">Spectral slope</span><span>${d.spectral_slope}</span></div>
            <div class="kv"><span class="k">High-freq energy ratio</span><span>${d.high_freq_ratio}</span></div>
            <div class="kv"><span class="k">ViT classifier</span><span>${d.vit_label||'n/a'}</span></div>
            <div class="kv"><span class="k">Method</span><span>${d.method}</span></div>`;
    }catch(e){$('result').innerHTML=`<div style="color:#fca5a5">Error: ${e.message}</div>`;}
}

/* ---- VIDEO (DFDC-style) ---- */
$('fv').onchange=e=>{if(e.target.files[0])analyzeVideo(e.target.files[0]);};
const dropv=$('dropv');
['dragover','dragenter'].forEach(ev=>dropv.addEventListener(ev,e=>{e.preventDefault();dropv.style.borderColor='#0a2a5e';}));
['dragleave','drop'].forEach(ev=>dropv.addEventListener(ev,e=>{e.preventDefault();dropv.style.borderColor='#d5dde8';}));
dropv.addEventListener('drop',e=>{if(e.dataTransfer.files[0])analyzeVideo(e.dataTransfer.files[0]);});
async function analyzeVideo(file){
    $('prev').style.display='none';
    $('prevv').src=URL.createObjectURL(file);$('prevv').style.display='block';
    $('result').style.display='block';
    $('result').innerHTML='<div style="text-align:center;color:#94a3b8">Sampling frames &amp; scoring faces… this can take ~30–60s on CPU. The rest of the app stays usable.</div>';
    const fd=new FormData();fd.append('file',file);
    try{
        const res=await fetch('/api/deepfake/analyze-video',{method:'POST',body:fd});
        const d=await res.json();
        if(d.error){$('result').innerHTML=`<div style="color:#fca5a5;text-align:center">${d.error}</div>`;return;}
        if(d.fake_probability===null){
            $('result').innerHTML=`<div class="verdict" style="color:#94a3b8">${d.verdict}</div>
                <div style="text-align:center;color:#94a3b8;font-size:.9rem">${d.note||''}</div>
                <div class="kv"><span class="k">Frames analyzed</span><span>${d.frames_analyzed}</span></div>
                <div class="kv"><span class="k">Faces found</span><span>${d.faces_found}</span></div>`;
            return;
        }
        const pct=Math.round(d.fake_probability*100);
        const col=pct>60?'#ef4444':pct>35?'#f59e0b':'#22c55e';
        const bars=(d.timeline||[]).map(fr=>{
            const p=Math.round(fr.prob*100);
            const c=fr.prob>0.6?'#ef4444':fr.prob>0.4?'#f59e0b':'#22c55e';
            const op=fr.face?1:0.3;
            return `<div title="t=${fr.t}s · ${p}%${fr.face?'':' (no face)'}" style="flex:1;height:${Math.max(6,p*0.5)}px;background:${c};opacity:${op};border-radius:2px"></div>`;
        }).join('');
        $('result').innerHTML=`
            <div class="verdict" style="color:${col}">${d.verdict}</div>
            <div class="gauge"><div style="width:${pct}%;background:${col}"></div></div>
            <div style="text-align:center;color:#94a3b8;margin-bottom:14px">${pct}% deepfake likelihood · confidence ${Math.round(d.confidence*100)}%</div>
            <div style="font-size:.7rem;color:#94a3b8;margin-bottom:4px">Per-frame timeline (faded = no face)</div>
            <div style="display:flex;gap:2px;align-items:flex-end;height:60px;background:#f8fafc;border-radius:8px;padding:6px">${bars}</div>
            <div class="kv" style="margin-top:12px"><span class="k">Frames analyzed</span><span>${d.frames_analyzed} (${d.faces_found} with a face)</span></div>
            <div class="kv"><span class="k">Suspicious frames (&gt;62%)</span><span>${d.suspicious_frames}</span></div>
            <div class="kv"><span class="k">Most suspicious moment</span><span>t=${d.peak.t}s · ${Math.round(d.peak.prob*100)}%</span></div>
            <div class="kv"><span class="k">Clip duration</span><span>${d.duration_s}s</span></div>
            <div class="kv"><span class="k">Method</span><span>${d.method}</span></div>`;
    }catch(e){$('result').innerHTML=`<div style="color:#fca5a5">Error: ${e.message}</div>`;}
}
</script>
</body>
</html>
    """


# ==================== Investigation Timeline ====================
@router.get("/timeline", response_class=HTMLResponse)
async def timeline_page():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Investigation Timeline – Nepal Police</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); }
        """ + NAV_CSS + """
        .wrap { max-width: 860px; margin: 0 auto; padding: 40px 24px 80px; }
        h1 { font-size: 2rem; font-weight: 800; color: var(--np-navy); margin-bottom: 8px; letter-spacing: -1px; display: flex; align-items: center; gap: 12px; }
        .sub { color: var(--np-muted); margin-bottom: 32px; font-size: 0.95rem; font-weight: 500; line-height: 1.5; }
        
        .bar { display: flex; gap: 12px; margin-bottom: 32px; }
        .bar input { 
            flex: 1; padding: 14px 20px; border: 1px solid var(--np-line); border-radius: 12px; 
            font-size: 1rem; color: var(--np-text); outline: none; background: white; font-weight: 600;
            transition: all 0.2s;
        }
        .bar input:focus { border-color: var(--np-navy); box-shadow: 0 0 0 3px rgba(10, 42, 94, 0.1); }
        .bar button { 
            background: var(--np-navy); color: white; border: none; border-radius: 12px; 
            padding: 14px 28px; font-weight: 800; cursor: pointer; text-transform: uppercase; 
            letter-spacing: 1px; transition: all 0.15s; font-size: 0.9rem;
        }
        .bar button:hover { background: #123e86; transform: translateY(-1px); box-shadow: 0 4px 12px rgba(10, 42, 94, 0.2); }
        
        .subjcard { 
            background: white; border: 1px solid var(--np-line); border-left: 5px solid var(--np-red); 
            border-radius: 16px; padding: 24px; margin-bottom: 32px; box-shadow: var(--np-shadow); 
        }
        .subjcard .nm { font-size: 1.4rem; font-weight: 800; color: var(--np-navy); letter-spacing: -0.5px; }
        .subjcard .meta { color: var(--np-muted); font-size: 0.9rem; margin-top: 6px; font-weight: 500; }
        
        .tl { position: relative; padding-left: 48px; }
        .tl::before { content: ""; position: absolute; left: 15px; top: 12px; bottom: 12px; width: 3px; background: #e2e8f0; border-radius: 4px; }
        
        .ev { position: relative; margin-bottom: 32px; }
        .ev .dot { 
            position: absolute; left: -43px; top: 0; width: 36px; height: 36px; border-radius: 50%; 
            background: white; border: 3px solid var(--np-navy); display: flex; align-items: center; 
            justify-content: center; font-size: 1.1rem; box-shadow: 0 4px 6px rgba(0,0,0,0.05); z-index: 2;
        }
        .ev.wanted .dot, .ev.breach .dot { border-color: var(--np-red); color: var(--np-red); }
        .ev.missing .dot { border-color: #f59e0b; color: #f59e0b; }
        
        .ev .card { 
            background: white; border: 1px solid var(--np-line); border-radius: 16px; 
            padding: 20px 24px; box-shadow: 0 1px 3px rgba(0,0,0,0.05); transition: all 0.2s; 
        }
        .ev .card:hover { transform: translateX(4px); border-color: var(--np-navy); }
        
        .ev .top { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
        .ev .title { font-weight: 800; color: var(--np-navy); font-size: 1.05rem; }
        .ev .date { font-family: 'JetBrains Mono', monospace; font-size: 0.75rem; color: var(--np-muted); font-weight: 600; }
        
        .ev .detail { color: #334155; font-size: 0.95rem; margin-bottom: 16px; line-height: 1.6; }
        
        .ev .foot { display: flex; gap: 8px; flex-wrap: wrap; }
        .ev .pill { 
            font-size: 0.65rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.5px; 
            padding: 4px 12px; border-radius: 20px; background: #f1f5f9; color: var(--np-muted); 
            border: 1px solid var(--np-line);
        }
        .ev .pill.approved { background: #ecfdf5; color: #15803d; border-color: #bbf7d0; }
        .ev .pill.pending { background: #fffbeb; color: #b45309; border-color: #fde68a; }
        
        .empty { text-align: center; color: var(--np-muted); padding: 80px 20px; font-weight: 500; font-size: 1rem; }
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/timeline"]').classList.add('active');</script>
    <div class="wrap">
        <h1><i class="fas fa-timeline"></i> Investigation Timeline</h1>
        <div class="sub">Chronological reconstruction of every recorded event for a subject — registry, field operations, OSINT &amp; threat intel.</div>
        <div class="bar">
            <input id="q" placeholder="Name, National ID, or phone number…" autofocus>
            <button onclick="go()">Build Timeline</button>
        </div>
        <div id="out"></div>
    </div>
<script>
const $=id=>document.getElementById(id);
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
const params=new URLSearchParams(location.search);
if(params.get('q')){$('q').value=params.get('q');go();}
$('q').addEventListener('keypress',e=>{if(e.key==='Enter')go();});
async function go(){
    const q=$('q').value.trim(); if(!q)return;
    history.replaceState(null,'','/timeline?q='+encodeURIComponent(q));
    $('out').innerHTML='<div class="empty">Reconstructing timeline…</div>';
    try{
        const d=await (await fetch('/api/timeline?q='+encodeURIComponent(q))).json();
        const s=d.subject||{};
        let html=`<div class="subjcard"><div class="nm">${esc(s.name||'Unknown subject')}</div>
            <div class="meta">${s.id?('National ID '+esc(s.id)):''}${s.phone?(' · '+esc(s.phone)):''}${s.district?(' · '+esc(s.district)):''} · ${d.count} event(s)</div></div>`;
        if(!d.events||!d.events.length){
            html+='<div class="empty">No timeline events recorded yet for this subject.<br>Events appear as officers flag the subject, OSINT is catalogued, or threats are detected.</div>';
            $('out').innerHTML=html; return;
        }
        html+='<div class="tl">';
        d.events.forEach(e=>{
            const cls=(e.title||'').toLowerCase().includes('wanted')?'wanted':e.type;
            const state=e.state?`<span class="pill ${esc(e.state)}">${esc(e.state)}</span>`:'';
            const actor=e.actor?`<span class="pill">${esc(e.actor)}</span>`:'';
            html+=`<div class="ev ${esc(cls)}"><div class="dot">${e.icon||'•'}</div>
                <div class="card"><div class="top"><span class="title">${esc(e.title)}</span><span class="date">${esc(e.date)}</span></div>
                ${e.detail?`<div class="detail">${esc(e.detail)}</div>`:''}
                <div class="foot"><span class="pill src">${esc(e.source)}</span>${actor}${state}</div></div></div>`;
        });
        html+='</div>';
        $('out').innerHTML=html;
    }catch(err){$('out').innerHTML='<div class="empty">Error building timeline: '+esc(err.message)+'</div>';}
}
</script>
</body>
</html>
    """


# ==================== Admin Panel — add registry data ====================
@router.get("/admin", response_class=HTMLResponse)
async def admin_page():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Admin — Add Registry Data · Nepal Police</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); }
        """ + NAV_CSS + """
        .wrap { max-width: 1000px; margin: 0 auto; padding: 40px 24px 80px; }
        h1 { font-size: 2rem; font-weight: 800; color: var(--np-navy); margin-bottom: 8px; letter-spacing: -1px; }
        .sub { color: var(--np-muted); margin-bottom: 32px; font-size: 0.95rem; font-weight: 500; }
        .grid { display: grid; grid-template-columns: 280px 1fr; gap: 24px; }
        @media(max-width: 800px) { .grid { grid-template-columns: 1fr; } }
        
        .card { background: white; border: 1px solid var(--np-line); border-radius: var(--np-radius); padding: 24px; box-shadow: var(--np-shadow); }
        .photo-card { text-align: center; }
        .photo-drop { 
            width: 100%; aspect-ratio: 3/4; border: 2px dashed var(--np-line); border-radius: 16px; 
            display: flex; flex-direction: column; align-items: center; justify-content: center; 
            color: var(--np-muted); cursor: pointer; overflow: hidden; background: #f8fafc;
            transition: all 0.2s;
        }
        .photo-drop:hover { border-color: var(--np-navy); background: rgba(10, 42, 94, 0.02); }
        .photo-drop img { width: 100%; height: 100%; object-fit: cover; }
        .photo-drop i { font-size: 2.5rem; margin-bottom: 12px; color: var(--np-navy); }
        .photo-note { font-size: 0.75rem; color: var(--np-muted); margin-top: 12px; font-weight: 500; }
        
        label.fl { display: block; font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.5px; color: var(--np-muted); margin: 0 0 6px 4px; font-weight: 800; }
        .row { display: grid; gap: 16px; margin-bottom: 16px; }
        .r3 { grid-template-columns: 1fr 1fr 1fr; }
        .r2 { grid-template-columns: 1fr 1fr; }
        @media(max-width: 600px) { .r3, .r2 { grid-template-columns: 1fr; } }
        
        input, select { 
            width: 100%; padding: 12px 14px; border: 1px solid var(--np-line); border-radius: 10px; 
            font-size: 0.95rem; color: var(--np-text); background: white; font-family: inherit;
            transition: 0.15s; outline: none;
        }
        input:focus, select:focus { border-color: var(--np-navy); box-shadow: 0 0 0 3px rgba(10, 42, 94, 0.1); }
        
        .sec { 
            font-size: 0.8rem; font-weight: 800; color: var(--np-navy); text-transform: uppercase; 
            letter-spacing: 1px; margin: 8px 0 16px; padding-bottom: 8px; border-bottom: 2px solid #f1f5f9; 
            display: flex; align-items: center; gap: 8px;
        }
        
        .submit { 
            width: 100%; background: var(--np-navy); color: white; border: none; border-radius: 12px; 
            padding: 16px; font-weight: 800; font-size: 1rem; cursor: pointer; margin-top: 8px; 
            display: flex; align-items: center; justify-content: center; gap: 10px; transition: all 0.15s;
        }
        .submit:hover { background: #123e86; transform: translateY(-1px); box-shadow: 0 4px 12px rgba(10, 42, 94, 0.2); }
        .submit:disabled { opacity: 0.5; cursor: not-allowed; transform: none; box-shadow: none; }
        
        #msg { margin-top: 20px; }
        .ok { background: #ecfdf5; border: 1px solid #bbf7d0; color: #15803d; padding: 16px; border-radius: 12px; font-size: 0.9rem; font-weight: 600; }
        .warn { background: #fffbeb; border: 1px solid #fde68a; color: #b45309; padding: 12px 16px; border-radius: 10px; font-size: 0.85rem; margin-top: 12px; font-weight: 500; }
        
        .recent { margin-top: 32px; }
        .recent h3 { font-size: 0.9rem; color: var(--np-navy); margin-bottom: 12px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.5px; }
        .ritem { 
            display: flex; justify-content: space-between; background: white; border: 1px solid var(--np-line); 
            border-radius: 10px; padding: 12px 16px; margin-bottom: 8px; font-size: 0.9rem; font-weight: 600;
        }
        .ritem .id { font-family: 'JetBrains Mono', monospace; color: var(--np-muted); font-size: 0.75rem; }
        
        .spin { display: inline-block; width: 18px; height: 18px; border: 3px solid rgba(255,255,255,0.3); border-top-color: white; border-radius: 50%; animation: sp 0.8s linear infinite; }
        @keyframes sp { to { transform: rotate(360deg); } }
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/admin"]').classList.add('active');</script>
    <div class="wrap">
        <h1><i class="fas fa-database"></i> Add Registry Data</h1>
        <div class="sub">Enrol a new citizen / suspect, or search an existing member to edit. A clear front-facing photo is computed into a face signature so the person becomes recognisable on CCTV and the mobile app instantly.</div>
        <div class="card" style="margin-bottom:16px">
            <div class="sec" style="margin-top:0"><i class="fas fa-microchip"></i> Face Recognition Engine</div>
            <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end">
                <div style="flex:1;min-width:160px"><label class="fl">Engine</label>
                    <select id="feEngine" onchange="feToggleModel()">
                        <option value="insightface">InsightFace (default)</option>
                        <option value="deepface">DeepFace — YOLO</option>
                    </select>
                </div>
                <div id="feModelWrap" style="flex:1;min-width:160px;display:none"><label class="fl">Recognition model</label>
                    <select id="feModel">
                        <option>ArcFace</option><option>Facenet512</option><option>Facenet</option>
                        <option>VGG-Face</option><option>SFace</option>
                    </select>
                </div>
                <button type="button" class="submit" style="width:auto;margin:0;padding:12px 20px" onclick="feApply()"><i class="fas fa-bolt"></i> Apply</button>
                <button type="button" class="submit" style="width:auto;margin:0;padding:12px 18px;background:#475569" onclick="feRebuild()"><i class="fas fa-arrows-rotate"></i> Rebuild encodings</button>
            </div>
            <div id="feStatus" style="margin-top:12px;font-size:.85rem;color:#64748b"></div>
        </div>
        <script>
        async function feLoad(){
            try{
                const r=await fetch('/api/admin/face-engine'); const d=await r.json();
                document.getElementById('feEngine').value=d.active_engine;
                if(d.active_model) document.getElementById('feModel').value=d.active_model;
                feToggleModel();
                const ready=d.ready?'<span style="color:#15803d">ready</span>':'<span style="color:#b45309">not ready</span>';
                document.getElementById('feStatus').innerHTML=
                    `Active: <b>${d.active_engine}${d.active_model? ' · '+d.active_model:''}</b> — ${ready} · ${d.encoding_count} encodings · ${d.watchlist_count} on watchlist`;
            }catch(e){ document.getElementById('feStatus').textContent='Could not load engine status.'; }
        }
        function feToggleModel(){
            document.getElementById('feModelWrap').style.display =
                document.getElementById('feEngine').value==='deepface' ? '' : 'none';
        }
        async function feApply(){
            const engine=document.getElementById('feEngine').value;
            const model=document.getElementById('feModel').value;
            document.getElementById('feStatus').textContent='Switching engine (DeepFace may load TensorFlow/YOLO weights — can take a minute)…';
            const fd=new FormData(); fd.append('engine',engine); fd.append('model',model);
            try{
                const r=await fetch('/api/admin/face-engine',{method:'POST',body:fd}); const d=await r.json();
                if(d.error) document.getElementById('feStatus').innerHTML='⚠️ '+d.error;
                await feLoad();
            }catch(e){ document.getElementById('feStatus').textContent='Switch failed: '+e; }
        }
        async function feRebuild(){
            if(!confirm('Rebuild face encodings for the active engine from enrolled photos? This runs in the background.')) return;
            const r=await fetch('/api/admin/face-engine/rebuild',{method:'POST'}); const d=await r.json();
            alert(d.message||'Rebuild started');
            setTimeout(feLoad, 3000);
        }
        feLoad();
        </script>
        <div class="card" style="margin-bottom:16px;display:flex;gap:10px;align-items:center">
            <i class="fas fa-user-pen" style="color:#0a2a5e"></i>
            <input id="editSearch" placeholder="Edit existing member — search by name or ID" style="flex:1" onkeydown="if(event.key==='Enter'){event.preventDefault();doEditSearch();}">
            <button type="button" class="submit" style="width:auto;margin:0;padding:12px 18px" onclick="doEditSearch()"><i class="fas fa-magnifying-glass"></i></button>
        </div>
        <div id="editResults"></div>
        <div id="editBanner" style="display:none;background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;padding:12px 15px;border-radius:12px;margin-bottom:14px;font-weight:600;font-size:.9rem"></div>
        <form id="f" onsubmit="return submitForm(event)">
        <div class="grid">
            <div>
                <div class="card photo-card">
                    <div class="photo-drop" id="drop" onclick="document.getElementById('photo').click()">
                        <i class="fas fa-camera"></i><div>Add Photo</div>
                    </div>
                    <input type="file" id="photo" accept="image/*" style="display:none">
                    <div class="photo-note">JPG/PNG · face must be clearly visible for recognition</div>
                </div>
            </div>
            <div class="card">
                <div class="sec">Identity</div>
                <div class="row r3">
                    <div><label class="fl">First Name</label><input id="first_name" required></div>
                    <div><label class="fl">Middle Name</label><input id="middle_name"></div>
                    <div><label class="fl">Last Name</label><input id="last_name" required></div>
                </div>
                <div class="row r3">
                    <div><label class="fl">Father First</label><input id="father_first_name"></div>
                    <div><label class="fl">Father Middle</label><input id="father_middle_name"></div>
                    <div><label class="fl">Father Last</label><input id="father_last_name"></div>
                </div>
                <div class="row r3">
                    <div><label class="fl">DOB (BS)</label><input id="dob_np" placeholder="2050-01-15"></div>
                    <div><label class="fl">Phone</label><input id="phone" placeholder="98XXXXXXXX"></div>
                    <div><label class="fl">District</label><input id="district" placeholder="Kathmandu"></div>
                </div>
                <div class="sec">Records</div>
                <div class="row r2">
                    <div><label class="fl">Citizenship No.</label><input id="citizenship_no" placeholder="27-1-99-12345"></div>
                    <div><label class="fl">National ID (blank = auto)</label><input id="applicant_id" placeholder="auto-generated"></div>
                </div>
                <div class="row r2">
                    <div><label class="fl">Case Number</label><input id="case_number" placeholder="CR-2026-001"></div>
                    <div><label class="fl">Watchlist Status</label>
                        <select id="status">
                            <option value="none">None</option>
                            <option value="wanted">Wanted</option>
                            <option value="missing">Missing</option>
                        </select>
                    </div>
                </div>
                <button class="submit" id="sb" type="submit"><i class="fas fa-floppy-disk"></i> Add to Registry</button>
                <div id="msg"></div>
            </div>
        </div>
        </form>
        <div class="recent"><h3><i class="fas fa-clock-rotate-left"></i> Recently Added</h3><div id="recent"></div></div>
    </div>
<script>
const $=id=>document.getElementById(id);
let photoFile=null, editId=null;
const FIELDS=['first_name','middle_name','last_name','father_first_name','father_middle_name','father_last_name','dob_np','phone','citizenship_no','district','case_number'];
$('photo').addEventListener('change',e=>{const f=e.target.files[0];if(!f)return;photoFile=f;const d=$('drop');d.innerHTML='';const img=new Image();img.src=URL.createObjectURL(f);d.appendChild(img);});
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function resetForm(){editId=null;$('f').reset();photoFile=null;$('drop').innerHTML='<i class="fas fa-camera"></i><div>Add Photo</div>';$('editBanner').style.display='none';$('sb').innerHTML='<i class="fas fa-floppy-disk"></i> Add to Registry';}
function cancelEdit(){resetForm();$('msg').innerHTML='';$('editResults').innerHTML='';}

async function doEditSearch(){
    const q=$('editSearch').value.trim(); if(!q) return;
    const r=await fetch('/api/admin/search?q='+encodeURIComponent(q)); const d=await r.json();
    const res=$('editResults');
    if(!d.results||!d.results.length){res.innerHTML='<div style="color:#94a3b8;font-size:.85rem;margin-bottom:14px">No member found.</div>';return;}
    res.innerHTML='<div class="card" style="margin-bottom:16px">'+d.results.map(c=>`<div class="ritem"><span>${esc(c.name||'Unknown')}${c.district?(' · '+esc(c.district)):''}</span><span><span class="id">ID ${esc(c.id)}</span> <a style="color:#0a2a5e;font-weight:800;cursor:pointer;margin-left:12px" onclick="loadForEdit('${esc(c.id)}')">Edit &rarr;</a></span></div>`).join('')+'</div>';
}
async function loadForEdit(id){
    const r=await fetch('/api/admin/get?id='+encodeURIComponent(id)); const d=await r.json();
    if(!d.found){$('msg').innerHTML='<div class="warn">Member not found.</div>';return;}
    const rec=d.record;
    FIELDS.forEach(k=>{$(k).value=(rec[k]&&rec[k]!=='None')?rec[k]:'';});
    $('applicant_id').value=rec.id||id;
    $('status').value=(rec.status&&rec.status!=='None')?rec.status:'none';
    editId=String(rec.id||id);
    $('editBanner').style.display='block';
    $('editBanner').innerHTML='<i class="fas fa-pen"></i> Editing ID <b>'+esc(editId)+'</b>'+(d.has_photo?' · has photo':' · no photo yet')+' — update fields and/or add a new photo, then Save. <a style="cursor:pointer;text-decoration:underline;margin-left:6px" onclick="cancelEdit()">Cancel</a>';
    $('sb').innerHTML='<i class="fas fa-floppy-disk"></i> Save Changes';
    $('editResults').innerHTML=''; $('msg').innerHTML=''; window.scrollTo({top:0,behavior:'smooth'});
}
async function submitForm(ev){
    ev.preventDefault();
    const sb=$('sb');sb.disabled=true;sb.innerHTML='<span class="spin"></span> Saving…';
    const fd=new FormData();
    FIELDS.concat('applicant_id').forEach(k=>fd.append(k,$(k).value));
    fd.append('status',$('status').value);
    if(photoFile)fd.append('file',photoFile);
    const url=editId?'/api/admin/edit':'/api/admin/citizen';
    try{
        const r=await fetch(url,{method:'POST',body:fd});
        const d=await r.json();
        if(!d.success){$('msg').innerHTML='<div class="warn">'+esc(d.error||'Failed')+'</div>';}
        else{
            const verb=editId?'Updated':'Added';
            let h='<div class="ok"><b><i class="fas fa-circle-check"></i> '+verb+' '+esc(d.name)+'</b> — National ID <b>'+esc(d.id)+'</b>.';
            h+= d.face_enrolled ? '<br>✅ Face '+(editId?'updated':'enrolled')+' — recognisable on CCTV & the mobile app now.' : '';
            h+= d.watchlisted ? '<br>🚨 On watchlist ('+$('status').value+').' : '';
            h+='</div>';
            if(!d.face_enrolled && d.face_error){h+='<div class="warn">'+esc(d.face_error)+'</div>';}
            else if(!editId && !photoFile){h+='<div class="warn">No photo added — face recognition won\\'t work for this person until you add one (use Edit).</div>';}
            resetForm();
            $('msg').innerHTML=h;
            loadRecent();
        }
    }catch(e){$('msg').innerHTML='<div class="warn">Error: '+esc(e.message)+'</div>';}
    sb.disabled=false; if(!editId) sb.innerHTML='<i class="fas fa-floppy-disk"></i> Add to Registry';
    return false;
}
async function loadRecent(){
    try{const r=await fetch('/api/admin/recent?limit=12');const d=await r.json();
        $('recent').innerHTML=(d.results||[]).map(c=>{const nm=[c.first_name,c.middle_name,c.last_name].filter(Boolean).join(' ');return `<div class="ritem"><span>${esc(nm||'Unknown')}${c.district?(' · '+esc(c.district)):''}</span><span><span class="id">ID ${esc(c.id)}</span> <a style="color:#0a2a5e;font-weight:800;cursor:pointer;margin-left:12px" onclick="loadForEdit('${esc(c.id)}')">Edit &rarr;</a></span></div>`;}).join('')||'<div style="color:#94a3b8;font-size:.85rem">None yet.</div>';
    }catch(e){}
}
loadRecent();
</script>
</body>
</html>
    """


# ==================== Organisation Management ====================
@router.get("/org", response_class=HTMLResponse)
async def org_page():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Organisation — Nepal Police</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Inter', sans-serif; background: var(--np-bg); color: var(--np-text); }
        """ + NAV_CSS + """
        .wrap { max-width: 1100px; margin: 0 auto; padding: 40px 24px 80px; }
        h1 { font-size: 2rem; font-weight: 800; color: var(--np-navy); margin-bottom: 8px; letter-spacing: -1px; }
        .sub { color: var(--np-muted); margin-bottom: 32px; font-size: 0.95rem; font-weight: 500; line-height: 1.5; }
        .cols { display: grid; grid-template-columns: 360px 1fr; gap: 32px; }
        @media(max-width: 820px) { .cols { grid-template-columns: 1fr; } }
        
        .card { background: white; border: 1px solid var(--np-line); border-radius: var(--np-radius); padding: 24px; margin-bottom: 24px; box-shadow: var(--np-shadow); }
        .card h3 { font-size: 0.9rem; color: var(--np-navy); margin-bottom: 16px; text-transform: uppercase; letter-spacing: 1px; font-weight: 800; border-bottom: 2px solid #f1f5f9; padding-bottom: 12px; display: flex; align-items: center; gap: 10px; }
        
        label { display: block; font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.5px; color: var(--np-muted); margin: 0 0 6px 4px; font-weight: 800; }
        input, select { 
            width: 100%; padding: 12px 14px; border: 1px solid var(--np-line); border-radius: 10px; 
            font-size: 0.95rem; margin-bottom: 16px; font-family: inherit; background: white; color: var(--np-text);
            transition: 0.15s; outline: none;
        }
        input:focus, select:focus { border-color: var(--np-navy); box-shadow: 0 0 0 3px rgba(10, 42, 94, 0.1); }
        
        .btn { 
            width: 100%; background: var(--np-navy); color: white; border: none; border-radius: 12px; 
            padding: 14px; font-weight: 800; cursor: pointer; transition: all 0.15s; text-transform: uppercase; letter-spacing: 1px;
        }
        .btn:hover { background: #123e86; transform: translateY(-1px); box-shadow: 0 4px 12px rgba(10, 42, 94, 0.2); }
        .btn.red { background: var(--np-red); }
        
        .area { background: white; border: 1px solid var(--np-line); border-radius: 16px; padding: 20px; margin-bottom: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }
        .area-h { display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #f1f5f9; padding-bottom: 12px; margin-bottom: 12px; }
        .area-h b { color: var(--np-navy); font-size: 1.1rem; font-weight: 800; }
        
        .sup { border-left: 4px solid #16a34a; padding: 12px 16px; margin: 12px 0; background: #f8fafc; border-radius: 0 12px 12px 0; }
        .sup-h { font-weight: 800; color: #16a34a; display: flex; justify-content: space-between; align-items: center; font-size: 0.95rem; }
        
        .field-o { display: flex; justify-content: space-between; align-items: center; font-size: 0.9rem; padding: 8px 0 8px 20px; color: var(--np-text); border-top: 1px dashed var(--np-line); }
        .pid { font-family: 'JetBrains Mono', monospace; color: var(--np-muted); font-size: 0.75rem; font-weight: 600; }
        
        .del { background: #fef2f2; color: #dc2626; border: 1px solid #fee2e2; border-radius: 8px; padding: 4px 10px; font-size: 0.7rem; font-weight: 800; cursor: pointer; transition: 0.15s; }
        .del:hover { background: #fee2e2; }
        
        .badge { font-size: 0.6rem; font-weight: 800; text-transform: uppercase; padding: 2px 8px; border-radius: 6px; color: white; background: #16a34a; margin-left: 8px; letter-spacing: 0.5px; }
        .empty { color: var(--np-muted); font-size: 0.9rem; padding: 20px 0; text-align: center; font-weight: 500; }
        #msg { margin-top: 12px; font-size: 0.85rem; font-weight: 600; }
        .ok { color: #16a34a; } .err { color: #dc2626; }
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/org"]').classList.add('active');</script>
    <div class="wrap">
        <h1><i class="fas fa-sitemap"></i> Organisation</h1>
        <div class="sub">Build the chain of command: create an Area → assign an Area Supervisor → add Field Officers under them. Field officers' status requests route to their supervisor for approval.</div>
        <div class="cols">
            <div>
                <div class="card">
                    <h3><i class="fas fa-map-location-dot"></i> New Area</h3>
                    <label>Area / Command name</label>
                    <input id="areaName" placeholder="e.g. Chitwan District">
                    <button class="btn" onclick="addArea()">Add Area</button>
                </div>
                <div class="card">
                    <h3><i class="fas fa-user-plus"></i> New Officer</h3>
                    <label>Role</label>
                    <select id="role" onchange="roleChange()">
                        <option value="field_officer">Field Officer</option>
                        <option value="area_supervisor">Area Supervisor</option>
                    </select>
                    <label>Full name</label><input id="oName" placeholder="Const. Ramesh Karki">
                    <label>Rank</label><input id="oRank" placeholder="Police Constable">
                    <label>Police ID (login)</label><input id="oId" placeholder="e.g. 60012">
                    <label>Password</label><input id="oPass" placeholder="set a password">
                    <div id="areaWrap"><label>Area</label><select id="oArea"></select></div>
                    <div id="supWrap"><label>Reports to (Supervisor)</label><select id="oSup"></select></div>
                    <button class="btn" onclick="addOfficer()">Add Officer</button>
                    <div id="msg"></div>
                </div>
            </div>
            <div>
                <h3 style="color:#0a2a5e;margin-bottom:12px"><i class="fas fa-diagram-project"></i> Chain of Command</h3>
                <div id="tree"><div class="empty">Loading…</div></div>
            </div>
        </div>
    </div>
<script>
const $=id=>document.getElementById(id);
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function roleChange(){const f=$('role').value==='field_officer';$('supWrap').style.display=f?'block':'none';}
async function loadOptions(){
    const d=await (await fetch('/api/org/options')).json();
    $('oArea').innerHTML=(d.areas||[]).map(a=>`<option value="${esc(a.id)}">${esc(a.name)}</option>`).join('');
    $('oSup').innerHTML=(d.supervisors||[]).map(s=>`<option value="${esc(s.id)}">${esc(s.name)} — ${esc(s.area_name||'—')}</option>`).join('')||'<option value="">(no supervisors yet)</option>';
}
async function loadTree(){
    const d=await (await fetch('/api/org/tree')).json();const t=d.tree;
    let h='';
    (t.areas||[]).forEach(a=>{
        h+=`<div class="area"><div class="area-h"><b>${esc(a.name)} <span class="pid">${esc(a.id)}</span></b><button class="del" onclick="delArea('${esc(a.id)}')">Delete area</button></div>`;
        if(!a.supervisors.length)h+='<div class="empty">No supervisor assigned.</div>';
        a.supervisors.forEach(s=>{
            h+=`<div class="sup"><div class="sup-h"><span>${esc(s.name)} <span class="pid">${esc(s.id)}</span><span class="badge">Supervisor</span></span><button class="del" onclick="delOfficer('${esc(s.id)}')">Remove</button></div>`;
            if(!s.team.length)h+='<div class="empty" style="padding-left:16px">No field officers yet.</div>';
            s.team.forEach(f=>{h+=`<div class="field-o"><span>${esc(f.name)} <span class="pid">${esc(f.id)}</span></span><button class="del" onclick="delOfficer('${esc(f.id)}')">Remove</button></div>`;});
            h+='</div>';
        });
        h+='</div>';
    });
    if((t.unassigned||[]).length){h+='<div class="area"><div class="area-h"><b>Unassigned field officers</b></div>';t.unassigned.forEach(f=>{h+=`<div class="field-o"><span>${esc(f.name)} <span class="pid">${esc(f.id)}</span></span><button class="del" onclick="delOfficer('${esc(f.id)}')">Remove</button></div>`;});h+='</div>';}
    $('tree').innerHTML=h||'<div class="empty">No areas yet.</div>';
}
async function addArea(){
    const name=$('areaName').value.trim();if(!name)return;
    await fetch('/api/org/area',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name})});
    $('areaName').value='';loadOptions();loadTree();
}
async function addOfficer(){
    const body={police_id:$('oId').value.trim(),password:$('oPass').value,name:$('oName').value.trim(),rank:$('oRank').value.trim(),role:$('role').value,area_id:$('oArea').value,supervisor_id:$('role').value==='field_officer'?$('oSup').value:''};
    const d=await (await fetch('/api/org/officer',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
    if(!d.success){$('msg').innerHTML='<span class="err">'+esc(d.error||'Failed')+'</span>';return;}
    $('msg').innerHTML='<span class="ok">✅ Added '+esc(body.name)+' (ID '+esc(d.id)+'). They can now log in to the field app.</span>';
    ['oName','oRank','oId','oPass'].forEach(i=>$(i).value='');
    loadOptions();loadTree();
}
async function delOfficer(id){if(!confirm('Remove officer '+id+'?'))return;await fetch('/api/org/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({officer_id:id})});loadOptions();loadTree();}
async function delArea(id){if(!confirm('Delete area '+id+'? Officers will be unassigned.'))return;await fetch('/api/org/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({area_id:id})});loadOptions();loadTree();}
roleChange();loadOptions();loadTree();
</script>
</body>
</html>
    """


@router.get("/numbers", response_class=HTMLResponse)
async def number_search_page():
    """Dedicated subscriber-directory section: phone number -> name (and name -> numbers),
    backed by /api/phone/lookup. Self-contained page; safe for the UI owner to restyle."""
    return HTMLResponse("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Number Search — Nepal Police CRM</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <link rel="icon" href="/static/np_police_logo.png">
    <style>
        * { margin:0; padding:0; box-sizing:border-box; }
        body { font-family:'Inter',sans-serif; background:var(--np-bg); color:var(--np-text); }
        """ + NAV_CSS + """
        .wrap { max-width:1100px; margin:0 auto; padding:32px 24px 80px; }
        .head { background:white; border:1px solid var(--np-line); border-radius:var(--np-radius);
            padding:28px 32px; margin-bottom:24px; box-shadow:var(--np-shadow); display:flex;
            align-items:center; gap:20px; }
        .head .ico { width:56px; height:56px; border-radius:14px; background:var(--np-navy); color:white;
            display:flex; align-items:center; justify-content:center; font-size:1.5rem; flex-shrink:0; }
        .head h1 { font-size:1.5rem; font-weight:800; color:var(--np-navy); letter-spacing:-0.5px; }
        .head p { font-size:0.9rem; color:var(--np-muted); margin-top:4px; }
        .head .dir { margin-left:auto; text-align:right; }
        .head .dir .v { font-family:'JetBrains Mono',monospace; font-size:1.4rem; font-weight:700; color:var(--np-navy); }
        .head .dir .l { font-size:0.65rem; text-transform:uppercase; letter-spacing:0.5px; color:var(--np-muted); font-weight:700; }

        .sbar { background:white; border:1px solid var(--np-line); border-radius:var(--np-radius);
            padding:8px; display:flex; gap:8px; align-items:center; margin-bottom:14px; box-shadow:var(--np-shadow);
            transition:border-color .2s; }
        .sbar:focus-within { border-color:var(--np-navy); }
        .sbar i.lead { color:var(--np-muted); font-size:1.1rem; margin-left:14px; }
        .sbar input { flex:1; border:none; outline:none; font-size:1.05rem; padding:12px; background:transparent;
            font-family:'JetBrains Mono',monospace; color:var(--np-text); letter-spacing:0.5px; }
        .sbar input::placeholder { color:var(--np-muted); opacity:0.55; font-family:'Inter',sans-serif; letter-spacing:0; }
        .sbtn { background:var(--np-navy); color:white; border:none; padding:12px 26px; font-weight:700;
            cursor:pointer; font-size:0.8rem; border-radius:10px; text-transform:uppercase; letter-spacing:0.5px;
            display:inline-flex; align-items:center; gap:8px; transition:all .15s; }
        .sbtn:hover { background:#123e86; transform:translateY(-1px); }
        .modepill { display:inline-flex; align-items:center; gap:6px; font-size:0.75rem; font-weight:700;
            color:var(--np-muted); margin:0 0 24px 6px; }
        .modepill b { color:var(--np-navy); }

        .meta { font-size:0.8rem; color:var(--np-muted); font-weight:600; margin-bottom:14px;
            text-transform:uppercase; letter-spacing:0.5px; }
        .cards { display:grid; grid-template-columns:repeat(auto-fill,minmax(330px,1fr)); gap:16px; }
        .pc { background:white; border:1px solid var(--np-line); border-left:4px solid var(--np-muted);
            border-radius:var(--np-radius); padding:20px; box-shadow:var(--np-shadow); transition:all .2s; }
        .pc:hover { transform:translateY(-2px); box-shadow:0 10px 15px -3px rgba(0,0,0,0.1); }
        .pc.ok { border-left-color:#16a34a; }
        .pc.un { border-left-color:#d97706; }
        .pc .nm { font-weight:800; font-size:1.15rem; color:var(--np-navy); letter-spacing:-0.3px; }
        .pc .ph { font-family:'JetBrains Mono',monospace; font-size:1.05rem; color:var(--np-red); font-weight:600;
            margin:6px 0 14px; display:flex; align-items:center; gap:8px; }
        .pc .ph a { color:inherit; text-decoration:none; opacity:0.6; font-size:0.85rem; }
        .pc .ph a:hover { opacity:1; }
        .badge { display:inline-block; font-size:0.65rem; font-weight:800; text-transform:uppercase;
            letter-spacing:0.5px; padding:3px 9px; border-radius:100px; }
        .badge.ok { background:rgba(22,163,74,0.12); color:#15803d; }
        .badge.un { background:rgba(217,119,6,0.12); color:#b45309; }
        .reg { margin-top:14px; padding-top:12px; border-top:1px solid #f1f5f9; font-size:0.8rem; }
        .reg .rt { font-size:0.65rem; text-transform:uppercase; letter-spacing:0.5px; color:var(--np-muted);
            font-weight:800; margin-bottom:6px; }
        .reg .rrow { display:flex; justify-content:space-between; padding:3px 0; color:var(--np-text); }
        .reg .rrow .rn { font-weight:600; }
        .reg a.deep { display:inline-block; margin-top:8px; font-size:0.72rem; font-weight:700; color:var(--np-navy);
            text-decoration:none; }
        .reg a.deep:hover { text-decoration:underline; }
        .empty { padding:70px 20px; text-align:center; color:var(--np-muted); background:white;
            border:1px dashed var(--np-line); border-radius:var(--np-radius); }
        .empty i { font-size:2.6rem; margin-bottom:14px; opacity:0.3; }
        .note { font-size:0.75rem; color:var(--np-muted); margin-top:24px; padding:14px 18px; background:#fff;
            border:1px solid var(--np-line); border-radius:var(--np-radius); line-height:1.5; }
        @media(max-width:760px){ .head{flex-direction:column;text-align:center} .head .dir{margin:0} }
    </style>
</head>
<body>
    """ + NAV_BAR + """
    <script>document.querySelector('.nav-link[href="/numbers"]').classList.add('active');</script>
    <div class="wrap">
        <div class="head">
            <div class="ico"><i class="fas fa-phone-volume"></i></div>
            <div>
                <h1>Number Search</h1>
                <p>Reverse subscriber directory — resolve a phone number to a name, or find every number for a name.</p>
            </div>
            <div class="dir"><div class="v" id="dirSize">—</div><div class="l">Directory Records</div></div>
        </div>

        <div class="sbar">
            <i class="fas fa-magnifying-glass lead"></i>
            <input id="q" placeholder="Enter phone number (98XXXXXXXX) or a name…" autofocus>
            <button class="sbtn" onclick="run()"><i class="fas fa-bolt"></i> Lookup</button>
        </div>
        <div class="modepill"><i class="fas fa-circle-info"></i> Mode: <b id="mode">auto-detect</b> · numbers match with or without +977 / leading 0</div>

        <div id="results"></div>

        <div class="note"><i class="fas fa-triangle-exclamation"></i>
            Directory names are <b>UNVERIFIED intel</b> until a citizen-registry record corroborates them
            (matching number <i>and</i> a shared name word). Corroborated hits are marked
            <span class="badge ok">Verified</span>; everything else is <span class="badge un">Unverified</span>.</div>
    </div>

<script>
const $=id=>document.getElementById(id);
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function looksNumeric(q){ const d=q.replace(/\\D/g,''); return d.length>=5 && d.length>=q.trim().length-2; }

fetch('/api/phone/lookup?q=98&limit=1').then(r=>r.json()).then(d=>{
    if(typeof d.directory_size==='number') $('dirSize').textContent=d.directory_size.toLocaleString();
}).catch(()=>{});

$('q').addEventListener('input',()=>{ $('mode').textContent = !$('q').value.trim() ? 'auto-detect' : (looksNumeric($('q').value)?'number \\u2192 name':'name \\u2192 numbers'); });
$('q').addEventListener('keypress',e=>{ if(e.key==='Enter') run(); });

function card(r){
    const ok=!!r.verified;
    const wa = (r.phone_norm||'').length>=10 ? '977'+r.phone_norm.slice(-10) : (r.phone||'').replace(/\\D/g,'');
    let reg='';
    const rm=(r.registry_matches||[]);
    if(rm.length){
        reg='<div class="reg"><div class="rt">Registry match'+(rm.length>1?'es':'')+' ('+rm.length+')</div>'
          + rm.slice(0,3).map(c=>'<div class="rrow"><span class="rn">'+esc(c.name||c.full_name||'\\u2014')+'</span><span>'+esc(c.district||c.id||'')+'</span></div>').join('')
          + '<a class="deep" href="/?q='+encodeURIComponent(r.phone_norm||r.phone||'')+'">Open full dossier \\u2192</a></div>';
    }
    return '<div class="pc '+(ok?'ok':'un')+'">'
      + '<div class="nm">'+esc(r.full_name||'Unknown')+'</div>'
      + '<div class="ph">'+esc(r.phone||r.phone_norm||'')
      + (wa?' <a href="https://wa.me/'+wa+'" target="_blank" title="WhatsApp"><i class="fab fa-whatsapp"></i></a>':'')
      + '</div>'
      + '<span class="badge '+(ok?'ok':'un')+'">'+(ok?'Verified \\u00b7 registry corroborated':'Unverified intel')+'</span>'
      + reg + '</div>';
}

async function run(){
    const q=$('q').value.trim();
    const box=$('results');
    if(!q){ box.innerHTML=''; return; }
    box.innerHTML='<div class="empty"><i class="fas fa-spinner fa-spin"></i><div>Searching the subscriber directory…</div></div>';
    try{
        const d=await (await fetch('/api/phone/lookup?q='+encodeURIComponent(q)+'&limit=50')).json();
        if(typeof d.directory_size==='number') $('dirSize').textContent=d.directory_size.toLocaleString();
        const res=d.results||[];
        if(!res.length){
            box.innerHTML='<div class="empty"><i class="fas fa-phone-slash"></i><div>No subscriber record for <b>'+esc(q)+'</b>.</div></div>';
            return;
        }
        const verified=res.filter(r=>r.verified).length;
        box.innerHTML='<div class="meta">'+res.length+' result'+(res.length>1?'s':'')+' \\u00b7 '+verified+' registry-corroborated</div>'
            + '<div class="cards">'+res.map(card).join('')+'</div>';
    }catch(e){
        box.innerHTML='<div class="empty"><i class="fas fa-circle-exclamation"></i><div>Lookup failed. Is the service running?</div></div>';
    }
}

(function(){ const u=new URLSearchParams(location.search).get('q'); if(u){ $('q').value=u; run(); } })();
</script>
</body>
</html>
    """)
