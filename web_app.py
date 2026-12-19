#!/usr/bin/env python3
"""Small local web interface for the crash report categoriser."""
from __future__ import annotations

import html
import tempfile
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from crash_categoriser import Categoriser, EXCEPTION, FRAME


ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".crash-categoriser-state.json"
app = Categoriser(STATE)


def esc(value):
    return html.escape(str(value), quote=True)


def layout(content, active="issues"):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Crash Report Categoriser</title>
<style>
:root{{--ink:#17231f;--muted:#65736d;--line:#e2e9e5;--paper:#fff;--bg:#f5f8f6;--green:#176b53;--pale:#e9f4ef;--orange:#a65c12;--red:#a43d3d}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}}
header{{background:#132b24;color:white;padding:18px max(22px,calc((100vw - 1120px)/2));display:flex;align-items:center;justify-content:space-between;gap:20px}}
.brand{{font-weight:750;letter-spacing:-.02em;font-size:18px}}.brand small{{display:block;color:#b2c9bf;font-size:12px;font-weight:450;letter-spacing:0}}
main{{max-width:1120px;margin:34px auto;padding:0 22px 56px}}h1{{font-size:30px;letter-spacing:-.04em;margin:0 0 4px}}.sub{{color:var(--muted);margin:0 0 24px}}
.toolbar,.card,.detail,.upload{{background:var(--paper);border:1px solid var(--line);border-radius:14px;box-shadow:0 3px 12px #193d2a08}}
.toolbar{{padding:16px;display:flex;align-items:center;justify-content:space-between;gap:14px;margin-bottom:18px;flex-wrap:wrap}}
.upload{{display:flex;align-items:center;gap:10px;padding:9px 10px;box-shadow:none}}input[type=file]{{max-width:260px;color:var(--muted)}}button,.button{{font:inherit;font-weight:650;border:0;border-radius:9px;padding:10px 14px;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;justify-content:center}}
.primary{{background:var(--green);color:white}}.secondary{{background:var(--pale);color:var(--green)}}.danger{{background:#fff1ef;color:var(--red)}}
.summary{{padding:13px 16px;border-radius:10px;background:#eaf5ef;color:#205541;margin:0 0 18px}}.summary strong{{margin-right:18px}}
.list{{display:grid;gap:12px}}.card{{padding:17px 19px}}.row{{display:flex;justify-content:space-between;gap:18px;align-items:flex-start}}.titleline{{display:flex;gap:10px;align-items:center;flex-wrap:wrap}}h2{{font-size:17px;margin:0;letter-spacing:-.02em}}.id{{font:12px ui-monospace,monospace;color:var(--muted)}}
.status{{font-size:11px;text-transform:uppercase;letter-spacing:.06em;border-radius:30px;padding:4px 9px;font-weight:750}}.new{{background:#e8f1ff;color:#365b9c}}.ongoing{{background:#e6f5ec;color:#24734d}}.back{{background:#fff1df;color:var(--orange)}}.quiet{{background:#edf0ee;color:#68746e}}
.stats{{color:var(--muted);font-size:13px;margin:7px 0 9px}}.example{{font:12px/1.5 ui-monospace,SFMono-Regular,Consolas,monospace;background:#f5f8f6;color:#42534b;padding:9px 11px;border-radius:8px;overflow-wrap:anywhere}}
.meta{{display:flex;gap:18px;flex-wrap:wrap;color:var(--muted);font-size:12px;margin-top:10px}}.meta b{{color:#35443d;font-weight:650}}.details-link{{color:var(--green);font-weight:700;text-decoration:none;white-space:nowrap}}.details-link:hover{{text-decoration:underline}}
.empty{{padding:52px 18px;text-align:center;color:var(--muted)}}.detail{{padding:22px}}.detail-head{{margin-bottom:18px}}.trace{{white-space:pre-wrap;overflow-wrap:anywhere;background:#13231d;color:#d9e8e0;border-radius:10px;padding:16px;font:12px/1.55 ui-monospace,Consolas,monospace;overflow:auto}}
.progress{{display:none;position:fixed;inset:0;background:#10231fe8;z-index:5;align-items:center;justify-content:center;padding:20px}}.progress.show{{display:flex}}.progress-box{{background:#fff;border-radius:16px;padding:26px;width:min(420px,100%);text-align:center;box-shadow:0 22px 80px #0005}}.spinner{{width:34px;height:34px;border:3px solid #dceae3;border-top-color:var(--green);border-radius:50%;animation:spin .8s linear infinite;margin:0 auto 14px}}@keyframes spin{{to{{transform:rotate(360deg)}}}}.bar{{height:8px;background:#e9f0ec;border-radius:20px;overflow:hidden;margin-top:16px}}.bar span{{display:block;width:0;height:100%;background:var(--green);transition:width .15s}}.progress-note{{font-size:13px;color:var(--muted);margin:6px 0 0}}
.report{{border-top:1px solid var(--line);padding:16px 0}}.report:first-of-type{{border-top:0}}.report-meta{{color:var(--muted);font-size:13px;margin:7px 0 10px}}footer{{color:#8a9991;text-align:center;font-size:12px;margin-top:28px}}
@media(max-width:640px){{header{{padding:15px 18px}}main{{margin:24px auto;padding:0 14px 40px}}h1{{font-size:26px}}.row{{display:block}}.details-link{{display:inline-block;margin-top:12px}}.upload{{width:100%;flex-wrap:wrap}}input[type=file]{{max-width:100%;width:100%}}.toolbar{{align-items:stretch}}}}
</style></head><body><header><div class="brand">Crash Report Categoriser<small>Group incidents. Find what needs attention.</small></div><a class="button secondary" href="/">Issue list</a></header><main>{content}<footer>Local workspace · State is saved on this computer</footer></main><div class="progress" id="progress" role="status" aria-live="polite"><div class="progress-box"><div class="spinner"></div><strong id="progress-title">Uploading report file…</strong><div class="bar"><span id="progress-bar"></span></div><p class="progress-note" id="progress-note">Keep this tab open. Categorising a large weekly file may take a little while.</p></div></div>
<script>
const uploadForm=document.querySelector('.upload');
if(uploadForm) uploadForm.addEventListener('submit',function(event){{
 event.preventDefault(); const overlay=document.getElementById('progress'); overlay.classList.add('show');
 const button=uploadForm.querySelector('button'); button.disabled=true; button.textContent='Uploading…';
 const xhr=new XMLHttpRequest(); xhr.open('POST',uploadForm.action); xhr.timeout=600000;
 xhr.upload.onprogress=function(e){{if(e.lengthComputable){{const pct=Math.round(e.loaded/e.total*100);document.getElementById('progress-bar').style.width=pct+'%';document.getElementById('progress-title').textContent=pct<100?'Uploading report file…':'Categorising reports…';}}}};
 xhr.onload=function(){{if(xhr.status>=200&&xhr.status<400){{document.open();document.write(xhr.responseText);document.close();}}else{{document.getElementById('progress-title').textContent='Import failed';document.getElementById('progress-note').textContent='The server returned an error. Refresh the page and try again.';button.disabled=false;}}}};
 xhr.onerror=xhr.ontimeout=function(){{document.getElementById('progress-title').textContent='Import did not finish';document.getElementById('progress-note').textContent='Check that the local server is still running, then refresh and retry.';button.disabled=false;}};
 xhr.send(new FormData(uploadForm));
}});
</script></body></html>"""


def render_issue_card(issue):
    frames = [line.strip() for line in issue["example_trace"].splitlines() if FRAME.match(line) and not FRAME.match(line).group(1).startswith(("android.", "java.", "javax.", "kotlin.", "dalvik.", "libcore.", "jdk.", "kotlinx."))]
    exception = next((line.strip() for line in issue["example_trace"].splitlines() if EXCEPTION.match(line)), "Stack trace")
    snippet = "\n".join([exception, *frames[:2]])
    iid = esc(issue["id"])
    status = issue.get("status", "quiet")
    users = len(issue["users"])
    week_users = len(issue.get("current_users", []))
    release_text = ", ".join(issue["releases"])
    return f"""<article class="card"><div class="row"><div><div class="titleline"><span class="id">{iid}</span><span class="status {esc(status)}">{esc(status)}</span><h2>{esc(issue['title'])}</h2></div>
<p class="stats">{len(issue['reports']):,} reports · {users:,} users total <span aria-hidden="true">|</span> {issue.get('current_reports', 0):,} reports · {week_users:,} users this file</p>
<div class="example">{esc(snippet)}</div><div class="meta"><span><b>First</b> {esc(issue['first'])}</span><span><b>Last</b> {esc(issue['last'])}</span><span><b>Releases</b> {esc(release_text)}</span></div></div>
<a class="details-link" href="/?issue={iid}">View reports →</a></div></article>"""


def render_list(summary=None):
    issues = app.rows()
    content = '<h1>Issues</h1><p class="sub">Prioritized by affected users in the latest imported file.</p>'
    content += '<section class="toolbar"><form class="upload" action="/import" method="post" enctype="multipart/form-data"><input type="file" name="report_file" accept=".txt,text/plain" required><button class="primary" type="submit">Import weekly file</button></form><form action="/reset" method="post"><button class="danger" type="submit">Reset state</button></form></section>'
    if summary:
        content += f'<div class="summary"><strong>Import complete</strong>{summary["added"]:,} added · {summary["duplicates"]:,} duplicates · {summary["invalid"]:,} invalid</div>'
    content += '<section class="list">' + ("".join(render_issue_card(i) for i in issues) if issues else '<div class="card empty"><strong>No issues yet</strong><br>Import a weekly report file to get started.</div>') + '</section>'
    return layout(content)


def render_detail(iid):
    issue = app.state["issues"].get(iid)
    if not issue:
        return layout(f'<a class="details-link" href="/">← Back to issues</a><div class="card empty"><strong>Issue not found</strong><br>Check the issue ID and try again.</div>')
    content = f'<p><a class="details-link" href="/">← All issues</a></p><h1>{esc(issue["title"])}</h1><p class="sub"><span class="id">{esc(iid)}</span> · <span class="status {esc(issue.get("status", "quiet"))}">{esc(issue.get("status", "quiet"))}</span></p>'
    content += f'<section class="detail"><div class="meta"><span><b>Reports</b> {len(issue["reports"]):,}</span><span><b>Users</b> {len(issue["users"]):,}</span><span><b>First</b> {esc(issue["first"])}</span><span><b>Last</b> {esc(issue["last"])}</span><span><b>Releases</b> {esc(", ".join(issue["releases"]))}</span></div>'
    for report in reversed(issue["reports"]):
        user = report.get("user") or "unknown"
        content += f'<article class="report"><strong>{esc(report["id"])}</strong><div class="report-meta">{esc(report["time"])} · release {esc(report["release"])} · user {esc(user)} · {esc(report["device"])} · crashed {esc(report["crashed"])}</div><pre class="trace">{esc(report["trace"])}</pre></article>'
    content += '</section>'
    return layout(content)


class Handler(BaseHTTPRequestHandler):
    server_version = "CrashCategoriser/1.0"

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def respond(self, body, status=200):
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        parsed = urlparse(self.path)
        iid = parse_qs(parsed.query).get("issue", [""])[0]
        self.respond(render_detail(iid) if iid else render_list())

    def do_POST(self):
        global app
        parsed = urlparse(self.path)
        if parsed.path == "/reset":
            app.reset()
            self.respond(render_list())
            return
        if parsed.path != "/import":
            self.respond(layout('<div class="card empty">Page not found.</div>'), 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 100 * 1024 * 1024:
                raise ValueError("Choose a report file smaller than 100 MB.")
            body = self.rfile.read(length)
            content_type = self.headers.get("Content-Type", "")
            message = BytesParser(policy=policy.default).parsebytes(
                f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode() + body
            )
            uploaded = next((part for part in message.iter_parts() if part.get_param("name", header="content-disposition") == "report_file"), None)
            if uploaded is None or uploaded.get_filename() is None:
                raise ValueError("Choose a report file to import.")
            raw = uploaded.get_payload(decode=True) or b""
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "weekly-reports.txt"
                path.write_bytes(raw)
                summary = app.process(path)
            self.respond(render_list(summary))
        except (ValueError, OSError) as error:
            content = f'<h1>Could not import file</h1><p class="sub">{esc(error)}</p><a class="details-link" href="/">← Back to issues</a>'
            self.respond(layout(content), 400)


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="local interface to bind (default: 127.0.0.1)")
    parser.add_argument("--port", default=8000, type=int)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Crash Report Categoriser is running at http://{args.host}:{args.port}")
    print("Press Ctrl+C to stop the server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
