#!/usr/bin/env python3
"""
Nepal Police Intelligence Agent – Dual Mode (Instant / Expert)
All-in-one: DuckDB, Ollama, avatar, hard‑coded greetings, fast AI fallback.
FIXED: Citizens table now uses correct column names (id, dob_np).
"""

import os, sys, re, json, duckdb, ollama, threading
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

# ---------- Config ----------
JSONL_FILES = {
    "citizens": "doit_complete.jsonl",
    "leaks":    "nepal_leaks.jsonl",
    "telegram": "tgusernum.jsonl",
}
PORT = 8000
FAST_MODEL = "tinyllama"
TIMEOUT = 2
MAX_TOKENS = 30

HARD_RESPONSES = {
    "hey": "Hey! How can I help you today?",
    "hello": "Hello! I'm here to assist you.",
    "hi": "Hi there! What can I do for you?",
    "who are you": "I am a large language model created by cmdnepal, a proud AI bot for OSINT and for cyber works.",
    "what are you": "I am a large language model created by cmdnepal, a proud AI bot for OSINT and for cyber works.",
}

DB = duckdb.connect(':memory:')
for view, fname in JSONL_FILES.items():
    if os.path.exists(fname):
        DB.execute(f"CREATE VIEW {view} AS SELECT * FROM read_ndjson_auto('{fname}')")
        print(f"✅ {view}: {DB.execute(f'SELECT COUNT(*) FROM {view}').fetchone()[0]} records")
    else:
        print(f"⚠️  {fname} not found – {view} unavailable")

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory="."), name="static")

LAST_LEAK = {"domain": "", "records": []}

def looks_like_domain(t): return bool(re.search(r'\b[\w.-]+\.(np|com|org|net|gov|edu)\b', t, re.I))
def looks_like_phone(t): return bool(re.search(r'\b\d{7,10}\b', t))
def looks_like_username(t): return bool(re.search(r'@\w+', t))

def search_tables(q: str):
    results = {}
    # Citizens – corrected column names
    if any(w in q.lower() for w in ["name","phone","born","age","citizen"]) or looks_like_phone(q) or not any([looks_like_domain(q), looks_like_username(q)]):
        if os.path.exists(JSONL_FILES["citizens"]):
            df = DB.execute("""
                SELECT first_name, middle_name, last_name, phone, id AS applicant_id, dob_np AS date_of_birth
                FROM citizens
                WHERE LOWER(first_name||' '||middle_name||' '||last_name) LIKE ?
                   OR CAST(phone AS VARCHAR) LIKE ?
                   OR CAST(id AS VARCHAR) LIKE ?
                LIMIT 10
            """, (f"%{q}%", f"%{q}%", f"%{q}%")).fetchdf()
            if not df.empty:
                results["citizens"] = df.to_dict(orient='records')

    # Leaks – unchanged
    if looks_like_domain(q) or any(w in q.lower() for w in ["leak","password","credential","breach"]):
        domain_match = re.search(r'[\w.-]+\.(np|com|org|net|gov|edu)', q)
        domain = domain_match.group(0) if domain_match else q
        df = DB.execute("""
            SELECT domain, user, password FROM leaks
            WHERE LOWER(domain) LIKE ? OR LOWER(user) LIKE ? OR LOWER(password) LIKE ? LIMIT 10
        """, (f"%{domain}%", f"%{q}%", f"%{q}%")).fetchdf()
        if not df.empty:
            results["leaks"] = df.to_dict(orient='records')
            LAST_LEAK["domain"] = domain
            LAST_LEAK["records"] = results["leaks"]

    # Telegram – unchanged
    if looks_like_username(q) or any(w in q.lower() for w in ["telegram","username","tg"]):
        username_match = re.search(r'@\w+', q)
        search_term = username_match.group(0) if username_match else q
        df = DB.execute("""
            SELECT username, phone, user_id FROM telegram
            WHERE LOWER(username) LIKE ? OR CAST(phone AS VARCHAR) LIKE ? OR CAST(user_id AS VARCHAR) LIKE ? LIMIT 10
        """, (f"%{search_term}%", f"%{q}%", f"%{q}%")).fetchdf()
        if not df.empty: results["telegram"] = df.to_dict(orient='records')

    return results

def call_ai_with_timeout(prompt, max_tokens=MAX_TOKENS):
    result = [None]
    def _run():
        try:
            resp = ollama.generate(model=FAST_MODEL, prompt=prompt,
                                   options={"temperature": 0.0, "num_predict": max_tokens})
            result[0] = resp['response'].strip()
        except:
            pass
    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(timeout=TIMEOUT)
    return result[0]

def fast_ai_summary(question: str, records: list) -> str:
    if not records:
        return ""
    sample = records[:2]
    data_text = "\n".join(f"{r['user']}:{r['password']}" for r in sample)
    prompt = f"Leaked accounts for '{LAST_LEAK['domain']}': {data_text}. In ONE sentence, state the impact and immediate action."
    summary = call_ai_with_timeout(prompt, max_tokens=MAX_TOKENS)
    return summary or "Multiple accounts exposed. Reset passwords immediately."

def ask_ai(prompt: str, context: str = "", use_context: bool = False) -> str:
    clean = prompt.strip().lower().rstrip('?!.')
    for trigger, response in HARD_RESPONSES.items():
        if clean == trigger or clean.startswith(trigger):
            return response

    full_context = ""
    if use_context and context:
        full_context = f"Context from previous leak search:\nDomain: {LAST_LEAK['domain']}\nSample records: {context}\n\n"
    sys = "You are an AI assistant by cmdnepal for OSINT and cyber work. Answer professionally and concisely."
    full_prompt = f"{sys}\n\n{full_context}User: {prompt}\nAssistant:"
    answer = call_ai_with_timeout(full_prompt, max_tokens=MAX_TOKENS)
    if answer:
        return answer
    if use_context:
        return "Credentials were likely stolen via phishing or reused passwords. Reset all affected passwords and enable 2FA."
    return "I'm unable to answer that right now. Please try rephrasing."

@app.post("/api/instant")
async def instant_search(request: Request):
    data = await request.json()
    q = data.get("q", "").strip()
    if not q:
        return {"error": "Empty query"}
    clean = q.strip().lower().rstrip('?!.')
    for trigger, response in HARD_RESPONSES.items():
        if clean == trigger or clean.startswith(trigger):
            return {"response": response, "mode": "hardcoded"}
    if not looks_like_domain(q) and not looks_like_phone(q) and not looks_like_username(q):
        if LAST_LEAK["records"]:
            context = "\n".join(str(r) for r in LAST_LEAK["records"][:2])
            return {"response": ask_ai(q, context, use_context=True), "mode": "expert_followup"}
    results = search_tables(q)
    summary = ""
    if "leaks" in results and results["leaks"]:
        summary = fast_ai_summary(q, results["leaks"])
    return {"results": results, "summary": summary}

@app.post("/api/expert")
async def expert_chat(request: Request):
    data = await request.json()
    q = data.get("q", "").strip()
    if not q:
        return {"error": "Empty query"}
    clean = q.strip().lower().rstrip('?!.')
    for trigger, response in HARD_RESPONSES.items():
        if clean == trigger or clean.startswith(trigger):
            return {"response": response, "mode": "hardcoded"}
    context = ""
    use_ctx = False
    if LAST_LEAK["records"] and any(w in q.lower() for w in ["how","why","explain","cause","happen","leak"]):
        sample = LAST_LEAK["records"][:2]
        context = "\n".join(str(r) for r in sample)
        use_ctx = True
    return {"response": ask_ai(q, context, use_context=use_ctx)}

HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Intelligence Agent – Nepal Police</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        * { margin:0; padding:0; box-sizing:border-box; }
        body { font-family:'Inter',sans-serif; background:#0b1120; color:#e2e8f0; display:flex; height:100vh; }
        .container { width:100%; max-width:900px; margin:auto; display:flex; flex-direction:column; height:100%; }
        .header { padding:20px; border-bottom:1px solid rgba(59,130,246,0.2); text-align:center; display:flex; align-items:center; justify-content:center; gap:12px; }
        .header img { width:40px; height:40px; border-radius:50%; object-fit:cover; }
        .header h1 { font-size:1.4rem; background:linear-gradient(135deg,#60a5fa,#a855f7); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
        .toggle { display:flex; justify-content:center; margin:12px 0; }
        .toggle-group { display:flex; background:#1e293b; border-radius:120px; overflow:hidden; }
        .toggle-option { padding:10px 24px; cursor:pointer; font-weight:600; font-size:0.9rem; display:flex; align-items:center; gap:8px; transition:0.2s; color:#94a3b8; border:none; background:transparent; }
        .toggle-option.active { background:#3b82f6; color:white; }
        .toggle-option svg { width:16px; height:16px; flex-shrink:0; }
        .messages { flex:1; overflow-y:auto; padding:20px; display:flex; flex-direction:column; gap:15px; }
        .message { display:flex; gap:10px; }
        .message.user { justify-content:flex-end; }
        .message.agent { justify-content:flex-start; }
        .message.agent img { width:32px; height:32px; border-radius:50%; object-fit:cover; align-self:flex-start; margin-top:4px; }
        .bubble { max-width:80%; padding:12px 18px; border-radius:18px; font-size:0.95rem; line-height:1.4; }
        .user .bubble { background:#1e293b; }
        .agent .bubble { background:#0f172a; border:1px solid #334155; }
        .input-area { display:flex; gap:10px; padding:20px; border-top:1px solid rgba(59,130,246,0.2); }
        input[type="text"] { flex:1; padding:14px 18px; background:#0f172a; border:1px solid #334155; border-radius:24px; color:white; font-size:1rem; outline:none; }
        input:focus { border-color:#3b82f6; }
        button { background:linear-gradient(135deg,#3b82f6,#a855f7); border:none; padding:14px 24px; border-radius:24px; color:white; font-weight:600; cursor:pointer; }
        table { width:100%; border-collapse:collapse; margin-top:8px; }
        th, td { text-align:left; padding:6px 8px; border-bottom:1px solid #334155; font-size:0.85rem; }
        th { color:#94a3b8; }
        .summary { background:#1e293b; border-left:3px solid #a855f7; margin-top:8px; padding:8px 12px; border-radius:0 12px 12px 0; font-size:0.9rem; }
        .typing { color:#94a3b8; font-style:italic; margin-left:10px; }
    </style>
</head>
<body>
<div class="container">
    <div class="header">
        <img src="/static/chatbot.jpeg" alt="Agent Avatar">
        <h1>🕵️ Intelligence Agent</h1>
    </div>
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
    <div class="messages" id="messages"></div>
    <div class="input-area">
        <input type="text" id="queryInput" placeholder="Ask about a domain, phone, or anything..." autofocus>
        <button onclick="sendQuery()">Send</button>
    </div>
</div>
<script>
    let currentMode = 'instant';
    let chatHistory = [];
    const agentAvatar = '<img src="/static/chatbot.jpeg">';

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
            div.className = `message ${msg.role}`;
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

        if (currentMode === 'instant') {
            const res = await fetch('/api/instant', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({q}) });
            const data = await res.json();
            if (data.response) {
                addMessage('agent', `<div class="bubble">${escapeHtml(data.response)}</div>`);
                return;
            }
            if (data && data.results && Object.keys(data.results).length > 0) {
                let html = '';
                for (const [source, records] of Object.entries(data.results)) {
                    html += `<div class="bubble"><strong>${source}</strong>`;
                    html += formatRecords(records);
                    html += '</div>';
                    if (data.summary && source === 'leaks') {
                        html += `<div class="summary">${escapeHtml(data.summary)}</div>`;
                    }
                }
                addMessage('agent', html);
            } else {
                addMessage('agent', '<div class="bubble">No matching records.</div>');
            }
        } else {
            addMessage('agent', '<div class="bubble"><span class="typing">Thinking…</span></div>');
            const res = await fetch('/api/expert', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({q}) });
            const data = await res.json();
            chatHistory.pop();
            addMessage('agent', `<div class="bubble">${escapeHtml(data.response || 'No response.')}</div>`);
        }
    }

    function escapeHtml(s) { return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

    function formatRecords(records) {
        if (!records || records.length === 0) return 'No matching records.';
        let html = '<table><tr>';
        Object.keys(records[0]).forEach(k => html += `<th>${k}</th>`);
        html += '</tr>';
        records.forEach(r => {
            html += '<tr>';
            Object.values(r).forEach(v => html += `<td>${v}</td>`);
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

@app.get("/", response_class=HTMLResponse)
def index():
    return HTML

if __name__ == "__main__":
    print(f"⚡ Ultra‑Fast Agent running on http://localhost:{PORT}")
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="warning")
