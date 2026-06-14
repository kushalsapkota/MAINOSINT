"""
Nepal Police Field App — mobile PWA.
Served at /m. Officers log in with Police ID + password, then:
  - Identify Person  : camera/upload -> AI face recognition
  - Scan Vehicle     : camera/upload -> plate OCR -> registry lookup
Talks to the existing FastAPI backend; installable to a phone home screen.
"""
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse

router = APIRouter()


@router.get("/manifest.webmanifest")
async def manifest():
    return JSONResponse({
        "name": "Nepal Police Field",
        "short_name": "NP Field",
        "id": "/m",
        "scope": "/",
        "start_url": "/m",
        "description": "Nepal Police field intelligence — face ID, plate lookup, live GPS patrol, live alerts.",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#0a2a5e",
        "theme_color": "#0a2a5e",
        "icons": [
            {"src": "/static/np_police_logo.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/static/np_police_logo.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        ],
    })


@router.get("/m", response_class=HTMLResponse)
@router.get("/app", response_class=HTMLResponse)
@router.get("/mobile", response_class=HTMLResponse)
async def mobile_app():
    return HTMLResponse(MOBILE_HTML)


@router.get("/qr", response_class=HTMLResponse)
async def qr_page():
    return HTMLResponse(QR_HTML)


QR_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Connect Field App — Nepal Police</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Inter',sans-serif;background:#eef2f7;color:#0f172a;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:24px}
.card{background:#fff;border-radius:24px;box-shadow:0 20px 50px rgba(10,42,94,.15);max-width:560px;width:100%;overflow:hidden;border:1px solid #e2e8f0}
.head{background:linear-gradient(135deg,#0a2a5e,#123e86);color:#fff;padding:26px 28px;display:flex;align-items:center;gap:14px}
.head img{height:54px}
.head h1{font-size:1.25rem;font-weight:800}
.head .np{font-size:.85rem;opacity:.9;font-weight:600}
.body{padding:28px;text-align:center}
.qrbox{display:inline-block;padding:18px;background:#fff;border:3px solid #0a2a5e;border-radius:18px}
#qr{width:240px;height:240px}
.url{margin-top:18px;font-family:monospace;font-size:1.05rem;color:#0a2a5e;font-weight:700;word-break:break-all;background:#f1f5f9;padding:10px 14px;border-radius:10px}
.steps{text-align:left;margin-top:22px;font-size:.92rem;line-height:1.7;color:#334155}
.steps b{color:#0a2a5e}
.dl{display:inline-flex;align-items:center;gap:9px;margin-top:20px;background:#c8102e;color:#fff;padding:13px 22px;border-radius:12px;font-weight:700;text-decoration:none}
.note{margin-top:14px;font-size:.78rem;color:#94a3b8}
.badge{display:inline-block;background:#ecfdf5;color:#15803d;border:1px solid #bbf7d0;border-radius:20px;padding:4px 14px;font-size:.82rem;font-weight:700;margin-bottom:6px}
</style>
</head>
<body>
<div class="card">
    <div class="head">
        <img src="/static/np_police_logo.png" alt="Nepal Police">
        <div><div class="np">नेपाल प्रहरी · Field App</div><h1>Connect This Device</h1></div>
    </div>
    <div class="body">
        <span class="badge" id="badge">Detecting server…</span>
        <div class="qrbox"><div id="qr"></div></div>
        <div class="url" id="url">…</div>
        <div class="steps">
            <div><b>1.</b> Scan this QR with the <b>phone camera</b> (or open the link below).</div>
            <div><b>2.</b> The <b>Nepal Police Field</b> app opens — tap <b>Add to Home Screen</b> to install it like a native app.</div>
            <div><b>3.</b> Log in with your Police ID, then allow <b>Location</b> &amp; <b>Notifications</b>.</div>
        </div>
        <a class="dl" id="openBtn" href="/m"><i class="fas fa-mobile-screen-button"></i> Open Field App</a>
        <a class="dl" id="apkBtn" href="#" style="display:none;background:#0a2a5e"><i class="fab fa-android"></i> Download Android APK</a>
        <div class="note">Installs as a full-screen app with <b>live GPS</b>, <b>live wanted/missing alerts</b> and <b>push notifications</b> from the command panel — no Play Store needed.</div>
    </div>
</div>
<script>
fetch('/api/server-info').then(r=>r.json()).then(d=>{
    const appUrl=d.app_url||((d.url||'')+'/m');
    document.getElementById('url').textContent=appUrl;
    document.getElementById('badge').textContent='Server online · '+d.ip;
    document.getElementById('openBtn').href=appUrl;
    new QRCode(document.getElementById('qr'),{text:appUrl,width:240,height:240,colorDark:'#0a2a5e',colorLight:'#ffffff',correctLevel:QRCode.CorrectLevel.M});
}).catch(()=>{document.getElementById('badge').textContent='Could not detect server';});
// Show the native APK button only when a real build has been uploaded (admin OTA).
fetch('/api/app/latest').then(r=>r.json()).then(d=>{
    if(d.latest && d.latest.ext==='apk' && (d.latest.size||0)>100000){
        const b=document.getElementById('apkBtn'); b.href=d.latest.url; b.style.display='inline-flex';
    }
}).catch(()=>{});
</script>
</body>
</html>"""


MOBILE_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover">
<meta name="theme-color" content="#0a2a5e">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="NP Field">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="apple-touch-icon" href="/static/np_police_logo.png">
<title>Nepal Police Field</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
<script src="https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/tesseract.min.js"></script>
<style>
:root{--navy:#0a2a5e;--navy2:#123e86;--red:#c8102e;--bg:#eef2f7;--card:#fff;--text:#0f172a;--muted:#64748b;--line:#e6ebf2;--green:#16a34a;--amber:#f59e0b}
*{margin:0;padding:0;box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{height:100%}
body{font-family:'Inter',sans-serif;background:var(--bg);color:var(--text);overscroll-behavior:none}
.screen{display:none;min-height:100%}
.screen.on{display:flex;flex-direction:column}
button{font-family:inherit;cursor:pointer;border:none}
input{font-family:inherit}

/* ---------- LOGIN ---------- */
#login{background:linear-gradient(160deg,#0a2a5e,#06183a);color:#fff;align-items:center;justify-content:center;padding:30px 24px;min-height:100vh}
#login .logo{width:104px;height:104px;filter:drop-shadow(0 6px 14px rgba(0,0,0,.4));margin-bottom:18px}
#login h1{font-size:1.5rem;font-weight:800;text-align:center}
#login .np{font-size:1.05rem;font-weight:600;opacity:.92;margin-bottom:2px}
#login .tag{opacity:.7;font-size:.82rem;text-align:center;margin:6px 0 26px;letter-spacing:.5px}
.field{width:100%;max-width:360px;margin-bottom:14px}
.field label{display:block;font-size:.72rem;text-transform:uppercase;letter-spacing:1px;opacity:.8;margin-bottom:6px}
.field input{width:100%;padding:15px 16px;border-radius:14px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#fff;font-size:1.05rem;outline:none}
.field input::placeholder{color:rgba(255,255,255,.45)}
.field input:focus{border-color:#fff;background:rgba(255,255,255,.14)}
.signin{width:100%;max-width:360px;background:#c8102e;color:#fff;padding:16px;border-radius:14px;font-weight:800;font-size:1.05rem;margin-top:6px;display:flex;align-items:center;justify-content:center;gap:8px}
.signin:active{transform:scale(.98)}
.demohint{max-width:360px;width:100%;margin-top:20px;font-size:.74rem;opacity:.65;text-align:center;line-height:1.6}
.loginErr{max-width:360px;width:100%;background:rgba(200,16,46,.25);border:1px solid rgba(255,120,120,.5);color:#ffd5d5;padding:11px;border-radius:12px;font-size:.85rem;margin-bottom:14px;display:none}

/* ---------- APP SHELL ---------- */
#app{background:var(--bg)}
.topbar{position:sticky;top:0;z-index:20;background:#fff;border-bottom:3px solid var(--red);display:flex;align-items:center;gap:11px;padding:calc(env(safe-area-inset-top) + 10px) 16px 10px}
.topbar img{height:38px}
.topbar .who{flex:1;min-width:0;line-height:1.15}
.topbar .who b{font-size:.92rem;color:var(--navy);display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.topbar .who span{font-size:.68rem;color:var(--muted)}
.topbar .out{background:#f1f5f9;color:var(--navy);width:40px;height:40px;border-radius:11px;font-size:1rem}
.content{flex:1;padding:18px 16px calc(env(safe-area-inset-bottom) + 88px)}
.h2{font-size:1.3rem;font-weight:800;color:var(--navy);margin-bottom:3px}
.psub{color:var(--muted);font-size:.86rem;margin-bottom:18px}

/* ---------- HOME ---------- */
.action{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:22px;margin-bottom:16px;display:flex;align-items:center;gap:18px;box-shadow:0 4px 14px rgba(10,42,94,.06)}
.action:active{transform:scale(.985)}
.action .ico{width:64px;height:64px;border-radius:18px;display:flex;align-items:center;justify-content:center;font-size:1.7rem;color:#fff;flex-shrink:0}
.action.person .ico{background:linear-gradient(135deg,#0a2a5e,#2563eb)}
.action.vehicle .ico{background:linear-gradient(135deg,#c8102e,#ea580c)}
.action .t{flex:1}
.action .t b{font-size:1.12rem;color:var(--text);display:block}
.action .t span{font-size:.82rem;color:var(--muted)}
.action .arr{color:#cbd5e1;font-size:1.1rem}
.statsrow{display:flex;gap:12px;margin-bottom:18px}
.statbox{flex:1;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:13px;text-align:center}
.statbox b{display:block;color:var(--navy);font-size:1.25rem;font-weight:800}
.statbox span{font-size:.66rem;color:var(--muted);text-transform:uppercase;letter-spacing:.5px}

/* ---------- CAMERA ---------- */
.camwrap{position:relative;border-radius:20px;overflow:hidden;background:#000;aspect-ratio:3/4;margin-bottom:16px;border:1px solid var(--line)}
.camwrap video,.camwrap img,.camwrap canvas{width:100%;height:100%;object-fit:cover;display:block}
.camwrap .reticle{position:absolute;inset:14%;border:3px solid rgba(255,255,255,.7);border-radius:18px;pointer-events:none}
.camwrap.plate .reticle{inset:auto 8% ;top:38%;height:24%;border-radius:10px}
.camhint{position:absolute;left:0;right:0;bottom:12px;text-align:center;color:#fff;font-size:.82rem;text-shadow:0 1px 4px rgba(0,0,0,.8)}
.cambtns{display:flex;gap:12px;margin-bottom:8px}
.bigbtn{flex:1;padding:16px;border-radius:15px;font-weight:800;font-size:1rem;display:flex;align-items:center;justify-content:center;gap:9px}
.bigbtn.primary{background:var(--navy);color:#fff}
.bigbtn.red{background:var(--red);color:#fff}
.bigbtn.ghost{background:#eaeef5;color:var(--navy)}
.bigbtn:active{transform:scale(.98)}
.bigbtn:disabled{opacity:.5}
.swapline{text-align:center;color:var(--muted);font-size:.8rem;margin:4px 0 10px}
.swapline a{color:var(--navy);font-weight:700;text-decoration:underline}
.ocrbar{height:6px;background:#e2e8f0;border-radius:6px;overflow:hidden;margin:10px 0;display:none}
.ocrbar>div{height:100%;width:0;background:var(--navy);transition:width .2s}
.statusline{font-size:.85rem;color:var(--muted);min-height:20px;text-align:center}

/* ---------- PLATE FIELDS ---------- */
.plate4{display:grid;grid-template-columns:1.1fr .8fr 1fr 1.3fr;gap:8px;margin:10px 0}
.plate4 label{font-size:.6rem;color:var(--muted);text-transform:uppercase;display:block;margin-bottom:3px;letter-spacing:.4px}
.plate4 input{width:100%;padding:12px 6px;border:1px solid var(--line);border-radius:12px;text-align:center;font-size:1.2rem;color:var(--text);background:#fff}
.chiprow{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}
.chip{background:#eef2f8;border:1px solid #d5dde8;border-radius:18px;padding:8px 14px;font-size:1.15rem;color:var(--navy);cursor:pointer}
.chip:active{background:var(--navy);color:#fff}
.chiplbl{font-size:.62rem;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;margin:8px 0 3px}

/* ---------- RESULT ---------- */
.result{background:var(--card);border:1px solid var(--line);border-radius:20px;overflow:hidden;box-shadow:0 8px 24px rgba(10,42,94,.1);margin-bottom:16px}
.result .banner{padding:14px 18px;color:#fff;font-weight:800;display:flex;align-items:center;gap:9px;font-size:1rem}
.banner.ok{background:linear-gradient(135deg,#0a2a5e,#123e86)}
.banner.wanted{background:linear-gradient(135deg,#b91c1c,#c8102e)}
.banner.missing{background:linear-gradient(135deg,#b45309,#f59e0b)}
.banner.none{background:#475569}
.result .body{padding:18px}
.subjphoto{width:96px;height:96px;border-radius:16px;object-fit:cover;float:right;margin:0 0 8px 12px;border:2px solid var(--line);background:#0a2a5e}
.subjname{font-size:1.3rem;font-weight:800;color:var(--text);margin-bottom:2px}
.subjid{font-family:monospace;color:var(--muted);font-size:.8rem;margin-bottom:12px}
.rkv{display:flex;justify-content:space-between;padding:9px 0;border-bottom:1px solid var(--line);font-size:.9rem}
.rkv .k{color:var(--muted)}
.rkv .v{font-weight:600;text-align:right}
.simbadge{display:inline-block;background:#ecfdf5;color:#15803d;border:1px solid #bbf7d0;border-radius:20px;padding:3px 12px;font-size:.78rem;font-weight:700;margin-bottom:10px}
.linkbtns{display:flex;gap:10px;margin-top:14px}
.linkbtns a{flex:1;text-align:center;padding:11px;border-radius:12px;background:#eef2f8;color:var(--navy);font-weight:700;text-decoration:none;font-size:.85rem}

/* ---------- BOTTOM NAV ---------- */
.tabbar{position:fixed;left:0;right:0;bottom:0;z-index:30;background:#fff;border-top:1px solid var(--line);display:flex;padding-bottom:env(safe-area-inset-bottom)}
.tab{flex:1;padding:11px 0 9px;text-align:center;color:var(--muted);font-size:.66rem;font-weight:700}
.tab i{display:block;font-size:1.2rem;margin-bottom:3px}
.tab.on{color:var(--navy)}
.spin{display:inline-block;width:18px;height:18px;border:3px solid rgba(255,255,255,.4);border-top-color:#fff;border-radius:50%;animation:sp 1s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
.center{text-align:center;padding:30px;color:var(--muted)}
.rolebadge{font-size:.58rem;font-weight:800;text-transform:uppercase;letter-spacing:.5px;padding:2px 7px;border-radius:6px;color:#fff;margin-left:6px;vertical-align:middle}
.rb-field{background:#0a2a5e}.rb-area_supervisor{background:#15803d}.rb-admin{background:#c8102e}
.statusbtn{width:100%;margin-top:12px;background:#fff;border:2px solid var(--navy);color:var(--navy);border-radius:13px;padding:13px;font-weight:800;font-size:.95rem}
.statusbtn:active{background:#eef2f8}
.sheet{position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:200;display:none;align-items:flex-end}
.sheet.on{display:flex}
.sheet .panel{background:#fff;width:100%;border-radius:22px 22px 0 0;padding:22px 20px calc(env(safe-area-inset-bottom) + 20px);animation:up .25s ease}
@keyframes up{from{transform:translateY(100%)}to{transform:none}}
.sheet h3{color:var(--navy);font-size:1.15rem;margin-bottom:4px}
.sheet .who{color:var(--muted);font-size:.85rem;margin-bottom:16px}
.statusopts{display:flex;gap:8px;margin-bottom:14px}
.statusopts label{flex:1;border:2px solid var(--line);border-radius:12px;padding:12px 6px;text-align:center;font-weight:800;font-size:.85rem;cursor:pointer;color:var(--muted)}
.statusopts input{display:none}
.statusopts input:checked+span{display:block}
.so-wanted.sel{border-color:var(--red);color:var(--red);background:#fef2f2}
.so-missing.sel{border-color:var(--amber);color:#b45309;background:#fffbeb}
.so-none.sel{border-color:#16a34a;color:#15803d;background:#ecfdf5}
.sheet textarea{width:100%;border:1px solid var(--line);border-radius:12px;padding:12px;font-size:.95rem;font-family:inherit;min-height:80px;resize:vertical}
.sheet .acts{display:flex;gap:10px;margin-top:14px}
.sheet .acts button{flex:1;border:none;border-radius:13px;padding:14px;font-weight:800;font-size:.95rem}
.queueitem{background:#fff;border:1px solid var(--line);border-left:4px solid var(--navy);border-radius:13px;padding:14px;margin-bottom:11px}
.queueitem.wanted{border-left-color:var(--red)}.queueitem.missing{border-left-color:var(--amber)}
.qi-top{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.qi-name{font-weight:800;font-size:1.05rem;color:var(--text)}
.qi-badge{font-size:.62rem;font-weight:800;text-transform:uppercase;padding:2px 8px;border-radius:6px;color:#fff;background:var(--navy)}
.qi-badge.wanted{background:var(--red)}.qi-badge.missing{background:var(--amber)}.qi-badge.approved{background:#15803d}.qi-badge.rejected{background:#64748b}.qi-badge.pending{background:#f59e0b}
.qi-reason{color:#334155;font-size:.88rem;margin:7px 0}
.qi-meta{color:var(--muted);font-size:.76rem}
.qi-acts{display:flex;gap:8px;margin-top:10px}
.qi-acts button{flex:1;border:none;border-radius:10px;padding:11px;font-weight:800;font-size:.85rem}
.b-approve{background:#15803d;color:#fff}.b-reject{background:#eef2f8;color:var(--red)}
.fines{background:#fffbeb;border:1px solid #fde68a;border-radius:13px;padding:13px;margin-bottom:12px}
.fines .ft{font-weight:800;color:#b45309;margin-bottom:8px}
.fine-row{display:flex;justify-content:space-between;font-size:.88rem;padding:5px 0;border-bottom:1px solid #fef3c7}
.fine-row b{color:#b45309}
.stolen{background:#fef2f2;border:1px solid #fecaca;border-radius:13px;padding:14px;margin-bottom:12px}
.stolen .st{font-weight:800;color:var(--red);font-size:1.05rem;display:flex;align-items:center;gap:8px}

/* ---------- ALERTS / NOTIFICATIONS ---------- */
.bellbadge{position:absolute;top:-4px;right:-4px;min-width:18px;height:18px;padding:0 4px;background:var(--red);color:#fff;border-radius:9px;font-size:.62rem;font-weight:800;display:flex;align-items:center;justify-content:center;border:2px solid #fff}
#toastHost{position:fixed;left:12px;right:12px;top:calc(env(safe-area-inset-top) + 8px);z-index:400;display:flex;flex-direction:column;gap:8px;pointer-events:none}
.toast{background:#0a2a5e;color:#fff;border-radius:14px;padding:13px 15px;box-shadow:0 10px 30px rgba(10,42,94,.35);display:flex;gap:11px;align-items:flex-start;pointer-events:auto;animation:toastIn .25s ease;border-left:5px solid #fff}
.toast.wanted{background:linear-gradient(135deg,#b91c1c,#c8102e)}
.toast.missing{background:linear-gradient(135deg,#b45309,#f59e0b)}
.toast .ti{font-size:1.2rem;margin-top:1px}
.toast .tt{flex:1;min-width:0}
.toast .tt b{display:block;font-size:.95rem;margin-bottom:2px}
.toast .tt span{font-size:.82rem;opacity:.92;line-height:1.35}
.toast .tx{background:rgba(255,255,255,.18);color:#fff;width:26px;height:26px;border-radius:8px;flex-shrink:0;font-size:.8rem}
@keyframes toastIn{from{transform:translateY(-12px);opacity:0}to{transform:none;opacity:1}}
.notifitem{background:#fff;border:1px solid var(--line);border-left:4px solid var(--navy);border-radius:13px;padding:13px 14px;margin-bottom:10px}
.notifitem.unread{background:#f0f6ff;border-left-color:var(--red)}
.notifitem.wanted{border-left-color:var(--red)}.notifitem.missing{border-left-color:var(--amber)}
.notifitem .nt{font-weight:800;color:var(--text);font-size:.95rem}
.notifitem .nb{color:#334155;font-size:.86rem;margin-top:3px}
.notifitem .nm{color:var(--muted);font-size:.72rem;margin-top:5px}
.notifempty{text-align:center;color:var(--muted);padding:30px}
.sheet .panel.tall{max-height:80vh;overflow-y:auto}
.alertEnable{background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;border-radius:12px;padding:11px 13px;font-size:.82rem;display:flex;align-items:center;gap:10px;margin-bottom:16px}
.alertEnable button{background:var(--navy);color:#fff;border-radius:9px;padding:8px 12px;font-weight:700;font-size:.8rem;white-space:nowrap}
.h3{font-size:1rem;font-weight:800;color:var(--navy);margin-bottom:10px}
.radio-led{display:inline-block;width:10px;height:10px;border-radius:50%;background:#cbd5e1;margin-left:6px;vertical-align:middle}
.radio-led.on{background:#16a34a;box-shadow:0 0 0 3px rgba(22,163,74,.18)}
.radio-stage{display:flex;flex-direction:column;align-items:center;gap:14px;margin-top:6px}
.radio-status{font-weight:800;font-size:.95rem;padding:8px 16px;border-radius:30px;text-align:center;min-width:60%}
.radio-status.idle{background:#f1f5f9;color:#64748b}
.radio-status.live{background:#dcfce7;color:#15803d}
.radio-status.rx{background:#fef3c7;color:#b45309}
.radio-status.busy{background:#fee2e2;color:#b91c1c}
.ptt-btn{width:190px;height:190px;border-radius:50%;border:none;background:radial-gradient(circle at 50% 35%,#123e86,#0a2a5e);color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;font-weight:800;font-size:.9rem;line-height:1.2;letter-spacing:.5px;box-shadow:0 12px 30px rgba(10,42,94,.4);user-select:none;-webkit-user-select:none;touch-action:none;transition:transform .08s,box-shadow .15s}
.ptt-btn i{font-size:2.6rem}
.ptt-btn.active{background:radial-gradient(circle at 50% 35%,#ef4444,#b91c1c);transform:scale(.95);box-shadow:0 0 0 10px rgba(185,28,28,.18),0 12px 30px rgba(185,28,28,.45)}
.ptt-btn.locked{background:radial-gradient(circle at 50% 35%,#94a3b8,#64748b);box-shadow:none}
.radio-hint{color:var(--muted);font-size:.76rem;text-align:center;max-width:280px}
.radio-count{display:inline-block;background:var(--navy);color:#fff;border-radius:20px;font-size:.72rem;padding:1px 9px;margin-left:4px;vertical-align:middle}
.radio-roster{display:flex;flex-direction:column;gap:8px}
.rr-item{display:flex;align-items:center;gap:11px;background:#fff;border:1px solid var(--line);border-radius:12px;padding:11px 13px}
.rr-item.talking{border-color:#16a34a;background:#f0fdf4}
.rr-item.me{border-left:4px solid var(--navy)}
.rr-av{width:36px;height:36px;border-radius:50%;background:var(--navy);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:.85rem;flex-shrink:0}
.rr-av.sup{background:var(--red)}
.rr-name{font-weight:700;font-size:.9rem;color:var(--text)}
.rr-sub{font-size:.74rem;color:var(--muted)}
.rr-wave{margin-left:auto;color:#16a34a;font-size:1rem;display:none}
.rr-item.talking .rr-wave{display:inline-block;animation:rrpulse 1s infinite}
@keyframes rrpulse{0%,100%{opacity:.4}50%{opacity:1}}
</style>
</head>
<body>

<!-- LOGIN -->
<div class="screen on" id="login">
    <img class="logo" src="/static/np_police_logo.png" alt="Nepal Police">
    <div class="np">नेपाल प्रहरी</div>
    <h1>Field Intelligence</h1>
    <div class="tag">OFFICER SECURE LOGIN</div>
    <div class="loginErr" id="loginErr"></div>
    <div class="field"><label>Police ID</label><input id="pid" inputmode="text" autocapitalize="off" placeholder="e.g. 12345"></div>
    <div class="field"><label>Password</label><input id="pwd" type="password" placeholder="••••••••"></div>
    <button class="signin" id="signinBtn" onclick="doLogin()"><i class="fas fa-right-to-bracket"></i> Sign In</button>
    <div class="demohint">Demo officers: <b>12345 / nepal123</b> · <b>police / police</b><br>Authorized Nepal Police personnel only.</div>
</div>

<!-- APP -->
<div class="screen" id="app">
    <div class="topbar">
        <img src="/static/np_police_logo.png" alt="NP">
        <div class="who"><b id="offName">Officer</b><span id="offUnit">—</span></div>
        <button class="out" id="bellBtn" onclick="openNotifs()" title="Alerts" style="position:relative;margin-right:8px"><i class="fas fa-bell"></i><span id="bellBadge" class="bellbadge" style="display:none">0</span></button>
        <button class="out" onclick="logout()" title="Logout"><i class="fas fa-power-off"></i></button>
    </div>
    <div class="content">
        <!-- HOME -->
        <div id="view-home">
            <div class="alertEnable" id="alertEnable" style="display:none">
                <i class="fas fa-bell" style="font-size:1.1rem"></i>
                <div style="flex:1">Turn on alerts to get wanted/missing hits &amp; dispatch on this phone.</div>
                <button onclick="enableAlerts()">Enable</button>
            </div>
            <div class="h2">Field Console</div>
            <div class="psub">Identify a person or run a vehicle plate against the national registry.</div>
            <div class="statsrow">
                <div class="statbox"><b id="stCit">—</b><span>Citizens</span></div>
                <div class="statbox"><b>93K+</b><span>Leak recs</span></div>
                <div class="statbox"><b>Live</b><span>AI engine</span></div>
            </div>
            <div class="action person" onclick="goView('person')">
                <div class="ico"><i class="fas fa-fingerprint"></i></div>
                <div class="t"><b>Identify Person</b><span>Photo → AI face recognition</span></div>
                <div class="arr"><i class="fas fa-chevron-right"></i></div>
            </div>
            <div class="action vehicle" onclick="goView('vehicle')">
                <div class="ico"><i class="fas fa-car"></i></div>
                <div class="t"><b>Scan Vehicle Plate</b><span>Plate photo → owner lookup</span></div>
                <div class="arr"><i class="fas fa-chevron-right"></i></div>
            </div>
        </div>

        <!-- PERSON -->
        <div id="view-person" style="display:none">
            <div class="h2">Identify Person</div>
            <div class="psub">Point at the face or upload a photo, then capture.</div>
            <div class="camwrap" id="personCam"><video id="pVideo" autoplay playsinline muted></video><img id="pImg" style="display:none"><canvas id="pCanvas" style="display:none"></canvas><div class="reticle"></div><div class="camhint" id="pHint">Align the face inside the frame</div></div>
            <div class="cambtns">
                <button class="bigbtn primary" id="pCapBtn" onclick="capturePerson()"><i class="fas fa-camera"></i> Capture & Identify</button>
            </div>
            <div class="swapline">or <a onclick="document.getElementById('pFile').click()">upload a photo</a> · <a onclick="startPersonCam()">restart camera</a></div>
            <input type="file" id="pFile" accept="image/*" style="display:none">
            <div class="statusline" id="pStatus"></div>
            <div id="pResult"></div>
        </div>

        <!-- VEHICLE -->
        <div id="view-vehicle" style="display:none">
            <div class="h2">Scan Vehicle Plate</div>
            <div class="psub">Capture or upload the number plate, then read &amp; look up.</div>
            <div class="camwrap plate" id="vehCam"><video id="vVideo" autoplay playsinline muted></video><img id="vImg" style="display:none"><canvas id="vCanvas" style="display:none"></canvas><div class="reticle"></div><div class="camhint" id="vHint">Fit the plate inside the box</div></div>
            <div class="cambtns">
                <button class="bigbtn primary" id="vCapBtn" onclick="captureVehicle()"><i class="fas fa-crosshairs"></i> Capture</button>
            </div>
            <div class="swapline">or <a onclick="document.getElementById('vFile').click()">upload a photo</a> · <a onclick="startVehicleCam()">restart camera</a></div>
            <input type="file" id="vFile" accept="image/*" style="display:none">
            <div class="ocrbar" id="vBar"><div></div></div>
            <div class="statusline" id="vStatus"></div>
            <div class="plate4" id="vFields" style="display:none">
                <div><label>Code</label><input id="f_code" placeholder="बा"></div>
                <div><label>Lot</label><input id="f_lot" placeholder="1"></div>
                <div><label>Symbol</label><input id="f_sym" placeholder="च"></div>
                <div><label>Licence</label><input id="f_lic" placeholder="0123" maxlength="4"></div>
            </div>
            <div id="vChips" style="display:none">
                <div class="chiplbl">Tap province code</div><div class="chiprow" id="vCodeChips"></div>
                <div class="chiplbl">Tap vehicle symbol</div><div class="chiprow" id="vSymChips"></div>
            </div>
            <button class="bigbtn red" id="vLookBtn" onclick="vehicleLookup()" style="display:none;width:100%"><i class="fas fa-magnifying-glass"></i> Look up vehicle</button>
            <div id="vResult"></div>
        </div>

        <!-- QUEUE (approvals for supervisors / my submissions for field officers) -->
        <div id="view-queue" style="display:none">
            <div class="h2" id="queueTitle">Approvals</div>
            <div class="psub" id="queueSub">Review and approve field officer status requests.</div>
            <div id="queueList"><div class="center">Loading…</div></div>
        </div>

        <!-- MAPPING (Live units) -->
        <div id="view-map" style="display:none">
            <div class="h2">Officer Mapping</div>
            <div class="psub">Live GPS tracking and units on patrol.</div>
            <div id="m-map" style="width:100%;height:300px;border-radius:20px;margin-bottom:16px;background:#eee;border:1px solid var(--line);z-index:5"></div>
            <div id="mapStatus" class="statusline">GPS: Waiting...</div>
            <button class="statusbtn" id="m-trackBtn" onclick="toggleTracking()"><i class="fas fa-location-arrow"></i> Start Patrol Tracking</button>
            <div id="m-unitList" style="margin-top:18px"></div>
        </div>

        <!-- TOOLS (OSINT + Deepfake) -->
        <div id="view-tools" style="display:none">
            <div class="h2">Advanced Tools</div>
            <div class="psub">Telegram OSINT and Deepfake detection.</div>
            
            <div class="action" onclick="openTool('telegram')">
                <div class="ico" style="background:linear-gradient(135deg,#229ed9,#37aee2)"><i class="fab fa-telegram"></i></div>
                <div class="t"><b>Telegram Search</b><span>Username / Phone lookup</span></div>
                <div class="arr"><i class="fas fa-chevron-right"></i></div>
            </div>

            <div class="action" onclick="openTool('deepfake')">
                <div class="ico" style="background:linear-gradient(135deg,#7c3aed,#a855f7)"><i class="fas fa-user-secret"></i></div>
                <div class="t"><b>Deepfake Detector</b><span>Analyze photo for AI generation</span></div>
                <div class="arr"><i class="fas fa-chevron-right"></i></div>
            </div>

            <div id="toolContent" style="margin-top:20px"></div>
        </div>

        <div id="view-radio" style="display:none">
            <div class="h2">Radio Net <span id="radioLed" class="radio-led"></span></div>
            <div class="psub" id="radioChan">Connecting to channel…</div>

            <div class="radio-stage">
                <div id="radioStatus" class="radio-status idle">Channel idle</div>
                <button id="pttBtn" class="ptt-btn"
                    onpointerdown="pttDown(event)" onpointerup="pttUp(event)"
                    onpointerleave="pttUp(event)" onpointercancel="pttUp(event)"
                    oncontextmenu="return false">
                    <i class="fas fa-microphone"></i>
                    <span>HOLD<br>TO TALK</span>
                </button>
                <div class="radio-hint">Hold to transmit · one officer at a time</div>
                <div id="pttKeyBanner" class="alertEnable" style="display:none;margin-top:14px">
                    <i class="fas fa-walkie-talkie"></i>
                    <div style="flex:1">Use <b>Volume-Up</b> as a hardware PTT key — talk with the screen off, app closed.</div>
                    <button onclick="enablePttKey()">Enable key</button>
                </div>
            </div>

            <div class="h3" style="margin-top:22px">On this net <span id="radioCount" class="radio-count">0</span></div>
            <div id="radioRoster" class="radio-roster"></div>
        </div>
    </div>

    <div class="tabbar">
        <div class="tab on" id="tab-home" onclick="goView('home')"><i class="fas fa-house"></i>Home</div>
        <div class="tab" id="tab-person" onclick="goView('person')"><i class="fas fa-fingerprint"></i>Person</div>
        <div class="tab" id="tab-vehicle" onclick="goView('vehicle')"><i class="fas fa-car"></i>Vehicle</div>
        <div class="tab" id="tab-radio" onclick="goView('radio')"><i class="fas fa-walkie-talkie"></i>Radio</div>
        <div class="tab" id="tab-map" onclick="goView('map')"><i class="fas fa-map-location-dot"></i>Map</div>
        <div class="tab" id="tab-tools" onclick="goView('tools')"><i class="fas fa-toolbox"></i>Tools</div>
        <div class="tab" id="tab-queue" onclick="goView('queue')"><i class="fas fa-list-check"></i><span id="queueLabel">Queue</span></div>
    </div>
</div>

<!-- Status update sheet -->
<div class="sheet" id="statusSheet">
    <div class="panel">
        <h3>Update Status</h3>
        <div class="who" id="statusWho">—</div>
        <div class="statusopts" id="statusOpts">
            <label class="so-wanted sel" onclick="pickStatus('wanted',this)">WANTED</label>
            <label class="so-missing" onclick="pickStatus('missing',this)">MISSING</label>
            <label class="so-none" onclick="pickStatus('none',this)">CLEAR</label>
        </div>
        <textarea id="statusReason" placeholder="Reason (required) — e.g. matches theft case CR-2026-12, seen near Ratnapark"></textarea>
        <div class="acts">
            <button class="bigbtn ghost" onclick="closeStatus()">Cancel</button>
            <button class="bigbtn red" id="statusSubmit" onclick="submitStatus()">Submit</button>
        </div>
    </div>
</div>

<!-- Live alert toasts -->
<div id="toastHost"></div>

<!-- Notifications / alerts sheet -->
<div class="sheet" id="notifSheet">
    <div class="panel tall">
        <h3><i class="fas fa-bell"></i> Alerts &amp; Dispatch</h3>
        <div class="who">Live wanted/missing hits, dispatch messages and assignments.</div>
        <div id="notifList"><div class="notifempty">No alerts yet.</div></div>
        <div class="acts" style="display:flex;gap:10px;margin-top:8px">
            <button class="bigbtn ghost" style="flex:1" onclick="closeNotifs()">Close</button>
        </div>
    </div>
</div>

<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const $=id=>document.getElementById(id);
let TOKEN=localStorage.getItem('np_token')||'';
let stream=null, curView='home';
const DEV={'०':'0','१':'1','२':'2','३':'3','४':'4','५':'5','६':'6','७':'7','८':'8','९':'9'};
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function ini(n){return (n||'?').split(' ').filter(Boolean).slice(0,2).map(x=>x[0]).join('').toUpperCase();}
function imgFallback(el,initials){const d=document.createElement('div');d.className='subjphoto';d.style.cssText='display:flex;align-items:center;justify-content:center;color:#fff;font-weight:800;font-size:1.7rem';d.textContent=initials;el.replaceWith(d);}
async function api(path,opts){opts=opts||{};opts.headers=Object.assign({'Authorization':'Bearer '+TOKEN},opts.headers||{});return fetch(path,opts);}

/* ---- AUTH ---- */
async function doLogin(){
    const pid=$('pid').value.trim(), pwd=$('pwd').value;
    if(!pid||!pwd){showLoginErr('Enter Police ID and password');return;}
    $('signinBtn').innerHTML='<span class="spin"></span>';
    try{
        const r=await fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({police_id:pid,password:pwd})});
        const d=await r.json();
        if(!d.success){showLoginErr(d.error||'Login failed');$('signinBtn').innerHTML='<i class="fas fa-right-to-bracket"></i> Sign In';return;}
        TOKEN=d.token;localStorage.setItem('np_token',TOKEN);enterApp(d.officer);
    }catch(e){showLoginErr('Network error');$('signinBtn').innerHTML='<i class="fas fa-right-to-bracket"></i> Sign In';}
}
function showLoginErr(m){const e=$('loginErr');e.textContent=m;e.style.display='block';}
function enterApp(off){
    OFFICER=off; PERMS=off.perms||[];
    const roleLabel={field_officer:'FIELD',area_supervisor:'SUPERVISOR',admin:'ADMIN'}[off.role]||'FIELD';
    $('offName').innerHTML=esc(off.name)+'<span class="rolebadge rb-'+off.role+'">'+roleLabel+'</span>';
    $('offUnit').textContent=off.rank+' · '+off.unit;
    $('login').classList.remove('on');$('app').classList.add('on');
    $('signinBtn').innerHTML='<i class="fas fa-right-to-bracket"></i> Sign In';
    // role-aware queue tab
    const isSup=PERMS.includes('approve');
    $('queueLabel').textContent=isSup?'Approvals':'My Reports';
    $('queueTitle').textContent=isSup?'Pending Approvals':'My Submissions';
    $('queueSub').textContent=isSup?'Review and approve field officer status requests.':'Status changes you submitted and their approval state.';
    fetch('/api/stats').then(r=>r.json()).then(d=>{$('stCit').textContent=(d.total_records||0).toLocaleString();});
    
    if (localStorage.getItem('np_tracking')!=='off') startTracking();   // live patrol GPS by default
    notifSince=0; notifCache=[]; unreadN=0; renderBell();
    refreshNotifs(true);          // load existing alerts silently (no toasts)
    startAlertsPolling();         // live in-app alerts — works even without web push
    setupPush();                  // best-effort lock-screen push
    pttConnect();                 // join the area/supervisor walkie-talkie net
    goView('home');
}
function logout(){stopCam();stopTracking();stopAlertsPolling();pttDisconnect();OFFICER=null;localStorage.removeItem('np_token');TOKEN='';$('app').classList.remove('on');$('login').classList.add('on');$('pwd').value='';}
async function boot(){
    registerSW();   // enable install-to-home-screen + push reception early
    if(!TOKEN)return;
    try{const r=await api('/api/auth/me');const d=await r.json();if(d.success){enterApp(d.officer);}}catch(e){}
}

/* ---- VIEW SWITCH ---- */
let OFFICER=null, PERMS=[];
function goView(v){
    stopCam();
    curView=v;
    ['home','person','vehicle','queue','map','tools','radio'].forEach(x=>{$('view-'+x).style.display=x===v?'block':'none';$('tab-'+x).classList.toggle('on',x===v);});
    if(v==='person')startPersonCam();
    if(v==='vehicle')startVehicleCam();
    if(v==='queue')loadQueue();
    if(v==='map')initMap();
    if(v==='radio')pttEnsure();
}

/* ---- ADVANCED TOOLS ---- */
function openTool(type){
    const box = $('toolContent');
    if(type==='telegram'){
        box.innerHTML = `
            <div class="field"><label>Search Query</label><input id="tgQ" placeholder="@username or phone" style="background:#fff;color:var(--text);border:1px solid var(--line)"></div>
            <button class="bigbtn primary" onclick="tgSearch()"><i class="fas fa-search"></i> Search Telegram</button>
            <div id="tgRes" style="margin-top:16px"></div>
        `;
    } else if(type==='deepfake'){
        box.innerHTML = `
            <div class="field"><label>Photo to Analyze</label><input type="file" id="dfFile" accept="image/*" style="background:#fff;color:var(--text);border:1px solid var(--line)"></div>
            <button class="bigbtn primary" onclick="dfAnalyze()"><i class="fas fa-microscope"></i> Analyze Photo</button>
            <div id="dfRes" style="margin-top:16px"></div>
        `;
    }
}
async function tgSearch(){
    const q=$('tgQ').value.trim(); if(!q) return;
    $('tgRes').innerHTML='<span class="spin" style="border-color:#cbd5e1;border-top-color:#0a2a5e"></span> Searching...';
    try{
        const r=await api('/api/telegram/search?q='+encodeURIComponent(q)); const d=await r.json();
        if(!d.length){$('tgRes').innerHTML='No results.';return;}
        $('tgRes').innerHTML=d.map(t=>`<div class="queueitem"><b>${esc(t.username)}</b><br>ID: ${t.user_id}<br>Phone: ${t.phone}</div>`).join('');
    }catch(e){$('tgRes').innerHTML='Error.';}
}
async function dfAnalyze(){
    const f=$('dfFile').files[0]; if(!f) return;
    $('dfRes').innerHTML='<span class="spin" style="border-color:#cbd5e1;border-top-color:#0a2a5e"></span> Analyzing AI features...';
    const fd=new FormData(); fd.append('file',f);
    try{
        const r=await api('/api/deepfake/analyze',{method:'POST',body:fd}); const d=await r.json();
        const color = d.is_deepfake ? 'var(--red)' : 'var(--green)';
        $('dfRes').innerHTML=`<div class="result"><div class="banner" style="background:${color};color:#fff;padding:10px">${d.is_deepfake?'POSSIBLE DEEPFAKE':'LIKELY AUTHENTIC'}</div>
            <div class="body" style="padding:15px">Score: ${Math.round(d.confidence*100)}%<br>${esc(d.details||'')}</div></div>`;
    }catch(e){$('dfRes').innerHTML='Error.';}
}

/* ---- MAPPING & TRACKING ---- */
let lMap=null, lMarkers={}, mapWatch=null;
function initMap(){
    if(!lMap){
        lMap = L.map('m-map').setView([27.7, 85.31], 13);
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OSM'}).addTo(lMap);
    }
    setTimeout(()=>lMap.invalidateSize(),100);
    loadUnits();
}
async function loadUnits(){
    if(curView!=='map')return;
    try{
        const r=await api('/api/officers/locations');const d=await r.json();
        const list=$('m-unitList'); list.innerHTML='';
        d.officers.forEach(o=>{
            const ll=[o.lat,o.lng];
            if(lMarkers[o.officer_id]) lMarkers[o.officer_id].setLatLng(ll);
            else lMarkers[o.officer_id] = L.circleMarker(ll,{radius:8,color:'#fff',weight:2,fillColor:o.online?'#16a34a':'#94a3b8',fillOpacity:1}).addTo(lMap);
            lMarkers[o.officer_id].bindPopup(`<b>${esc(o.name)}</b><br>${esc(o.rank)}<br>${o.online?'LIVE':'OFFLINE'}`);
            
            // Only show unit list if supervisor/admin or it's me
            if(PERMS.includes('approve') || o.officer_id===OFFICER.id){
                const div=document.createElement('div'); div.className='queueitem';
                div.style.padding='10px'; div.style.marginBottom='8px';
                div.innerHTML=`<b>${esc(o.name)}</b><br><span style="font-size:0.75rem;color:var(--muted)">${esc(o.rank)} · ${o.online?'Online':'Seen '+o.age_sec+'s ago'}</span>`;
                div.onclick=()=>{lMap.setView(ll,16);lMarkers[o.officer_id].openPopup();};
                list.appendChild(div);
            }
        });
    }catch(e){}
    if(curView==='map') setTimeout(loadUnits, 5000);
}

let nativeTracking=false;
function inNativeApp(){ return !!(window.NPBridge && NPBridge.onLogin); }
function toggleTracking(){
    if(mapWatch || nativeTracking){ stopTracking(); localStorage.setItem('np_tracking','off'); }
    else startTracking();
}
function gpsToast(title,body){ try{ showToast({title:title,body:body,type:'gps'}); }catch(e){ alert(title+': '+body); } }
function startTracking(){
    // Native Android host (the .apk WebView): hand off to the FusedLocation foreground
    // service. It runs with real OS location permission and keeps tracking with the
    // screen off — no browser secure-context / self-signed-cert limitation applies.
    if(inNativeApp()){
        try{ NPBridge.onLogin(OFFICER.id); }catch(e){}
        nativeTracking=true; localStorage.setItem('np_tracking','1');
        if($('m-trackBtn')){ $('m-trackBtn').innerHTML='<i class="fas fa-stop"></i> Stop Patrol Tracking'; $('m-trackBtn').classList.add('red'); }
        if($('mapStatus')) $('mapStatus').textContent = 'GPS: native service active';
        gpsToast('Patrol tracking on','Native GPS service is sharing your live location with Command.');
        return;
    }
    // navigator.geolocation only exists in a "secure context": https with a TRUSTED
    // cert, or http://localhost. On a self-signed cert / plain-http LAN address,
    // Android Chrome strips the API entirely — so the OS never shows a permission prompt.
    if(!window.isSecureContext || !navigator.geolocation){
        if($('mapStatus')) $('mapStatus').textContent = 'GPS blocked: insecure connection';
        gpsToast('Location unavailable',
            'Android only allows GPS over trusted HTTPS. This page is '+location.protocol+'//'+location.host+
            ' with a self-signed cert, so no prompt appears. Open over a trusted HTTPS link (tunnel) or whitelist this origin in chrome://flags → "Insecure origins treated as secure".');
        return;
    }
    localStorage.setItem('np_tracking','1');
    $('m-trackBtn').innerHTML='<i class="fas fa-stop"></i> Stop Patrol Tracking';
    $('m-trackBtn').classList.add('red');
    let gotFirstFix=false;
    mapWatch = navigator.geolocation.watchPosition(async pos=>{
        const lat=pos.coords.latitude, lng=pos.coords.longitude;
        if($('mapStatus')) $('mapStatus').textContent = `GPS: ${lat.toFixed(5)}, ${lng.toFixed(5)} (acc ${Math.round(pos.coords.accuracy)}m)`;
        if(!gotFirstFix){ gotFirstFix=true; gpsToast('Patrol tracking on', `Location locked (±${Math.round(pos.coords.accuracy)}m). Sharing live position.`); }
        try{
            await api('/api/officer/location',{method:'POST',headers:{'Content-Type':'application/json'},
                body:JSON.stringify({officer_id:OFFICER.id,lat,lng,accuracy:pos.coords.accuracy,status:'on_patrol'})});
        }catch(e){}
    }, err=>{
        // Surface the real reason — the map status line is hidden unless the map tab is open.
        let why;
        if(err.code===1) why='Permission denied. Allow Location for this site (Chrome ⋮ → site settings), and check that Android Location services + Chrome\'s location permission are ON.';
        else if(err.code===2) why='Position unavailable — turn on device Location services / GPS.';
        else if(err.code===3) why='Timed out getting a fix. Move where the sky is visible and retry.';
        else why=err.message||'Unknown geolocation error.';
        if($('mapStatus')) $('mapStatus').textContent = 'GPS error: '+why;
        gpsToast('Location not working', why);
    },{enableHighAccuracy:true,maximumAge:5000,timeout:10000});
}
function stopTracking(){
    if(nativeTracking){ try{ NPBridge.stopTracking(); }catch(e){} nativeTracking=false; }
    if(mapWatch){navigator.geolocation.clearWatch(mapWatch);mapWatch=null;}
    if($('m-trackBtn')){
        $('m-trackBtn').innerHTML='<i class="fas fa-location-arrow"></i> Start Patrol Tracking';
        $('m-trackBtn').classList.remove('red');
    }
    if($('mapStatus')) $('mapStatus').textContent = 'GPS: Off';
}

/* ---- RADIO: real-time push-to-talk walkie-talkie (area/supervisor net) ----
   Live audio: while the button is held we stream raw 16 kHz PCM frames over the
   WebSocket; the server relays them to the net and listeners play them back
   gapless via Web Audio — you hear the talker live, not after they release. */
let pttWS=null, pttStream=null, pttTalking=false;
let pttRoster=[], pttFloor=null, pttChannelName='';
let pttCtx=null, pttSource=null, pttProc=null, pttSink=null, pttPlayTime=0;
const PTT_RATE=16000;
function wsBase(){ return (location.protocol==='https:'?'wss':'ws')+'://'+location.host; }
function setLed(on){ const l=$('radioLed'); if(l) l.classList.toggle('on',!!on); }
function buzz(ms){ if(navigator.vibrate)try{navigator.vibrate(ms||60);}catch(e){} }
function pttAudio(){
    if(!pttCtx){ try{ pttCtx=new (window.AudioContext||window.webkitAudioContext)(); pttPlayTime=0; }catch(e){ return null; } }
    if(pttCtx.state==='suspended') try{ pttCtx.resume(); }catch(e){}
    return pttCtx;
}
function pttEnsure(){ pttAudio(); renderRoster(); if(!pttWS||pttWS.readyState>1) pttConnect(); refreshPttKeyBanner(); }
function enablePttKey(){ try{ NPBridge.openAccessibilitySettings(); }catch(e){} }
function refreshPttKeyBanner(){
    const b=$('pttKeyBanner'); if(!b) return;
    let show=false;
    try{ show = inNativeApp() && NPBridge.isPttKeyEnabled && !NPBridge.isPttKeyEnabled(); }catch(e){ show=false; }
    b.style.display = show ? 'flex' : 'none';
}
function pttConnect(){
    if(!OFFICER) return;
    try{ pttWS=new WebSocket(wsBase()+'/ws/ptt?officer_id='+encodeURIComponent(OFFICER.id)); }catch(e){ return; }
    pttWS.binaryType='arraybuffer';
    pttWS.onopen=()=>setLed(true);
    pttWS.onmessage=ev=>{ if(typeof ev.data==='string'){ try{ pttOnMsg(JSON.parse(ev.data)); }catch(e){} } else { pttPlayFrame(ev.data); } };
    pttWS.onclose=()=>{ setLed(false); pttWS=null; if(OFFICER) setTimeout(()=>{ if(OFFICER&&!pttWS) pttConnect(); },3000); };
    pttWS.onerror=()=>{};
}
function pttDisconnect(){ pttUp(); if(pttWS){ try{pttWS.close();}catch(e){} pttWS=null; } setLed(false);
    if(pttStream){ try{ pttStream.getTracks().forEach(t=>t.stop()); }catch(e){} pttStream=null; } }
function pttSafe(o){ try{ if(pttWS&&pttWS.readyState===1) pttWS.send(JSON.stringify(o)); }catch(e){} }
function pttOnMsg(m){
    if(m.type==='hello'){ pttChannelName=m.channel_name; pttRoster=m.roster||[]; pttFloor=m.floor||null;
        if($('radioChan')) $('radioChan').textContent='Channel: '+pttChannelName; reflectFloor(); }
    else if(m.type==='join'||m.type==='leave'){ pttRoster=m.roster||pttRoster; renderRoster(); }
    else if(m.type==='talk_start'){ pttFloor={officer_id:m.officer_id,name:m.name}; reflectFloor(); }
    else if(m.type==='talk_end'||m.type==='floor_release'){ pttFloor=null; reflectFloor(); }
    else if(m.type==='busy'){ setStatus('busy',(m.by||'Someone')+' is talking — wait'); buzz(); }
    if(m.type==='talk_start' && m.officer_id!==(OFFICER&&OFFICER.id) && curView!=='radio')
        showToast({title:'Radio: '+m.name,body:'Live on '+pttChannelName+' — open Radio',type:'radio'});
}
function setStatus(cls,txt){ const s=$('radioStatus'); if(s){ s.className='radio-status '+cls; s.textContent=txt; } }
function reflectFloor(){
    const btn=$('pttBtn');
    if(pttTalking) setStatus('live','● You are live — transmitting');
    else if(pttFloor && pttFloor.officer_id!==(OFFICER&&OFFICER.id)){ setStatus('rx','🔊 '+pttFloor.name+' is talking…'); if(btn)btn.classList.add('locked'); }
    else { setStatus('idle','Channel idle'); if(btn)btn.classList.remove('locked'); }
    renderRoster();
}
function renderRoster(){
    const host=$('radioRoster'); if(!host) return;
    if($('radioCount')) $('radioCount').textContent=pttRoster.length;
    if(!pttRoster.length){ host.innerHTML='<div class="notifempty">No one else on this net yet.</div>'; return; }
    host.innerHTML=pttRoster.map(o=>{
        const talking=pttFloor&&pttFloor.officer_id===o.officer_id;
        const me=OFFICER&&o.officer_id===OFFICER.id;
        const sup=(o.role==='area_supervisor'||o.role==='admin');
        const init=(o.name||'?').trim().slice(0,1).toUpperCase();
        return `<div class="rr-item${talking?' talking':''}${me?' me':''}">
            <div class="rr-av${sup?' sup':''}">${esc(init)}</div>
            <div><div class="rr-name">${esc(o.name)}${me?' (you)':''}</div>
            <div class="rr-sub">${esc(o.rank||'')}${sup?' · Supervisor':''}</div></div>
            <i class="fas fa-volume-high rr-wave"></i></div>`;
    }).join('');
}
function downsamplePCM(f32,inRate,outRate){
    if(inRate===outRate){ const o=new Int16Array(f32.length); for(let i=0;i<f32.length;i++){ let s=Math.max(-1,Math.min(1,f32[i])); o[i]=s<0?s*32768:s*32767; } return o; }
    const ratio=inRate/outRate, outLen=Math.floor(f32.length/ratio);
    if(outLen<=0) return null;
    const out=new Int16Array(outLen);
    for(let i=0;i<outLen;i++){ let s=Math.max(-1,Math.min(1,f32[Math.floor(i*ratio)]||0)); out[i]=s<0?s*32768:s*32767; }
    return out;
}
async function pttDown(ev){ if(ev)ev.preventDefault();
    if(pttTalking) return;
    if(pttFloor && pttFloor.officer_id!==(OFFICER&&OFFICER.id)){ setStatus('busy',(pttFloor.name||'Someone')+' is talking — wait'); buzz(); return; }
    if(!pttWS||pttWS.readyState!==1){ pttConnect(); setStatus('busy','Connecting… hold again'); return; }
    const ctx=pttAudio(); if(!ctx){ setStatus('busy','Audio unsupported'); return; }
    try{ if(!pttStream) pttStream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}}); }
    catch(e){ setStatus('busy','Mic blocked'); gpsToast('Microphone blocked','Allow microphone access to use the radio.'); return; }
    pttTalking=true; const b=$('pttBtn'); if(b){ b.classList.add('active'); b.classList.remove('locked'); }
    pttSafe({type:'talk_start'}); setStatus('live','● You are live — transmitting'); buzz(30);
    // Capture graph: mic -> processor -> muted sink (so onaudioprocess fires without local echo).
    try{
        pttSource=ctx.createMediaStreamSource(pttStream);
        pttProc=ctx.createScriptProcessor(4096,1,1);
        pttSink=ctx.createGain(); pttSink.gain.value=0;
        pttProc.onaudioprocess=e=>{
            if(!pttTalking||!pttWS||pttWS.readyState!==1) return;
            const pcm=downsamplePCM(e.inputBuffer.getChannelData(0), ctx.sampleRate, PTT_RATE);
            if(pcm) try{ pttWS.send(pcm.buffer); }catch(err){}
        };
        pttSource.connect(pttProc); pttProc.connect(pttSink); pttSink.connect(ctx.destination);
    }catch(e){ pttUp(); setStatus('busy','Audio capture failed'); }
}
function pttUp(ev){ if(ev)ev.preventDefault();
    if(!pttTalking) return;
    pttTalking=false; const b=$('pttBtn'); if(b) b.classList.remove('active');
    try{ if(pttProc){ pttProc.onaudioprocess=null; pttProc.disconnect(); } }catch(e){}
    try{ if(pttSource) pttSource.disconnect(); }catch(e){}
    try{ if(pttSink) pttSink.disconnect(); }catch(e){}
    pttProc=pttSource=pttSink=null;
    pttSafe({type:'talk_end'}); pttFloor=null; reflectFloor();
}
// Receiver: schedule each incoming PCM frame back-to-back for gapless live audio.
function pttPlayFrame(arrbuf){
    const ctx=pttAudio(); if(!ctx) return;
    const int16=new Int16Array(arrbuf); if(!int16.length) return;
    const f32=new Float32Array(int16.length);
    for(let i=0;i<int16.length;i++) f32[i]=int16[i]/32768;
    let buf; try{ buf=ctx.createBuffer(1,f32.length,PTT_RATE); }catch(e){ return; }
    if(buf.copyToChannel) buf.copyToChannel(f32,0); else buf.getChannelData(0).set(f32);
    const src=ctx.createBufferSource(); src.buffer=buf; src.connect(ctx.destination);
    const now=ctx.currentTime;
    if(pttPlayTime < now+0.02) pttPlayTime=now+0.12;  // prime a small jitter buffer / resync after a gap
    try{ src.start(pttPlayTime); }catch(e){ try{ src.start(); }catch(e2){} }
    pttPlayTime+=buf.duration;
}

/* ---- STATUS UPDATE (mark wanted/missing + reason) ---- */
let statusTarget=null, statusPick='wanted';
function openStatus(id,name){statusTarget={id:id,name:name};statusPick='wanted';
    $('statusWho').textContent=name+' · ID '+id;
    document.querySelectorAll('.statusopts label').forEach(l=>l.classList.remove('sel'));
    document.querySelector('.so-wanted').classList.add('sel');
    $('statusReason').value='';$('statusSheet').classList.add('on');}
function closeStatus(){$('statusSheet').classList.remove('on');}
function pickStatus(s,el){statusPick=s;document.querySelectorAll('.statusopts label').forEach(l=>l.classList.remove('sel'));el.classList.add('sel');}
async function submitStatus(){
    const reason=$('statusReason').value.trim();
    if(!reason){$('statusReason').style.borderColor='#c8102e';return;}
    const btn=$('statusSubmit');btn.disabled=true;btn.innerHTML='<span class="spin"></span>';
    try{
        const r=await api('/api/action/status',{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({target_id:statusTarget.id,target_name:statusTarget.name,new_status:statusPick,reason:reason})});
        const d=await r.json();
        closeStatus();
        const msg=d.applied?('✅ '+d.message):('🕓 '+(d.message||'Submitted for approval'));
        $('pResult').insertAdjacentHTML('afterbegin','<div class="result"><div class="banner '+(d.applied?'ok':'none')+'">'+msg+'</div></div>');
    }catch(e){closeStatus();}
    btn.disabled=false;btn.innerHTML='Submit';
}

/* ---- QUEUE: approvals (supervisor) / my reports (field) ---- */
async function loadQueue(){
    const isSup=PERMS.includes('approve');
    const url=isSup?'/api/actions/pending':'/api/actions/mine';
    $('queueList').innerHTML='<div class="center"><span class="spin" style="border-color:#cbd5e1;border-top-color:#0a2a5e"></span></div>';
    try{
        const r=await api(url);const d=await r.json();
        const items=isSup?(d.pending||[]):(d.actions||[]);
        if(!items.length){$('queueList').innerHTML='<div class="center">Nothing here yet.</div>';return;}
        $('queueList').innerHTML=items.map(a=>{
            const st=(a.new_status||'').toLowerCase();
            const stateBadge=isSup?'':('<span class="qi-badge '+a.state+'">'+a.state+'</span>');
            const acts=isSup?`<div class="qi-acts"><button class="b-approve" onclick="decide('${a.id}',true)">Approve</button><button class="b-reject" onclick="decide('${a.id}',false)">Reject</button></div>`:'';
            return `<div class="queueitem ${st}"><div class="qi-top"><span class="qi-name">${esc(a.target_name)}</span><span class="qi-badge ${st}">${st.toUpperCase()}</span></div>
                <div class="qi-reason">${esc(a.reason)}</div>
                <div class="qi-meta">ID ${esc(a.target_id)} · by ${esc(a.officer_name)} · ${esc(a.time_str)} ${stateBadge}${a.decided_by?(' · '+(a.state)+' by '+esc(a.decided_by)):''}</div>
                ${acts}</div>`;
        }).join('');
    }catch(e){$('queueList').innerHTML='<div class="center">Could not load.</div>';}
}
async function decide(id,ok){
    try{await api('/api/action/decide',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action_id:id,approve:ok})});}catch(e){}
    loadQueue();
}

/* ---- CAMERA ---- */
async function openCam(videoEl){
    stopCam();
    try{stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment',width:{ideal:1280},height:{ideal:1280}},audio:false});videoEl.srcObject=stream;videoEl.style.display='block';return true;}
    catch(e){return false;}
}
function stopCam(){if(stream){stream.getTracks().forEach(t=>t.stop());stream=null;}}
function grab(videoEl,canvasEl){const c=canvasEl;c.width=videoEl.videoWidth;c.height=videoEl.videoHeight;c.getContext('2d').drawImage(videoEl,0,0);return c;}

/* ---- PERSON ---- */
async function startPersonCam(){
    $('pResult').innerHTML='';$('pStatus').textContent='';
    $('pImg').style.display='none';$('pVideo').style.display='block';$('pCapBtn').disabled=false;
    const ok=await openCam($('pVideo'));
    if(!ok)$('pStatus').textContent='Camera blocked. Use “upload a photo”.';
}
$('pFile').addEventListener('change',e=>{const f=e.target.files[0];if(!f)return;stopCam();const img=$('pImg');img.onload=()=>{const c=$('pCanvas');c.width=img.naturalWidth;c.height=img.naturalHeight;c.getContext('2d').drawImage(img,0,0);faceSearchFromCanvas();};img.src=URL.createObjectURL(f);img.style.display='block';$('pVideo').style.display='none';});
function capturePerson(){
    if(!$('pVideo').videoWidth){$('pStatus').textContent='Camera not ready.';return;}
    grab($('pVideo'),$('pCanvas'));
    const img=$('pImg');img.src=$('pCanvas').toDataURL('image/jpeg',.9);img.style.display='block';$('pVideo').style.display='none';
    faceSearchFromCanvas();
}
function faceSearchFromCanvas(){
    $('pCapBtn').disabled=true;$('pStatus').innerHTML='<span class="spin" style="border-color:#cbd5e1;border-top-color:#0a2a5e"></span> Matching against registry…';$('pResult').innerHTML='';
    $('pCanvas').toBlob(async blob=>{
        const fd=new FormData();fd.append('file',blob,'face.jpg');
        try{
            const r=await api('/api/search/face?threshold=0.38',{method:'POST',body:fd});
            const d=await r.json();$('pCapBtn').disabled=false;$('pStatus').textContent='';
            renderFace(d);
        }catch(e){$('pCapBtn').disabled=false;$('pStatus').textContent='Error: '+e.message;}
    },'image/jpeg',.9);
}
function renderFace(d){
    if(!d.success){$('pResult').innerHTML='<div class="result"><div class="banner none"><i class="fas fa-user-slash"></i> No Match</div><div class="body center">'+esc(d.error||'No matching person found.')+'<br><br><button class="bigbtn ghost" onclick="startPersonCam()">Try again</button></div></div>';return;}
    const p=d.person||{};const wl=(d.watchlist_status||'').toLowerCase();
    lastPerson=p;
    let cls='ok',head='<i class="fas fa-circle-check"></i> Identity Confirmed';
    if(wl==='wanted'){cls='wanted';head='<i class="fas fa-triangle-exclamation"></i> WANTED — ALERT';}
    else if(wl==='missing'){cls='missing';head='<i class="fas fa-triangle-exclamation"></i> MISSING PERSON';}
    const photo=`<img class="subjphoto" src="/image/${encodeURIComponent(p.id)}" onerror="imgFallback(this,'${ini(p.name)}')">`;
    const q=encodeURIComponent(p.id||p.name||'');
    const canStatus=PERMS.includes('propose_status');
    const statusBtn=canStatus?`<button class="statusbtn" onclick="openStatus('${esc(p.id)}','${esc((p.name||'').replace(/'/g,''))}')"><i class="fas fa-flag"></i> ${PERMS.includes('direct_status')?'Update Status':'Flag / Request Status'}</button>`:'';
    $('pResult').innerHTML=`<div class="result"><div class="banner ${cls}">${head}</div><div class="body">
        ${photo}
        <div class="simbadge"><i class="fas fa-bullseye"></i> ${Math.round((d.similarity||0)*100)}% match</div>
        <div class="subjname">${esc(p.name)}</div>
        <div class="subjid">National ID ${esc(p.id||'N/A')}</div>
        ${p.father_name?rkv('Father',p.father_name):''}
        ${rkv('Phone',p.phone||'—')}
        ${rkv('DOB (BS)',p.dob||'—')}
        ${rkv('Citizenship',p.citizenship_no||'—')}
        ${rkv('District',p.district||'—')}
        ${statusBtn}
        <div class="linkbtns"><a href="/?q=${q}" target="_blank">Full profile</a><a href="/graph?q=${q}" target="_blank">Relationship graph</a></div>
    </div></div>`;
}
let lastPerson=null;
function rkv(k,v){return `<div class="rkv"><span class="k">${esc(k)}</span><span class="v">${esc(v)}</span></div>`;}

/* ---- VEHICLE ---- */
async function startVehicleCam(){
    $('vResult').innerHTML='';$('vStatus').textContent='';$('vFields').style.display='none';$('vLookBtn').style.display='none';$('vBar').style.display='none';
    $('vImg').style.display='none';$('vVideo').style.display='block';$('vCapBtn').disabled=false;$('vCapBtn').innerHTML='<i class="fas fa-crosshairs"></i> Capture';$('vCapBtn').onclick=captureVehicle;
    const ok=await openCam($('vVideo'));
    if(!ok)$('vStatus').textContent='Camera blocked. Use “upload a photo”.';
}
$('vFile').addEventListener('change',e=>{const f=e.target.files[0];if(!f)return;stopCam();const img=$('vImg');img.onload=()=>{const c=$('vCanvas');c.width=img.naturalWidth;c.height=img.naturalHeight;c.getContext('2d').drawImage(img,0,0);readPlate();};img.src=URL.createObjectURL(f);img.style.display='block';$('vVideo').style.display='none';});
function captureVehicle(){
    if(!$('vVideo').videoWidth){$('vStatus').textContent='Camera not ready.';return;}
    grab($('vVideo'),$('vCanvas'));
    const img=$('vImg');img.src=$('vCanvas').toDataURL('image/jpeg',.92);img.style.display='block';$('vVideo').style.display='none';
    readPlate();
}
function preprocPlate(){
    // Crop the central band, upscale, grayscale, then Otsu-binarize to clean black-on-white.
    const src=$('vCanvas'); const cw=src.width, ch=src.height;
    const x0=Math.floor(cw*0.02), y0=Math.floor(ch*0.12), w=Math.floor(cw*0.96), h=Math.floor(ch*0.76);
    const scale=Math.max(2,Math.min(4,Math.round(1300/Math.max(1,w))));
    const work=document.createElement('canvas'); work.width=w*scale; work.height=h*scale;
    const wx=work.getContext('2d',{willReadFrequently:true});
    wx.imageSmoothingEnabled=true; wx.imageSmoothingQuality='high';
    wx.drawImage(src,x0,y0,w,h,0,0,work.width,work.height);
    const im=wx.getImageData(0,0,work.width,work.height), a=im.data;
    const N=work.width*work.height, hist=new Array(256).fill(0);
    for(let i=0;i<a.length;i+=4){const g=(0.299*a[i]+0.587*a[i+1]+0.114*a[i+2])|0;a[i]=a[i+1]=a[i+2]=g;hist[g]++;}
    // Otsu's threshold
    let sum=0; for(let t=0;t<256;t++) sum+=t*hist[t];
    let sumB=0,wB=0,maxV=0,thr=128;
    for(let t=0;t<256;t++){wB+=hist[t]; if(!wB)continue; const wF=N-wB; if(!wF)break; sumB+=t*hist[t];
        const mB=sumB/wB, mF=(sum-sumB)/wF, v=wB*wF*(mB-mF)*(mB-mF); if(v>maxV){maxV=v;thr=t;}}
    let dark=0; for(let i=0;i<a.length;i+=4) if(a[i]<thr) dark++;
    const inv = dark > N*0.5;  // keep dark text on white background regardless of plate colour
    for(let i=0;i<a.length;i+=4){let v=a[i]<thr?0:255; if(inv)v=255-v; a[i]=a[i+1]=a[i+2]=v;}
    wx.putImageData(im,0,0);
    return work;
}
let plateWorker=null;
async function getPlateWorker(){
    if(plateWorker) return plateWorker;
    plateWorker=await Tesseract.createWorker('eng+nep');
    try{ await plateWorker.setParameters({
        tessedit_char_whitelist:'0123456789०१२३४५६७८९',   // digits only (English + Devanagari)
        tessedit_pageseg_mode:'6'                           // a uniform block (handles 1- or 2-line plates)
    }); }catch(e){}
    return plateWorker;
}
async function readPlate(){
    showFields();
    const bar=$('vBar');bar.style.display='block';bar.firstElementChild.style.width='40%';
    $('vStatus').textContent='Reading plate numbers…';
    try{
        const blob=await new Promise(res=>$('vCanvas').toBlob(res,'image/jpeg',0.92));
        const fd=new FormData(); fd.append('file',blob,'plate.jpg');
        const r=await api('/api/ocr/plate',{method:'POST',body:fd});
        const d=await r.json();
        bar.firstElementChild.style.width='100%';
        if(d.ok && (d.licence||d.lot||d.code||d.symbol)){
            if(d.lot)$('f_lot').value=d.lot;
            if(d.licence)$('f_lic').value=d.licence;
            if(d.code)$('f_code').value=d.code;
            if(d.symbol)$('f_sym').value=d.symbol;
            const got=[]; if(d.code)got.push('code'); if(d.lot)got.push('lot'); if(d.symbol)got.push('symbol'); if(d.licence)got.push('licence');
            const eng=d.engine==='anpr'?'<span style="color:#0a2a5e">[ANPR model]</span> ':'';
            $('vStatus').innerHTML=`${eng}<b style="color:#15803d">Read ${got.join(' + ')||'nothing'}.</b> Check/correct the fields below, then look up.`;
        } else {
            $('vStatus').innerHTML="Couldn't read the numbers — type them and tap code/symbol below.";
        }
    }catch(e){ $('vStatus').textContent='OCR unavailable — type the numbers and tap code/symbol below.'; }
}
function parsePlate(raw){
    let t=raw.replace(/[०-९]/g,d=>DEV[d]||d);          // Devanagari digits -> ASCII
    // OCR digit-confusion safety net (if a look-alike letter slipped past the whitelist)
    t=t.replace(/[OoQD]/g,'0').replace(/[Il|!]/g,'1').replace(/[Zz]/g,'2')
       .replace(/[Ss]/g,'5').replace(/B/g,'8').replace(/G/g,'6').replace(/[Tt]/g,'7');
    const dev=(t.match(/[ऀ-ॿ]+/g)||[]);
    const num=(t.match(/[0-9]+/g)||[]);
    if(dev[0])$('f_code').value=dev[0];
    if(dev[1])$('f_sym').value=dev[1];
    const four=num.find(n=>n.length>=4);
    const lot=num.find(n=>n.length>0 && n.length<4);
    if(four){
        $('f_lic').value=four.slice(-4);
        if(four.length>4) $('f_lot').value=four.slice(0,four.length-4);   // merged lot+licence
    }
    if(lot)$('f_lot').value=lot;
    showFields();
    const got=[]; if($('f_lot').value)got.push('lot'); if($('f_lic').value)got.push('licence');
    $('vStatus').innerHTML = got.length
        ? `<b style="color:#15803d">Read ${got.join(' + ')}.</b> Now tap the province code &amp; symbol below, check the numbers, then look up.`
        : `Couldn't read the numbers clearly — type them and tap code/symbol below.`;
}
const V_CODES=['बा','को','लु','ग','सी','ना','मे','सु','प्र','का','ज','गण'];
const V_SYMS=['च','प','ख','ब','क','ज','घ','य','द','ह','म','भे'];
let chipsBuilt=false;
function buildChips(){
    if(chipsBuilt) return; chipsBuilt=true;
    const add=(arr,cont,fid)=>{const el=$(cont);arr.forEach(v=>{const c=document.createElement('span');c.className='chip';c.textContent=v;c.onclick=()=>{$(fid).value=v;};el.appendChild(c);});};
    add(V_CODES,'vCodeChips','f_code'); add(V_SYMS,'vSymChips','f_sym');
}
function showFields(){$('vFields').style.display='grid';$('vChips').style.display='block';$('vLookBtn').style.display='flex';buildChips();}
let lastPlate=null;
async function vehicleLookup(){
    const body={code:$('f_code').value,lotno:$('f_lot').value,symbol:$('f_sym').value,licenceno:$('f_lic').value};
    lastPlate=body;
    $('vResult').innerHTML='<div class="center"><span class="spin" style="border-color:#cbd5e1;border-top-color:#0a2a5e"></span> Querying registry…</div>';
    try{
        const r=await api('/api/vehicle/lookup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        const d=await r.json();renderVehicle(d);
    }catch(e){$('vResult').innerHTML='<div class="center">Error: '+esc(e.message)+'</div>';}
}
function renderVehicle(d){
    const intel=d.intel||{}; let html='';
    // Stolen / lost flag
    if(intel.flag){const fl=intel.flag;
        html+=`<div class="stolen"><div class="st"><i class="fas fa-triangle-exclamation"></i> ${esc((fl.status||'').toUpperCase())} VEHICLE</div>
            <div style="margin-top:6px;font-size:.88rem;color:#7f1d1d">${esc(fl.reason||'')}</div>
            <div class="qi-meta" style="margin-top:4px">Reported by ${esc(fl.reported_by||'')} · ${esc(fl.reported_at||'')}${(fl.sightings&&fl.sightings.length)?(' · '+fl.sightings.length+' prior sighting(s)'):''}</div>
            <button class="bigbtn red" style="width:100%;margin-top:10px" onclick="markSpotted()"><i class="fas fa-location-crosshairs"></i> Mark as Spotted</button></div>`;
    }
    // Fines
    if((intel.fines||[]).length){
        html+=`<div class="fines"><div class="ft"><i class="fas fa-receipt"></i> Unpaid Fines — Rs. ${esc(intel.total_due)}</div>`+
            intel.fines.map(f=>`<div class="fine-row"><span>${esc(f.reason)} <span style="color:#94a3b8">(${esc(f.date)})</span></span><b>Rs. ${esc(f.amount)}</b></div>`).join('')+`</div>`;
    } else if(intel.fines){
        html+=`<div style="background:#ecfdf5;border:1px solid #bbf7d0;color:#15803d;border-radius:13px;padding:11px 14px;margin-bottom:12px;font-weight:600"><i class="fas fa-circle-check"></i> No unpaid fines.</div>`;
    }
    // Registry result
    if(d.ok){
        const j=d.api_response_json;let rows='';
        if(j&&typeof j==='object'){for(const[k,v]of Object.entries(j)){if(typeof v==='object')continue;rows+=rkv(k,v);}}
        let owner='';const o=d.osint;
        if(o&&(o.by_citizenship||[]).length){const c=o.by_citizenship[0];const nm=[c.first_name,c.middle_name,c.last_name].filter(Boolean).join(' ');const q=encodeURIComponent(c.id||nm);
            owner=`<div style="margin-top:14px;border-top:2px solid var(--line);padding-top:12px"><div style="color:#15803d;font-weight:700;font-size:.82rem;margin-bottom:6px"><i class="fas fa-link"></i> Linked registered owner</div><div class="subjname" style="font-size:1.1rem">${esc(nm||'Unknown')}</div><div class="subjid">ID ${esc(c.id||'N/A')}</div>${rkv('Phone',c.phone||'—')}${rkv('District',c.district||'—')}<div class="linkbtns"><a href="/?q=${q}" target="_blank">Profile</a><a href="/graph?q=${q}" target="_blank">Graph</a></div></div>`;}
        html+=`<div class="result"><div class="banner ok"><i class="fas fa-car-side"></i> Vehicle Registry</div><div class="body">${rows||'<div class="center">No structured fields returned.</div>'}${owner}</div></div>`;
    } else if(!intel.flag && !(intel.fines||[]).length){
        const m=(d.details&&d.details.join)?d.details.join('<br>'):(d.error||'Lookup failed');
        html+=`<div class="result"><div class="banner none"><i class="fas fa-circle-xmark"></i> Not Found</div><div class="body">${m}</div></div>`;
    }
    $('vResult').innerHTML=html||'<div class="center">No data.</div>';
}
async function markSpotted(){
    try{
        const r=await api('/api/vehicle/spotted',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.assign({location:'Current patrol location'},lastPlate))});
        const d=await r.json();
        $('vStatus').innerHTML=d.success?'<b style="color:#15803d">✅ Sighting logged — Area Command notified.</b>':esc(d.error||'Failed');
    }catch(e){}
}

/* ---- LIVE ALERTS + PUSH NOTIFICATIONS ---- */
let notifSince=0, notifPoll=null, notifCache=[], unreadN=0, swReg=null;

async function registerSW(){
    if(swReg) return swReg;
    if(!('serviceWorker' in navigator)) return null;
    try{ swReg = await navigator.serviceWorker.register('/sw.js'); }catch(e){ swReg=null; }
    return swReg;
}
function urlB64ToUint8(b64){const pad='='.repeat((4-b64.length%4)%4);const s=(b64+pad).replace(/-/g,'+').replace(/_/g,'/');const raw=atob(s);return Uint8Array.from([...raw].map(c=>c.charCodeAt(0)));}

// Web push is best-effort: it needs a secure context (valid TLS). If the browser
// refuses to subscribe (e.g. self-signed cert), the in-app poller below still
// delivers every alert live — push just adds lock-screen notifications on top.
async function setupPush(){
    try{
        if(!OFFICER || !('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return;
        const reg=await registerSW(); if(!reg) return;
        if(Notification.permission==='denied') return;
        if(Notification.permission==='default'){ showEnablePrompt(); return; }  // need a user gesture
        await doSubscribe(reg);
    }catch(e){}
}
async function doSubscribe(reg){
    try{
        const key=(await (await fetch('/api/push/key')).json()).public_key;
        if(!key) return false;
        let sub=await reg.pushManager.getSubscription();
        if(!sub) sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:urlB64ToUint8(key)});
        await api('/api/push/subscribe',{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({officer_id:OFFICER.id,subscription:sub.toJSON()})});
        hideEnablePrompt(); return true;
    }catch(e){ return false; }
}
async function enableAlerts(){
    try{
        if(!('Notification' in window)){ hideEnablePrompt(); return; }
        const perm=await Notification.requestPermission();
        if(perm!=='granted'){ return; }
        const reg=await registerSW(); if(reg) await doSubscribe(reg);
        hideEnablePrompt();
    }catch(e){}
}
function showEnablePrompt(){ const e=$('alertEnable'); if(e) e.style.display='flex'; }
function hideEnablePrompt(){ const e=$('alertEnable'); if(e) e.style.display='none'; }

function startAlertsPolling(){ stopAlertsPolling(); notifPoll=setInterval(refreshNotifs,10000); }
function stopAlertsPolling(){ if(notifPoll){clearInterval(notifPoll);notifPoll=null;} }

async function refreshNotifs(initial){
    if(!OFFICER) return;
    try{
        const r=await api('/api/notifications?officer_id='+encodeURIComponent(OFFICER.id)+'&since_id='+notifSince);
        const d=await r.json();
        const fresh=d.notifications||[];               // newest-first from server
        if(fresh.length){
            fresh.forEach(n=>{ if(n.id>notifSince) notifSince=n.id; });
            notifCache=fresh.concat(notifCache).slice(0,100);
            if(!initial) fresh.slice().reverse().forEach(showToast);
        }
        unreadN=d.unread||0; renderBell();
    }catch(e){}
}
function renderBell(){
    const b=$('bellBadge'); if(!b) return;
    if(unreadN>0){ b.textContent=unreadN>99?'99+':unreadN; b.style.display='flex'; }
    else b.style.display='none';
}
function notifClass(n){const s=(((n.data&&n.data.status)||n.type)||'').toLowerCase();
    if(s.indexOf('wanted')>=0)return'wanted'; if(s.indexOf('missing')>=0)return'missing'; return'';}
function notifIcon(n){const c=notifClass(n), t=(n.type||'');
    if(c==='wanted')return'fa-triangle-exclamation'; if(c==='missing')return'fa-person-circle-question';
    if(t.indexOf('cctv')>=0||t.indexOf('wifi')>=0)return'fa-satellite-dish';
    if(t.indexOf('assign')>=0)return'fa-map-pin'; return'fa-bullhorn';}
function showToast(n){
    const host=$('toastHost'); if(!host) return;
    const cls=notifClass(n);
    const el=document.createElement('div'); el.className='toast'+(cls?(' '+cls):'');
    el.innerHTML='<div class="ti"><i class="fas '+notifIcon(n)+'"></i></div>'+
        '<div class="tt"><b>'+esc(n.title)+'</b><span>'+esc(n.body)+'</span></div>'+
        '<button class="tx"><i class="fas fa-xmark"></i></button>';
    el.querySelector('.tx').onclick=(ev)=>{ev.stopPropagation();el.remove();};
    el.onclick=()=>openNotifs();
    host.appendChild(el);
    if(navigator.vibrate && cls){ try{navigator.vibrate([120,60,120]);}catch(e){} }
    setTimeout(()=>{el.style.transition='opacity .4s';el.style.opacity='0';setTimeout(()=>el.remove(),400);}, cls?9000:6000);
}
function openNotifs(){
    renderNotifList();
    $('notifSheet').classList.add('on');
    const ids=notifCache.filter(n=>!n.read).map(n=>n.id);
    notifCache.forEach(n=>n.read=true); unreadN=0; renderBell();
    if(ids.length && OFFICER) api('/api/notifications/read',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({officer_id:OFFICER.id,ids:ids})}).catch(()=>{});
}
function closeNotifs(){ $('notifSheet').classList.remove('on'); }
function renderNotifList(){
    const box=$('notifList');
    if(!notifCache.length){ box.innerHTML='<div class="notifempty"><i class="fas fa-bell-slash" style="font-size:1.6rem;opacity:.5"></i><br><br>No alerts yet.</div>'; return; }
    box.innerHTML=notifCache.map(n=>'<div class="notifitem '+notifClass(n)+' '+(n.read?'':'unread')+'">'+
        '<div class="nt"><i class="fas '+notifIcon(n)+'" style="margin-right:7px;color:var(--navy)"></i>'+esc(n.title)+'</div>'+
        '<div class="nb">'+esc(n.body)+'</div>'+
        '<div class="nm">'+esc(n.time_str||'')+'</div></div>').join('');
}

boot();
</script>
</body>
</html>"""


# ==================== Control-room dispatch console ====================
@router.get("/dispatch", response_class=HTMLResponse)
async def dispatch_console():
    return HTMLResponse(DISPATCH_HTML)


DISPATCH_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Control Room — Radio Dispatch · Nepal Police</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
<style>
*{margin:0;padding:0;box-sizing:border-box;font-family:'Segoe UI',system-ui,sans-serif}
body{background:#0b1220;color:#e2e8f0;min-height:100vh;padding:18px}
.top{display:flex;align-items:center;gap:12px;border-bottom:1px solid #1e293b;padding-bottom:14px;margin-bottom:16px}
.top h1{font-size:1.2rem;font-weight:800;color:#fff}
.top .np{font-size:.78rem;color:#94a3b8}
.led{width:11px;height:11px;border-radius:50%;background:#475569;margin-left:auto}
.led.on{background:#22c55e;box-shadow:0 0 0 4px rgba(34,197,94,.18)}
.grid{display:grid;grid-template-columns:1fr 1.2fr;gap:16px}
@media(max-width:760px){.grid{grid-template-columns:1fr}}
.panel{background:#111a2e;border:1px solid #1e293b;border-radius:14px;padding:15px}
.panel h2{font-size:.82rem;text-transform:uppercase;letter-spacing:.6px;color:#94a3b8;margin-bottom:12px}
.chan{display:flex;align-items:center;gap:11px;background:#0e1729;border:1px solid #1e293b;border-radius:11px;padding:11px 13px;margin-bottom:9px}
.chan.live{border-color:#22c55e;background:#0f2418}
.chan .dot{width:30px;height:30px;border-radius:8px;background:#1d4ed8;display:flex;align-items:center;justify-content:center;color:#fff;flex-shrink:0}
.chan .nm{font-weight:700;color:#fff;font-size:.95rem}
.chan .mt{font-size:.74rem;color:#94a3b8}
.chan .tag{margin-left:auto;font-size:.74rem;font-weight:700;color:#22c55e;display:none}
.chan.live .tag{display:inline-block;animation:bl 1s infinite}
@keyframes bl{0%,100%{opacity:.45}50%{opacity:1}}
.log{height:300px;overflow-y:auto;display:flex;flex-direction:column;gap:6px;font-size:.84rem}
.le{display:flex;gap:9px;padding:7px 9px;background:#0e1729;border-radius:8px}
.le .tm{color:#64748b;font-variant-numeric:tabular-nums;flex-shrink:0}
.le .cn{color:#38bdf8;font-weight:700}
.le.rx{border-left:3px solid #22c55e}
.le.tx{border-left:3px solid #f59e0b}
.bar{margin-top:16px;display:flex;flex-direction:column;gap:12px;align-items:center}
select{background:#0e1729;color:#fff;border:1px solid #334155;border-radius:9px;padding:10px 12px;font-size:.92rem;width:100%}
.ptt{width:160px;height:160px;border-radius:50%;border:none;background:radial-gradient(circle at 50% 35%,#1d4ed8,#0a2a5e);color:#fff;font-weight:800;font-size:.9rem;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;cursor:pointer;user-select:none;touch-action:none;box-shadow:0 10px 26px rgba(29,78,216,.4)}
.ptt i{font-size:2.2rem}
.ptt.active{background:radial-gradient(circle at 50% 35%,#ef4444,#991b1b);box-shadow:0 0 0 9px rgba(185,28,28,.2)}
.ptt:disabled{opacity:.5;cursor:not-allowed}
.status{font-weight:700;padding:7px 14px;border-radius:20px;background:#1e293b;color:#cbd5e1;font-size:.88rem}
.status.live{background:#3f2d0a;color:#fbbf24}.status.rx{background:#0f2418;color:#4ade80}.status.busy{background:#3b1018;color:#f87171}
.enable{background:#1d4ed8;color:#fff;border:none;border-radius:10px;padding:13px 20px;font-weight:700;font-size:.95rem;cursor:pointer;width:100%}
.hint{color:#64748b;font-size:.76rem;text-align:center}
</style>
</head>
<body>
<div class="top">
    <i class="fas fa-tower-broadcast" style="font-size:1.6rem;color:#38bdf8"></i>
    <div><div class="np">नेपाल प्रहरी · Command &amp; Control</div><h1>Radio Dispatch — Control Room</h1></div>
    <div class="led" id="led"></div>
</div>

<button class="enable" id="enableBtn" onclick="enableAudio()"><i class="fas fa-volume-high"></i> Enable Monitor Audio (click once)</button>

<div class="grid" id="grid" style="display:none">
    <div class="panel">
        <h2>Active Nets <span id="netCount" style="color:#fff"></span></h2>
        <div id="chans"></div>
        <div class="bar">
            <div class="status" id="status">Monitoring all nets</div>
            <select id="chanSel"></select>
            <button class="ptt" id="ptt" onpointerdown="txDown(event)" onpointerup="txUp(event)" onpointerleave="txUp(event)" onpointercancel="txUp(event)" oncontextmenu="return false">
                <i class="fas fa-microphone"></i><span>HOLD<br>TO TALK</span>
            </button>
            <div class="hint">Audio from every net is heard automatically. Hold to transmit to the selected net.</div>
        </div>
    </div>
    <div class="panel">
        <h2>Live Transmission Log</h2>
        <div class="log" id="log"></div>
    </div>
</div>

<script>
const $=id=>document.getElementById(id);
const RATE=16000;
let ws=null, ctx=null, playTime=0, stream=null, talking=false, src=null, proc=null, sink=null;
let chans=[], talkingMap={};
function wsBase(){ return (location.protocol==='https:'?'wss':'ws')+'://'+location.host; }
function led(on){ $('led').classList.toggle('on',!!on); }
function audio(){ if(!ctx){ try{ ctx=new (window.AudioContext||window.webkitAudioContext)(); playTime=0; }catch(e){ return null; } } if(ctx.state==='suspended') ctx.resume(); return ctx; }
function enableAudio(){ audio(); $('enableBtn').style.display='none'; $('grid').style.display='grid'; connect(); }

function connect(){
    ws=new WebSocket(wsBase()+'/ws/ptt?monitor=1&officer_id=control-room');
    ws.binaryType='arraybuffer';
    ws.onopen=()=>led(true);
    ws.onclose=()=>{ led(false); setTimeout(connect,3000); };
    ws.onmessage=ev=>{ if(typeof ev.data==='string'){ try{ onMsg(JSON.parse(ev.data)); }catch(e){} } else { playFrame(ev.data); } };
}
function onMsg(m){
    if(m.type==='mon_hello'||m.type==='mon_channels'){ chans=m.channels||[]; renderChans(); }
    else if(m.type==='rx_start'){ talkingMapSet(m.channel,m.name); logLine('rx',m.channel_name||m.channel, (m.name||'?')+' — talking'); setStatus('rx','🔊 '+(m.name||'?')+' on '+(m.channel_name||m.channel)); }
    else if(m.type==='rx_end'){ talkingMapSet(m.channel,null); if(!talking) setStatus('','Monitoring all nets'); }
    else if(m.type==='busy'){ setStatus('busy','Net busy: '+(m.by||'')); }
}
function talkingMapSet(cid,name){ talkingMap[cid]=name; const c=chans.find(x=>x.channel===cid); if(c) c.talking=name; renderChans(); }
function renderChans(){
    $('netCount').textContent='('+chans.length+')';
    $('chans').innerHTML = chans.length? chans.map(c=>`
        <div class="chan${c.talking?' live':''}">
            <div class="dot"><i class="fas fa-users"></i></div>
            <div><div class="nm">${esc(c.name)}</div><div class="mt">${c.members} on net${c.talking?' · '+esc(c.talking)+' talking':''}</div></div>
            <span class="tag"><i class="fas fa-volume-high"></i> LIVE</span>
        </div>`).join('') : '<div class="hint">No units on the radio yet.</div>';
    const sel=$('chanSel'), cur=sel.value;
    sel.innerHTML=chans.map(c=>`<option value="${esc(c.channel)}">Talk to: ${esc(c.name)} (${c.members})</option>`).join('');
    if(cur && chans.some(c=>c.channel===cur)) sel.value=cur;
    $('ptt').disabled = !chans.length;
}
function setStatus(cls,txt){ const s=$('status'); s.className='status '+(cls||''); s.textContent=txt; }
function logLine(kind,chan,txt){ const l=$('log'); const t=new Date().toLocaleTimeString();
    const d=document.createElement('div'); d.className='le '+kind;
    d.innerHTML=`<span class="tm">${t}</span><span><span class="cn">[${esc(chan)}]</span> ${esc(txt)}</span>`;
    l.insertBefore(d,l.firstChild); while(l.children.length>80) l.removeChild(l.lastChild);
}
function esc(s){ return (s==null?'':String(s)).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }

// playback (hear every net)
function playFrame(ab){ const c=audio(); if(!c) return; const i16=new Int16Array(ab); if(!i16.length) return;
    const f=new Float32Array(i16.length); for(let i=0;i<i16.length;i++) f[i]=i16[i]/32768;
    let b; try{ b=c.createBuffer(1,f.length,RATE); }catch(e){ return; }
    if(b.copyToChannel) b.copyToChannel(f,0); else b.getChannelData(0).set(f);
    const s=c.createBufferSource(); s.buffer=b; s.connect(c.destination);
    const now=c.currentTime; if(playTime<now+0.02) playTime=now+0.12; try{ s.start(playTime); }catch(e){} playTime+=b.duration;
}
function downsample(f32,inR,outR){ if(inR===outR){ const o=new Int16Array(f32.length); for(let i=0;i<f32.length;i++){let s=Math.max(-1,Math.min(1,f32[i]));o[i]=s<0?s*32768:s*32767;} return o; }
    const r=inR/outR, n=Math.floor(f32.length/r); if(n<=0) return null; const o=new Int16Array(n);
    for(let i=0;i<n;i++){ let s=Math.max(-1,Math.min(1,f32[Math.floor(i*r)]||0)); o[i]=s<0?s*32768:s*32767; } return o; }

// dispatch (talk to selected net)
async function txDown(ev){ if(ev)ev.preventDefault(); if(talking) return;
    const cid=$('chanSel').value; if(!cid){ setStatus('busy','No net selected'); return; }
    if(!ws||ws.readyState!==1){ setStatus('busy','Reconnecting…'); return; }
    const c=audio(); if(!c) return;
    try{ if(!stream) stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}}); }
    catch(e){ setStatus('busy','Mic blocked — allow microphone'); return; }
    talking=true; $('ptt').classList.add('active');
    try{ ws.send(JSON.stringify({type:'talk_start',channel:cid})); }catch(e){}
    setStatus('live','● Dispatching to '+ (chans.find(x=>x.channel===cid)||{}).name);
    logLine('tx', (chans.find(x=>x.channel===cid)||{}).name||cid, 'Control Room — transmitting');
    try{ src=c.createMediaStreamSource(stream); proc=c.createScriptProcessor(4096,1,1); sink=c.createGain(); sink.gain.value=0;
        proc.onaudioprocess=e=>{ if(!talking||!ws||ws.readyState!==1) return; const p=downsample(e.inputBuffer.getChannelData(0),c.sampleRate,RATE); if(p) try{ ws.send(p.buffer); }catch(err){} };
        src.connect(proc); proc.connect(sink); sink.connect(c.destination);
    }catch(e){ txUp(); }
}
function txUp(ev){ if(ev)ev.preventDefault(); if(!talking) return; talking=false; $('ptt').classList.remove('active');
    try{ if(proc){ proc.onaudioprocess=null; proc.disconnect(); } }catch(e){} try{ if(src) src.disconnect(); }catch(e){} try{ if(sink) sink.disconnect(); }catch(e){}
    proc=src=sink=null; try{ ws.send(JSON.stringify({type:'talk_end'})); }catch(e){} setStatus('','Monitoring all nets');
}
</script>
</body>
</html>"""
