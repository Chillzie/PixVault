import http.server, json, os, secrets, shutil, socket
from urllib.parse import urlparse, parse_qs, quote

FOLDER = "shared_photos"
CODE = f"{secrets.randbelow(10**6):06d}"
os.makedirs(FOLDER, exist_ok=True)

PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Offline photo share</title>
<body style="font:1.1rem system-ui;max-width:30rem;margin:auto;padding:1rem">
<h1>Offline photo share</h1>
<p><input id=code placeholder="Code on the laptop" inputmode=numeric> <button onclick=list()>Show photos</button></p>
<p><label>Send photos<br><input type=file multiple onchange=send(this)></label></p>
<p id=status></p><ul id=files></ul>
<script>
const q=()=>"code="+encodeURIComponent(code.value);
async function list(){
  const r=await fetch("/list?"+q());
  if(!r.ok){status.textContent="Wrong code.";return}
  files.textContent="";
  for(const n of await r.json()){
    const li=document.createElement("li"),a=document.createElement("a");
    a.textContent=n;a.href="/get?"+q()+"&name="+encodeURIComponent(n);
    li.append(a);files.append(li);
  }
}
async function send(input){
  for(const f of input.files){
    status.textContent="Sending "+f.name+"...";
    const r=await fetch("/upload?"+q()+"&name="+encodeURIComponent(f.name),{method:"POST",body:f}).catch(()=>null);
    if(!r||!r.ok){status.textContent="Failed: "+f.name+". Check the code and Wi-Fi.";return}
  }
  status.textContent="Sent.";list();
}
</script>"""

class Handler(http.server.BaseHTTPRequestHandler):
    def reply(self, status, body=b"", kind="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def query(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        return url.path, q, os.path.basename(q.get("name", "").replace("\\", "/"))

    def do_GET(self):
        path, q, name = self.query()
        if path == "/":
            return self.reply(200, PAGE.encode(), "text/html; charset=utf-8")
        if q.get("code") != CODE:
            return self.reply(403)
        if path == "/list":
            return self.reply(200, json.dumps(sorted(os.listdir(FOLDER))).encode(), "application/json")
        file = os.path.join(FOLDER, name)
        if path != "/get" or not os.path.isfile(file):
            return self.reply(404)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(name))
        self.send_header("Content-Length", str(os.path.getsize(file)))
        self.end_headers()
        with open(file, "rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def do_POST(self):
        path, q, name = self.query()
        left = int(self.headers.get("Content-Length", 0))
        if path != "/upload" or q.get("code") != CODE or name in ("", ".", ".."):
            return self.reply(403)
        stem, ext = os.path.splitext(name)
        target, n = os.path.join(FOLDER, name), 1
        while os.path.exists(target):
            target, n = os.path.join(FOLDER, f"{stem}_{n}{ext}"), n + 1
        with open(target, "wb") as f:
            while left:
                chunk = self.rfile.read(min(left, 65536))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        if left:
            os.remove(target)
            return self.reply(400)
        self.reply(200)

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(("10.255.255.255", 1))
    ip = s.getsockname()[0]
except OSError:
    ip = "YOUR-LAPTOP-IP"
s.close()
print(f"On the phone, open  http://{ip}:8000\nCode: {CODE}\nPress Ctrl+C to stop.")
http.server.ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
