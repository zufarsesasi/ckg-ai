"""A FAKE ASIK login page on 127.0.0.1, for offline tests of scraper.py
--login-only. Never talks to the real ASIK.

It mimics only what helpers/auth.py::login touches: /ckg-pelayanan bounces to
/login without a session cookie; the login page has email / password inputs, a
captcha <img alt="image-captcha"> carrying a data URL with a refresh button
beside it, a "Masukkan captcha" input, and a "Masuk" control that is a disabled
<div> until the captcha input has text. A rejected submit shows ASIK's
"Belum berhasil masuk" dialog (a div with class backdrop-blur) and the page
fetches a fresh captcha by itself, as the live page does.
"""

import base64
import json
import threading
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WRONG_CREDENTIALS = "Email atau kata sandi Anda salah. Silahkan coba kembali"
WRONG_CAPTCHA = "Validasi Captcha gagal atau kedaluwarsa. Silahkan coba kembali"

LOGIN_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>Login ASIK (fake)</title></head>
<body>
<form id="f" onsubmit="return false">
  <input type="email" name="email" placeholder="Email">
  <input type="password" name="password" placeholder="Kata sandi">
  <div class="row">
    <div class="wrap"><img alt="image-captcha" id="cap" width="120" height="40"></div>
    <button type="button" id="refresh">R</button>
  </div>
  <input id="captcha" name="captcha" placeholder="Masukkan captcha">
  <div id="slot"><div class="bg-disabled cursor-not-allowed">Masuk</div></div>
</form>
<div id="modal"></div>
<script>
let capId = "";
const slot = document.getElementById("slot");
const cap = document.getElementById("cap");
const input = document.getElementById("captcha");
const disabledMasuk = '<div class="bg-disabled cursor-not-allowed">Masuk</div>';
async function loadCaptcha() {
  const r = await fetch("/api/captcha");
  const j = await r.json();
  capId = j.id;
  cap.src = j.src;
}
document.getElementById("refresh").addEventListener("click", loadCaptcha);
input.addEventListener("input", () => {
  if (input.value) {
    if (!document.getElementById("masuk")) {
      slot.innerHTML = '<button type="submit" id="masuk">Masuk</button>';
      document.getElementById("masuk").addEventListener("click", submit);
    }
  } else {
    slot.innerHTML = disabledMasuk;
  }
});
async function submit() {
  const body = {
    email: document.querySelector('input[name=email]').value,
    password: document.querySelector('input[name=password]').value,
    captcha_id: capId,
    captcha: input.value,
  };
  const r = await fetch("/api/login", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
  if (r.ok) { location.href = "/ckg-pelayanan"; return; }
  const j = await r.json();
  document.getElementById("modal").innerHTML =
    '<div class="fixed backdrop-blur-5"><div>Belum berhasil masuk <p>' + j.message +
    '</p><button type="button" class="btn-fill-warning" id="ok">Ok</button></div></div>';
  document.getElementById("ok").addEventListener("click", () => {
    document.getElementById("modal").innerHTML = "";
  });
  input.value = "";
  slot.innerHTML = disabledMasuk;
  loadCaptcha();  // like ASIK: a fresh captcha right after every rejected submit
}
loadCaptcha();
</script>
</body></html>
"""


class FakeAsik:
    """``FakeAsik(email, password, captchas)`` where captchas is a list of
    ``(label, bytes, mime)``; served round-robin. ``submits`` records every
    POST /api/login as ``(captcha_ok, creds_ok)``; ``paths`` every request."""

    def __init__(self, email: str, password: str, captchas: list[tuple[str, bytes, str]]):
        self.email = email
        self.password = password
        self.captchas = captchas
        self.issued: dict[str, str] = {}
        self.submits: list[tuple[bool, bool]] = []
        self.paths: list[str] = []
        self._n = 0
        self._lock = threading.Lock()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()

    def _next_captcha(self) -> dict:
        with self._lock:
            label, data, mime = self.captchas[self._n % len(self.captchas)]
            self._n += 1
            cid = f"c{self._n}"
            self.issued[cid] = label
        return {"id": cid, "src": f"data:{mime};base64,{base64.b64encode(data).decode()}"}

    def _login(self, body: dict) -> tuple[bool, bool]:
        with self._lock:
            captcha_ok = self.issued.pop(body.get("captcha_id", ""), None) == body.get("captcha")
            creds_ok = body.get("email") == self.email and body.get("password") == self.password
            self.submits.append((captcha_ok, creds_ok))
        return captcha_ok, creds_ok

    def _handler(self):
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body: bytes, ctype="text/html", headers=None):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _json(self, code, obj, headers=None):
                self._send(code, json.dumps(obj).encode(), "application/json", headers)

            def _logged_in(self) -> bool:
                c = SimpleCookie(self.headers.get("Cookie") or "")
                return "sess" in c and c["sess"].value == "ok"

            def do_GET(self):
                fake.paths.append(f"GET {self.path}")
                path = self.path.split("?")[0]
                if path == "/login":
                    self._send(200, LOGIN_HTML.encode())
                elif path == "/ckg-pelayanan":
                    if self._logged_in():
                        self._send(200, b"<html><body>CKG Pelayanan (fake)</body></html>")
                    else:
                        self._send(302, b"", headers={"Location": "/login"})
                elif path == "/api/captcha":
                    self._json(200, fake._next_captcha())
                else:
                    self._send(200, b"<html><body>fake</body></html>")

            def do_POST(self):
                fake.paths.append(f"POST {self.path}")
                if self.path != "/api/login":
                    self._json(404, {"message": "not found"})
                    return
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                captcha_ok, creds_ok = fake._login(body)
                if not captcha_ok:
                    self._json(400, {"message": WRONG_CAPTCHA})
                elif not creds_ok:
                    self._json(400, {"message": WRONG_CREDENTIALS})
                else:
                    self._json(200, {"ok": True}, {"Set-Cookie": "sess=ok; Path=/"})

        return H
