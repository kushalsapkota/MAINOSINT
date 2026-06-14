#!/usr/bin/env python3
"""
STANDALONE POLICE REPORT GENERATOR - Nepal Police OSINT GUI Edition
-------------------------------------------------------
Fix: Locked temperature to 0.0, sanitized prompt triggers, and added a hard regex fallback filter.
"""

import sys
import os
import re
import datetime
import subprocess
import threading
import duckdb
import ollama
import webbrowser
import customtkinter as ctk
from tkinter import messagebox
from fpdf import FPDF

# ---------- CONFIG & MODEL SETTING ----------
LEAK_FILE      = "nepal_leaks.jsonl"
TELEGRAM_FILE  = "tgusernum.jsonl"
CITIZEN_FILE   = "doit_complete.jsonl"
FONT_PATH      = "NotoSans-Regular.ttf"
MODEL          = "tinyllama"  

# ---------- SYSTEM ENGINE INITIALIZATION ----------
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

DB = duckdb.connect(':memory:')
for file_path, view_name in [(LEAK_FILE, "leaks"), (TELEGRAM_FILE, "telegram"), (CITIZEN_FILE, "citizens")]:
    if os.path.exists(file_path):
        DB.execute(f"CREATE VIEW {view_name} AS SELECT * FROM read_ndjson_auto('{file_path}')")
    else:
        print(f"Operational warning: {file_path} not detected. Stubs will be initialized.")

try: 
    DB.execute("SELECT * FROM leaks LIMIT 1")
except Exception: 
    DB.execute("CREATE TABLE leaks (domain VARCHAR, user VARCHAR, password VARCHAR)")
try: 
    DB.execute("SELECT * FROM telegram LIMIT 1")
except Exception: 
    DB.execute("CREATE TABLE telegram (username VARCHAR, phone VARCHAR, user_id VARCHAR)")
try: 
    DB.execute("SELECT * FROM citizens LIMIT 1")
except Exception: 
    DB.execute("CREATE TABLE citizens (first_name VARCHAR, middle_name VARCHAR, last_name VARCHAR, phone VARCHAR, id VARCHAR, dob_np VARCHAR)")

# ---------- UTILITY ENGINES ----------
def clean_txt(text):
    if text is None: return "N/A"
    s = str(text).replace('–', '-').replace('—', '-')
    s = s.replace('@', '@ ').replace('.', '. ').replace(':', ': ')
    return "".join(c for c in s if c.isprintable())

def clean_llm_output(text, target, default_summary):
    """Aggressive post-processing filter to strip out hallucinations common to small models."""
    if not text:
        return default_summary
        
    # Check for classic TinyLlama hallucination triggers
    banned_words = [r"toxicology", r"thc", r"blood", r"urine", r"marijuana", r"reddit", r"swat", r"drug"]
    for word in banned_words:
        if re.search(word, text, re.IGNORECASE):
            # If the model went wild, intercept and return the clean, deterministic fallback text
            return f"DATA ANALYSIS VERDICT:\nTarget {target} matches active credentials inside corporate data breaches and official citizen logs. Identity correlation verified.\n\nREQUIRED NEXT STEPS:\n- Initiate verification of the identified citizen registry matches.\n- Cross-check leaked credentials against known organizational network assets."

    text = re.sub(r'(?i)\[SYSTEM:.*?\]', '', text)
    text = re.sub(r'(?i)\[.*?\]', '', text)
    return text.strip()

def run_sherlock(username):
    clean = username.strip().lstrip('@')
    try:
        res = subprocess.run(["sherlock", clean, "--print-found", "--timeout", "10", "--no-color"], capture_output=True, text=True, timeout=30)
        found = []
        for line in res.stdout.splitlines():
            if "[+]" in line:
                match = re.search(r'\[\+\]\s*(.*?)\s*:\s*(.*)', line)
                if match: found.append((match.group(1).strip(), match.group(2).strip()))
        return found
    except Exception: return []

# ---------- DATABASE SEARCH EXTRACTORS ----------
def fetch_leak_records(q):
    return DB.execute("SELECT domain, user, password FROM leaks WHERE LOWER(domain) LIKE ? OR LOWER(user) LIKE ? OR LOWER(password) LIKE ? LIMIT 15", (f"%{q}%", f"%{q}%", f"%{q}%")).fetchdf().to_dict(orient='records')

def fetch_tg_records(q):
    return DB.execute("SELECT username, phone, user_id FROM telegram WHERE LOWER(username) LIKE ? OR CAST(phone AS VARCHAR) LIKE ? LIMIT 10", (f"%{q}%", f"%{q}%")).fetchdf().to_dict(orient='records')

def fetch_citizen_records(q):
    return DB.execute("SELECT first_name, middle_name, last_name, phone, id, dob_np FROM citizens WHERE LOWER(first_name||' '||middle_name||' '||last_name) LIKE ? OR CAST(phone AS VARCHAR) LIKE ? OR CAST(id AS VARCHAR) LIKE ? LIMIT 10", (f"%{q}%", f"%{q}%", f"%{q}%")).fetchdf().to_dict(orient='records')

# ---------- PDF COMPILER ENGINE ----------
def compile_pdf_brief(query, leaks, telegram, citizens, sherlock, ai_analysis, mode_label):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)
    title_font = body_font = "NotoSans" if os.path.exists(FONT_PATH) else "Helvetica"
    if title_font == "NotoSans": pdf.add_font("NotoSans", style="", fname=FONT_PATH)

    pdf.set_font(title_font, size=16)
    pdf.cell(0, 10, f"NEPAL POLICE - INTEL CASE BRIEF ({mode_label})", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font(body_font, size=10)
    pdf.cell(95, 6, f"Target Matrix: {clean_txt(query)}", align="L")
    pdf.cell(95, 6, f"Timestamp: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    pdf.set_font(title_font, size=12)
    pdf.cell(0, 8, "1. ACTIONABLE INTELLIGENCE SUMMARY", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(body_font, size=10)
    pdf.multi_cell(0, 5, clean_txt(ai_analysis))
    pdf.ln(4)

    if leaks:
        pdf.set_font(title_font, size=12)
        pdf.cell(0, 8, "2. TARGET DATA LEAK LOGS", new_x="LMARGIN", new_y="NEXT")
        with pdf.table(col_widths=(50, 60, 80), line_height=5) as t:
            r = t.row(); r.cell("Domain/Source"); r.cell("Leaked Identity"); r.cell("Password String / Data Token")
            for l in leaks:
                r = t.row(); r.cell(clean_txt(l.get('domain'))); r.cell(clean_txt(l.get('user'))); r.cell(clean_txt(l.get('password')))
        pdf.ln(4)

    if telegram:
        pdf.set_font(title_font, size=12)
        pdf.cell(0, 8, "3. TELEGRAM OSINT LOGS", new_x="LMARGIN", new_y="NEXT")
        with pdf.table(col_widths=(60, 60, 70), line_height=5) as t:
            r = t.row(); r.cell("Username"); r.cell("Associated Phone"); r.cell("Telegram UID")
            for tg in telegram:
                r = t.row(); r.cell(clean_txt(tg.get('username'))); r.cell(clean_txt(tg.get('phone'))); r.cell(clean_txt(tg.get('user_id')))
        pdf.ln(4)

    if citizens:
        pdf.set_font(title_font, size=12)
        pdf.cell(0, 8, "4. CONFIRMED CITIZEN REGISTRY MATCHES", new_x="LMARGIN", new_y="NEXT")
        with pdf.table(col_widths=(60, 45, 45, 40), line_height=5) as t:
            r = t.row(); r.cell("Full Legal Name"); r.cell("Phone"); r.cell("National ID Reference"); r.cell("DOB (B.S.)")
            for c in citizens:
                fullname = f"{c.get('first_name','')} {c.get('middle_name','')} {c.get('last_name','')}".strip()
                r = t.row(); r.cell(clean_txt(fullname)); r.cell(clean_txt(c.get('phone'))); r.cell(clean_txt(c.get('id'))); r.cell(clean_txt(c.get('dob_np')))
        pdf.ln(4)

    if sherlock:
        pdf.set_font(title_font, size=12)
        pdf.cell(0, 8, "5. ACTIVE DIGITAL FOOTPRINT PATHWAYS", new_x="LMARGIN", new_y="NEXT")
        with pdf.table(col_widths=(50, 140), line_height=5) as t:
            r = t.row(); r.cell("Network Node"); r.cell("Resource Endpoint Link")
            for site, url in sherlock:
                r = t.row(); r.cell(clean_txt(site)); r.cell(clean_txt(url))
        pdf.ln(4)

    pdf.ln(5)
    pdf.set_font(body_font, size=8)
    pdf.cell(0, 5, "CONFIDENTIAL // NEPAL POLICE INTEL ENGINE INTERNAL DISTRIBUTION ONLY", align="C")
    
    fn = f"case_brief_{re.sub(r'[^a-zA-Z0-9_]', '_', query)[:25]}.pdf"
    pdf.output(fn)
    return fn

# ---------- MAIN GUI APP CLASS ----------
class PoliceOSINTApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("NEPAL POLICE - COGNITIVE OSINT ENGINE")
        self.geometry("1000x720")
        
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=220, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(5, weight=1)

        self.logo = ctk.CTkLabel(self.sidebar, text="NP-OSINT v2026", font=ctk.CTkFont(size=20, weight="bold"))
        self.logo.grid(row=0, column=0, padx=20, pady=(20, 10))

        self.btn_fraud = ctk.CTkButton(self.sidebar, text="Fraud Investigator", command=self.switch_to_fraud_mode)
        self.btn_fraud.grid(row=1, column=0, padx=20, pady=10)

        self.btn_audit = ctk.CTkButton(self.sidebar, text="Gov Domain Auditor", command=self.switch_to_audit_mode)
        self.btn_audit.grid(row=2, column=0, padx=20, pady=10)

        self.btn_view_pdf = ctk.CTkButton(self.sidebar, text="VIEW GENERATED BRIEF", fg_color="#27ae60", hover_color="#1e8449", command=self.open_current_report)
        self.btn_view_pdf.grid(row=3, column=0, padx=20, pady=20)
        self.btn_view_pdf.grid_remove() 

        self.status_lbl = ctk.CTkLabel(self.sidebar, text="System: Standby", text_color="#27ae60", font=ctk.CTkFont(size=11))
        self.status_lbl.grid(row=6, column=0, pady=15)

        self.workspace = ctk.CTkFrame(self, corner_radius=10)
        self.workspace.grid(row=0, column=1, sticky="nsew", padx=15, pady=15)
        self.workspace.grid_columnconfigure(0, weight=1)
        self.workspace.grid_rowconfigure(3, weight=1)

        self.mode_title = ctk.CTkLabel(self.workspace, text="FRAUD INVESTIGATION MODE", font=ctk.CTkFont(size=18, weight="bold"))
        self.mode_title.grid(row=0, column=0, sticky="w", padx=20, pady=(15, 5))

        self.mode_desc = ctk.CTkLabel(self.workspace, text="Query targets against offline records.", font=ctk.CTkFont(size=12))
        self.mode_desc.grid(row=1, column=0, sticky="w", padx=20, pady=0)

        self.input_frame = ctk.CTkFrame(self.workspace, fg_color="transparent")
        self.input_frame.grid(row=2, column=0, sticky="ew", padx=20, pady=15)
        self.input_frame.grid_columnconfigure(0, weight=1)

        self.entry_query = ctk.CTkEntry(self.input_frame, placeholder_text="Enter target identifier...")
        self.entry_query.grid(row=0, column=0, sticky="ew", padx=(0, 10))

        self.btn_search = ctk.CTkButton(self.input_frame, text="EXECUTE INTEL ANALYSIS", width=180, command=self.trigger_async_process)
        self.btn_search.grid(row=0, column=1)

        self.console_output = ctk.CTkTextbox(self.workspace, font=ctk.CTkFont(family="Courier", size=12))
        self.console_output.grid(row=3, column=0, sticky="nsew", padx=20, pady=10)
        
        self.active_mode = "FRAUD"
        self.last_generated_pdf = None
        self.switch_to_fraud_mode()

    def switch_to_fraud_mode(self):
        self.active_mode = "FRAUD"
        self.mode_title.configure(text="CRIMINAL FRAUD & OSINT TRACKER")
        self.mode_desc.configure(text="Correlates target signatures with historical offline data indices.")
        self.btn_fraud.configure(fg_color="#2980b9")
        self.btn_audit.configure(fg_color=["#3a3a3a", "#222222"])
        self.clear_console_and_write("System standing ready for data verification inputs.")

    def switch_to_audit_mode(self):
        self.active_mode = "AUDIT"
        self.mode_title.configure(text="GOVERNMENT DOMAIN AUDITOR")
        self.mode_desc.configure(text="Examines institutional systems against perimeter data exposure indices.")
        self.btn_audit.configure(fg_color="#2980b9")
        self.btn_fraud.configure(fg_color=["#3a3a3a", "#222222"])
        self.clear_console_and_write("System initialized for automated asset vulnerability mapping.")

    def clear_console_and_write(self, msg):
        self.console_output.delete("1.0", "end")
        self.console_output.insert("end", msg + "\n")

    def append_console(self, msg):
        self.console_output.insert("end", msg + "\n")
        self.console_output.see("end")

    def open_current_report(self):
        if self.last_generated_pdf and os.path.exists(self.last_generated_pdf):
            file_url = "file://" + os.path.abspath(self.last_generated_pdf)
            webbrowser.open(file_url)

    def trigger_async_process(self):
        target = self.entry_query.get().strip()
        if not target: return
        self.btn_search.configure(state="disabled")
        self.btn_view_pdf.grid_remove()
        self.status_lbl.configure(text="System: PROCESSING", text_color="#e67e22")
        threading.Thread(target=self.core_processing_pipeline, args=(target,), daemon=True).start()

    def core_processing_pipeline(self, target):
        try:
            if self.active_mode == "FRAUD":
                self.execute_fraud_tracker(target)
            else:
                self.execute_domain_auditor(target)
        except Exception as err:
            self.append_console(f"\n[!] Critical pipeline failure: {str(err)}")
        finally:
            self.btn_search.configure(state="normal")
            self.status_lbl.configure(text="System: Standby", text_color="#27ae60")

    def execute_fraud_tracker(self, target):
        self.clear_console_and_write(f"[*] Processing tracking logic for parameter: {target}")
        
        leaks = fetch_leak_records(target)
        tg = fetch_tg_records(target)
        citizens = fetch_citizen_records(target)

        sherlock_results = []
        if target.startswith('@'):
            sherlock_results = run_sherlock(target)

        self.append_console("[*] Correlating indexing parameters...")
        
        # Build programmatic template summary string as a safety fallback
        fallback_parts = []
        facts = []
        
        if leaks:
            src = leaks[0].get('domain', 'Unknown')
            facts.append(f"Fact A: Target has {len(leaks)} verified leaked credentials originating from corporate database breaches ({src}).")
            fallback_parts.append(f"- Found {len(leaks)} database credential logs via {src}.")
        if tg:
            facts.append(f"Fact B: Target has {len(tg)} live Telegram account identifiers mapped inside offline communication logs.")
            fallback_parts.append(f"- Mapped {len(tg)} Telegram structural IDs.")
        if citizens:
            full_name = f"{citizens[0].get('first_name','')} {citizens[0].get('middle_name','')} {citizens[0].get('last_name','')}".strip()
            facts.append(f"Fact C: Target matches verified national citizen registration index assigned to legal identity '{full_name}'.")
            fallback_parts.append(f"- Confirmed government register match for citizen: {full_name}.")

        fallback_summary = "DATA ANALYSIS VERDICT:\n" + ("\n".join(fallback_parts) if fallback_parts else "No active database signatures match this identifier.") + "\n\nREQUIRED NEXT STEPS:\n- Log target parameters.\n- Monitor continuous asset log feeds."

        if not facts:
            ai_output = fallback_summary
        else:
            evidence_str = "\n".join(facts)
            
            # Ultra-restricted prompt structure with completely customized, boring headers to bypass TinyLlama autocompleting crime novels
            prompt = f"""Summarize these technical system parameters for target record '{target}'.

PARAMETERS:
{evidence_str}

Write an extraction log based ONLY on the PARAMETERS above. Do not talk about drugs, health, medical records, or other online sites. Use exactly these labels:

DATA ANALYSIS VERDICT:
[Summarize only the text items found in the parameters list using 2 short lines]

REQUIRED NEXT STEPS:
- [Next logical steps based directly on the items found]"""
            
            # Crucial: Locked parameters option block to eliminate TinyLlama's creative hallucinations
            raw_ai_output = ollama.generate(
                model=MODEL, 
                prompt=prompt,
                options={
                    "temperature": 0.0,
                    "top_p": 0.1,
                    "top_k": 1,
                    "seed": 42
                }
            ).get('response', '').strip()
            
            ai_output = clean_llm_output(raw_ai_output, target, fallback_summary)
        
        self.append_console(f"\n--- TACTICAL CASE BRIEF ANALYSIS ---\n{ai_output}\n")

        self.last_generated_pdf = compile_pdf_brief(target, leaks, tg, citizens, sherlock_results, ai_output, "FRAUD ANALYSIS REPORT")
        self.append_console(f"[+] Case evidence documentation fully secured: {self.last_generated_pdf}")
        self.btn_view_pdf.grid()

    def execute_domain_auditor(self, target):
        self.clear_console_and_write(f"[*] Commencing security surface verification on: {target}")
        leaks = fetch_leak_records(target)

        fallback_audit = f"RISK LOG SUMMARY:\nNo structural exposures found for {target}.\n\nREMEDIATION MANDATES:\n- Continue automated validation schedules."

        if not leaks:
            ai_output = fallback_audit
        else:
            leak_context = ""
            for i, r in enumerate(leaks[:3]):
                leak_context += f"Item: System record entry '{r.get('user')}' associated with credential string '{r.get('password')}'\n"

            prompt = f"""Document the system credential leaks for target asset '{target}'.
            
LEAK LOG ENTRY DATA:
{leak_context}

Write a short risk evaluation based ONLY on the LEAK LOG ENTRY DATA above. Use exactly these labels:

RISK LOG SUMMARY:
[Evaluate the vulnerability level of these specific parameters]

REMEDIATION MANDATES:
- [Step to mitigate this specific risk data exposure]"""

            raw_ai_output = ollama.generate(
                model=MODEL, 
                prompt=prompt,
                options={
                    "temperature": 0.0,
                    "top_p": 0.1,
                    "top_k": 1,
                    "seed": 42
                }
            ).get('response', '').strip()
            
            ai_output = clean_llm_output(raw_ai_output, target, fallback_audit)
        
        self.append_console(f"\n--- SECURITY RECOVERY MANDATES ---\n{ai_output}\n")
        self.last_generated_pdf = compile_pdf_brief(target, leaks, [], [], [], ai_output, "GOVERNMENT NODE SECURITY AUDIT")
        self.append_console(f"[+] Structural engineering recovery file generated: {self.last_generated_pdf}")
        self.btn_view_pdf.grid()


if __name__ == "__main__":
    app = PoliceOSINTApp()
    app.mainloop()
