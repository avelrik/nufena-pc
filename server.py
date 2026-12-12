"""Nufena PC relay: serves the live desktop, mouse/keyboard input and a shell,
all behind one access code. Runs on the Windows machine; cloudflared exposes it.
"""
import os
import sys
import time
import hashlib
import threading
import subprocess
import socketserver
import urllib.parse
from http.server import BaseHTTPRequestHandler

SRV = r'C:\srv'
WORK = r'C:\work'
SHOT = os.path.join(SRV, 'shot.jpg')
PAY = os.path.join(SRV, 'payload.txt')
INP = os.path.join(SRV, 'input.ps1')
LOGF = os.path.join(SRV, 'inp.log')
CODE_SHA = (os.environ.get('CODE_SHA256') or '').strip().lower()
BAD = {'n': 0}
STARTED = time.strftime('%Y-%m-%d %H:%M:%S')

HTML = r"""<!doctype html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nufena PC</title>
<style>
 body{margin:0;background:#0d0d0f;color:#eceff4;font:15px system-ui,-apple-system,sans-serif}
 #s{width:100%;display:block;background:#000;touch-action:manipulation}
 .bar{padding:6px;display:flex;gap:6px;flex-wrap:wrap;align-items:center;background:#15161a}
 input{flex:1 1 120px;min-width:100px;font-size:16px;padding:8px;background:#1e2027;color:#eceff4;border:1px solid #333;border-radius:8px}
 button{font-size:15px;padding:8px 11px;background:#262a33;color:#eceff4;border:1px solid #3a3f4b;border-radius:8px}
 button:active{background:#3a4150}
 #out{white-space:pre-wrap;font:12px ui-monospace,Menlo,monospace;color:#9ee7a8;padding:8px;margin:0;max-height:38vh;overflow:auto;background:#101215}
 #hint{padding:4px 8px;font-size:12px;color:#7b8290}
</style></head><body>
<img id="s" alt="desktop">
<div class="bar">
 <input id="t" placeholder="type here" autocapitalize="off" autocorrect="off">
 <button onclick="send()">Type</button>
 <button onclick="key(13)">Enter</button>
 <button onclick="key(9)">Tab</button>
 <button onclick="key(27)">Esc</button>
 <button onclick="combo(17,86)">Ctrl+V</button>
 <button onclick="combo(17,65)">Ctrl+A</button>
 <button onclick="combo(17,83)">Ctrl+S</button>
 <button onclick="clip()">Clip</button>
 <button onclick="toggle()">Cmd</button>
</div>
<div class="bar" id="b2" style="display:none">
 <input id="c" placeholder="command (cmd.exe)" autocapitalize="off" autocorrect="off">
 <button onclick="run()">Run</button>
</div>
<div id="hint">tap the screen to click it</div>
<pre id="out"></pre>
<script>
var K = new URLSearchParams(location.search).get('k') || '';
function q(p){ return p + (p.indexOf('?') >= 0 ? '&' : '?') + 'k=' + encodeURIComponent(K); }
var img = document.getElementById('s');
setInterval(function(){ img.src = q('/shot') + '&t=' + Date.now(); }, 900);
function send(){ var el = document.getElementById('t'); if(!el.value) return;
  fetch(q('/type'), {method:'POST', body:el.value}).then(function(){ el.value=''; }); }
function clip(){ var el = document.getElementById('t'); if(!el.value) return;
  fetch(q('/clip'), {method:'POST', body:el.value}).then(function(){ el.value=''; }); }
function key(c){ fetch(q('/key') + '&c=' + c, {method:'POST'}); }
function combo(m,c){ fetch(q('/combo') + '&m=' + m + '&c=' + c, {method:'POST'}); }
function toggle(){ var b = document.getElementById('b2'); b.style.display = (b.style.display === 'none') ? 'flex' : 'none'; }
function run(){ var el = document.getElementById('c'), o = document.getElementById('out');
  if(!el.value) return; o.textContent = 'running...';
  fetch(q('/run'), {method:'POST', body:el.value}).then(function(r){ return r.text(); })
    .then(function(t){ o.textContent = t; }).catch(function(e){ o.textContent = 'error ' + e; }); }
img.addEventListener('click', function(e){
  var r = img.getBoundingClientRect();
  var x = Math.round((e.clientX - r.left) * img.naturalWidth / r.width);
  var y = Math.round((e.clientY - r.top) * img.naturalHeight / r.height);
  fetch(q('/click') + '&x=' + x + '&y=' + y, {method:'POST'});
});
</script></body></html>
"""

CAP_PS = r"""
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
while($true){ try{
 $vs=[System.Windows.Forms.SystemInformation]::VirtualScreen
 $b=New-Object System.Drawing.Bitmap($vs.Width,$vs.Height)
 $g=[System.Drawing.Graphics]::FromImage($b)
 $g.CopyFromScreen($vs.Left,$vs.Top,0,0,$b.Size)
 $e=[System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders()|?{$_.MimeType -eq 'image/jpeg'}
 $p=New-Object System.Drawing.Imaging.EncoderParameters(1)
 $p.Param[0]=New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality,60)
 $b.Save('C:\srv\shot.jpg',$e,$p); $g.Dispose(); $b.Dispose() }catch{}
 Start-Sleep -Milliseconds 500 }
"""


def sha(s):
    return hashlib.sha256(s.encode('utf-8', 'replace')).hexdigest()


def inp(args):
    try:
        subprocess.Popen(['powershell', '-NoProfile', '-WindowStyle', 'Hidden',
                          '-ExecutionPolicy', 'Bypass', '-File', INP] + args)
    except Exception as e:
        with open(os.path.join(SRV, 'inp.err'), 'a', encoding='utf-8') as f:
            f.write('%s %s\n' % (time.strftime('%H:%M:%S'), e))


def run_cmd(cmd):
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    try:
        p = subprocess.run(['cmd', '/c', cmd], cwd=WORK, capture_output=True,
                           timeout=900, env=env)
        out = (p.stdout or b'') + (p.stderr or b'')
        return out.decode('utf-8', 'replace') + '\n[exit %d]' % p.returncode
    except subprocess.TimeoutExpired:
        return '[timeout after 900s]'
    except Exception as e:
        return '[error %s]' % e


def safe_path(rel):
    rel = (rel or '').replace('\\', '/').lstrip('/')
    full = os.path.abspath(os.path.join(WORK, rel))
    if not full.startswith(os.path.abspath(WORK)):
        return None
    return full


class H(BaseHTTPRequestHandler):
    server_version = 'nufena-pc'
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def send_body(self, code, body, ctype='text/plain; charset=utf-8'):
        if isinstance(body, str):
            body = body.encode('utf-8', 'replace')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def query(self):
        return urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)

    def gated(self):
        q = self.query()
        k = (q.get('k') or [''])[0]
        if CODE_SHA and sha(k) == CODE_SHA:
            return True
        BAD['n'] += 1
        if BAD['n'] > 10:
            threading.Thread(target=lambda: (time.sleep(1), os._exit(3))).start()
        self.send_body(403, 'wrong access code')
        return False

    def do_OPTIONS(self):
        self.send_body(204, '')

    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p == '/ping':
            self.send_body(200, 'ok')
            return
        if p == '/favicon.ico':
            self.send_body(204, '')
            return
        if not self.gated():
            return
        if p == '/':
            self.send_body(200, HTML, 'text/html; charset=utf-8')
        elif p == '/shot':
            try:
                with open(SHOT, 'rb') as f:
                    d = f.read()
            except Exception:
                d = b''
            self.send_body(200, d, 'image/jpeg')
        elif p == '/log':
            try:
                with open(LOGF, 'rb') as f:
                    d = f.read()[-4000:]
            except Exception:
                d = b'(no log yet)'
            self.send_body(200, d)
        elif p == '/who':
            import json
            info = {'started': STARTED, 'run': os.environ.get('GITHUB_RUN_ID', ''),
                    'python': sys.version.split()[0], 'cwd': WORK}
            self.send_body(200, json.dumps(info), 'application/json')
        elif p == '/get':
            q = self.query()
            fp = safe_path((q.get('path') or [''])[0])
            if not fp or not os.path.isfile(fp):
                self.send_body(404, 'no such file')
                return
            with open(fp, 'rb') as f:
                self.send_body(200, f.read(), 'application/octet-stream')
        else:
            self.send_body(404, 'not found')

    def do_POST(self):
        p = urllib.parse.urlparse(self.path).path
        if not self.gated():
            return
        q = self.query()
        n = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(n).decode('utf-8', 'replace') if n else ''
        if p == '/click':
            inp(['click', (q.get('x') or ['0'])[0], (q.get('y') or ['0'])[0]])
        elif p == '/dblclick':
            inp(['dblclick', (q.get('x') or ['0'])[0], (q.get('y') or ['0'])[0]])
        elif p == '/type' and body:
            with open(PAY, 'w', encoding='utf-8', newline='') as f:
                f.write(body)
            inp(['type'])
        elif p == '/clip' and body:
            with open(PAY, 'w', encoding='utf-8', newline='') as f:
                f.write(body)
            inp(['clip'])
        elif p == '/key':
            inp(['key', (q.get('c') or ['13'])[0]])
        elif p == '/combo':
            inp(['combo', (q.get('m') or ['17'])[0], (q.get('c') or ['86'])[0]])
        elif p == '/run' and body:
            self.send_body(200, run_cmd(body))
            return
        elif p == '/put':
            fp = safe_path((q.get('path') or [''])[0])
            if not fp:
                self.send_body(400, 'bad path')
                return
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, 'w', encoding='utf-8', newline='') as f:
                f.write(body)
            self.send_body(200, 'wrote %d bytes to %s' % (len(body.encode('utf-8')), fp))
            return
        else:
            self.send_body(404, 'not found')
            return
        self.send_body(204, '')


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    os.makedirs(SRV, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    if not CODE_SHA:
        print('NO CODE HASH')
        return 1
    with open(os.path.join(SRV, 'cap.ps1'), 'w', encoding='utf-8') as f:
        f.write(CAP_PS)
    subprocess.Popen(['powershell', '-NoProfile', '-WindowStyle', 'Hidden',
                      '-ExecutionPolicy', 'Bypass', '-File', os.path.join(SRV, 'cap.ps1')])
    print('capture loop started; listening on 8080', flush=True)
    S(('127.0.0.1', 8080), H).serve_forever()
    return 0


if __name__ == '__main__':
    sys.exit(main())
