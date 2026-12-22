"""ASIK "SSI" API — the encrypted endpoints the Pelayanan page uses since 2026-12.

Seen live 2026-12-22 (BONANG I): the patient list, the detail and the
tatalaksana table moved to ``/api/pkg/ssi/*`` and every request AND response body
is ``{"_d": "<string>"}``. The old ``list-claim`` / ``specific-search`` /
``detail-screening`` / ``tatalaksana/list-detail`` calls are gone (detail-screening
answers 500).

How the site does it (ASIK's own bundle: ``useFetchSsi`` + the crypto module):

* After login the site sets cookie ``<cpid>_ctk`` (here ``asik_web_ctk``) =
  base64(JSON ``{csk, spk}``): ``spk`` = the server's P-256 public key (raw,
  base64) that requests are sealed to; ``csk`` = base64(JSON JWK), the browser's
  private key that responses are sealed to. ``GET /api/crypto-key`` sets it.
* HPKE (RFC 9180) base mode: DHKEM(P-256, HKDF-SHA256), HKDF-SHA256,
  ChaCha20-Poly1305, empty info and aad.
* Wire string: base64(``[len(L)] L ct enc``), L = the ciphertext length as ASCII
  digits; the trailing ``=`` are dropped and the string is wrapped in 5 random
  base36 chars, repeated at the end, followed by the number of ``=`` dropped.
* Request plaintext = JSON ``{"user": <user_eksternal summary>, ...payload}``.

Requests must be sent from the page itself (``fetch`` in the tab): the same
sealed call through ``context.request`` answered 403.

The responses are the puskesmas' own patient data, exactly what the page shows
its logged-in user.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import string
from urllib.parse import unquote

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from helpers.auth import SessionExpiredError

LIST_PATH = "/api/pkg/ssi/list-kunjungan-umum"
DETAIL_PATH = "/api/pkg/ssi/detail-screening-ssi"
TATALAKSANA_PATH = "/api/pkg/ssi/detail-tatalaksana"
# Tab label → the `status` the page sends for it (Pelayanan tab bar).
TAB_STATUS = {
    "Belum Pemeriksaan": "hadir",
    "Sedang Pemeriksaan": "layanan-mulai",
    "Selesai Pemeriksaan": "layanan-selesai",
}
PAGE_SIZE = 10  # what the page asks for
_RETRY_CODE = "ENCRYPTED_PAYLOAD_REQUIRED"  # the site re-sends once on this


class SsiError(RuntimeError):
    """An SSI call failed or returned something we cannot read."""


class ScreeningDateMismatch(RuntimeError):
    """A patient's detail is for another screening date than the one asked for."""


def local_date(value) -> str | None:
    """`YYYY-MM-DD` (Asia/Jakarta) from an ASIK date / timestamp, else None.

    A UTC timestamp is converted first: 2026-12-21T17:00:00Z is 22 Dec in WIB."""
    from datetime import datetime, timedelta, timezone
    if not isinstance(value, str) or len(value) < 10:
        return None
    s = value.strip()
    if len(s) == 10:
        try:
            datetime.strptime(s, "%Y-%m-%d")
        except ValueError:
            return None
        return s
    try:
        dt = datetime.fromisoformat(s)  # Python 3.11+ reads a trailing Z
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone(timedelta(hours=7)))
    return dt.date().isoformat()


def is_form_answer_fetch(url: str) -> bool:
    """True for the form page's request that delivers the patient's answers.

    Since 2026-12-22 that is `POST form.kemkes.go.id/api/proxy/kes-screening/
    asik/screening/asik/form-get-one` (fired for blank forms too); before it was
    `.../cha-formbuilder/.../get/skrining-layanan`. The write endpoint
    `submit/<program>/skrining-layanan` is not an answer fetch."""
    if "form-get-one" in url:
        return True
    return "skrining-layanan" in url and "/submit/" not in url


# ── HPKE (RFC 9180, base mode) ─────────────────────────────────────────────
_KEM_SUITE = b"KEM" + (16).to_bytes(2, "big")
_HPKE_SUITE = b"HPKE" + (16).to_bytes(2, "big") + (1).to_bytes(2, "big") + (3).to_bytes(2, "big")


def _extract(salt: bytes, ikm: bytes) -> bytes:
    return hmac.new(salt, ikm, hashlib.sha256).digest()


def _expand(prk: bytes, info: bytes, n: int) -> bytes:
    out, t, i = b"", b"", 1
    while len(out) < n:
        t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest()
        out += t
        i += 1
    return out[:n]


def _lx(suite: bytes, salt: bytes, label: bytes, ikm: bytes) -> bytes:
    return _extract(salt, b"HPKE-v1" + suite + label + ikm)


def _le(suite: bytes, prk: bytes, label: bytes, info: bytes, n: int) -> bytes:
    return _expand(prk, n.to_bytes(2, "big") + b"HPKE-v1" + suite + label + info, n)


def _key_nonce(dh: bytes, enc: bytes, pk_r: bytes) -> tuple[bytes, bytes]:
    ss = _le(_KEM_SUITE, _lx(_KEM_SUITE, b"", b"eae_prk", dh), b"shared_secret", enc + pk_r, 32)
    ctx = b"\x00" + _lx(_HPKE_SUITE, b"", b"psk_id_hash", b"") + _lx(_HPKE_SUITE, b"", b"info_hash", b"")
    secret = _lx(_HPKE_SUITE, ss, b"secret", b"")
    return _le(_HPKE_SUITE, secret, b"key", ctx, 32), _le(_HPKE_SUITE, secret, b"base_nonce", ctx, 12)


def _b64d(s: str) -> bytes:
    s = s.replace("-", "+").replace("_", "/")
    return base64.b64decode(s + "=" * (-len(s) % 4))


def _point(pub: ec.EllipticCurvePublicKey) -> bytes:
    return pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _unwrap(s: str, k: int = 5) -> str:
    if len(s) > 2 * k + 1 and s[:k] == s[-k - 1:-1] and s[-1].isdigit():
        return s[k:-k - 1] + "=" * int(s[-1])
    return s


def _wrap(b64: str, k: int = 5) -> str:
    body = b64.rstrip("=")
    tag = "".join(secrets.choice(string.digits + string.ascii_lowercase) for _ in range(k))
    return f"{tag}{body}{tag}{len(b64) - len(body)}"


def open_d(d: str, csk: str) -> str:
    """Decrypt a response `_d` with the browser key `csk` (base64 JSON JWK)."""
    jwk = json.loads(base64.b64decode(csk))
    sk = ec.derive_private_key(int.from_bytes(_b64d(jwk["d"]), "big"), ec.SECP256R1())
    raw = _b64d(_unwrap(d))
    o = raw[0]
    n = int(raw[1:o + 1].decode())
    ct, enc = raw[o + 1:o + 1 + n], raw[o + 1 + n:]
    dh = sk.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), enc))
    key, nonce = _key_nonce(dh, enc, _point(sk.public_key()))
    return ChaCha20Poly1305(key).decrypt(nonce, ct, b"").decode()


def seal_d(plaintext: str, spk: str) -> str:
    """Encrypt a request body to the server key `spk` (base64 raw P-256 point)."""
    pk_r = _b64d(spk)
    eph = ec.generate_private_key(ec.SECP256R1())
    enc = _point(eph.public_key())
    dh = eph.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), pk_r))
    key, nonce = _key_nonce(dh, enc, pk_r)
    ct = ChaCha20Poly1305(key).encrypt(nonce, plaintext.encode(), b"")
    length = str(len(ct)).encode()
    return _wrap(base64.b64encode(bytes([len(length)]) + length + ct + enc).decode())


# ── session keys ───────────────────────────────────────────────────────────
def session_keys(context) -> tuple[str, str] | None:
    """(csk, spk) from the session's ctk cookie, or None when absent/unreadable.
    Read fresh on every call: a re-login clears cookies."""
    try:
        cookies = context.cookies()
    except Exception:
        return None
    for c in cookies:
        name = c.get("name") or ""
        if name != "ctk" and not name.endswith("_ctk"):
            continue
        try:
            d = json.loads(base64.b64decode(unquote(c.get("value") or "")))
            if d.get("csk") and d.get("spk"):
                return d["csk"], d["spk"]
        except Exception:
            continue
    return None


def decode_body(context, body):
    """A captured response body with `_d` opened; other bodies unchanged.
    None when it is sealed but cannot be opened (no key, wrong key, bad JSON) —
    callers must treat that as "cannot read", never as "empty"."""
    if not (isinstance(body, dict) and isinstance(body.get("_d"), str)):
        return body
    keys = session_keys(context)
    if keys is None:
        return None
    try:
        return json.loads(open_d(body["_d"], keys[0]))
    except Exception:
        return None


# ── calls (sent from inside the page) ──────────────────────────────────────
# The `user` block useFetchSsi adds to every request (from localStorage).
_USER_JS = """() => {
  const blank = {user_id: '', nik: '', fullname: '', faskes_code: '', partner_code: '', partner_category_code: ''};
  try {
    const t = JSON.parse(localStorage.getItem('user_eksternal') ?? '{}');
    const u = String(t?.user_type ?? '').toUpperCase();
    return {user_id: String(t?.id ?? ''), nik: String(t?.nik ?? ''), fullname: String(t?.name ?? ''),
            faskes_code: String(t?.organitazion_ihs ?? ''), partner_code: String(t?.partner_code ?? ''),
            partner_category_code: u === 'MITRA' ? 'mitra' : u === 'FKTP' ? 'klinik' : ''};
  } catch (e) { return blank; }
}"""

_FETCH_JS = """async ({path, d, timeoutMs}) => {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(path, {method: 'POST', credentials: 'include', signal: ctl.signal,
      headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
      body: JSON.stringify({_d: d})});
    return {status: r.status, text: await r.text()};
  } catch (e) {
    return {status: 0, text: String(e)};
  } finally { clearTimeout(timer); }
}"""


def page_user(page) -> dict:
    return page.evaluate(_USER_JS)


def post(page, path: str, payload: dict, *, user: dict | None = None,
         timeout_ms: int = 30000) -> dict:
    """POST a sealed body from inside the page and return the opened response.

    401 → SessionExpiredError (the caller's re-login path). Any other failure →
    SsiError — a 403 here is not treated as an expired session (it does not
    mean one, and each SessionExpiredError costs a captcha login)."""
    for attempt in (1, 2):
        keys = session_keys(page.context)
        if keys is None:
            page.evaluate("() => fetch('/api/crypto-key', {credentials: 'include'}).then(r => r.status).catch(() => 0)")
            keys = session_keys(page.context)
            if keys is None:
                raise SsiError("ASIK crypto key cookie (ctk) not set — cannot call " + path)
        csk, spk = keys
        body = json.dumps({"user": user if user is not None else page_user(page), **payload},
                          separators=(",", ":"))
        res = page.evaluate(_FETCH_JS, {"path": path, "d": seal_d(body, spk), "timeoutMs": timeout_ms})
        status = int(res.get("status") or 0)
        try:
            obj = json.loads(res.get("text") or "")
        except ValueError:
            obj = None
        if status == 401:
            raise SessionExpiredError(f"{path} returned 401 (session expired)")
        if status == 0 or status >= 400:
            inner = obj.get("data") if isinstance(obj, dict) else None
            code = inner.get("code") if isinstance(inner, dict) else None
            if code == _RETRY_CODE and attempt == 1:
                continue
            msg = ""
            if isinstance(obj, dict):
                msg = str(obj.get("statusMessage") or obj.get("message") or "")[:160]
            raise SsiError(f"{path} returned {status}{': ' + msg if msg else ''}")
        if isinstance(obj, dict) and isinstance(obj.get("_d"), str):
            try:
                return json.loads(open_d(obj["_d"], csk))
            except Exception as e:
                raise SsiError(f"{path}: could not open the encrypted response ({type(e).__name__})") from e
        if isinstance(obj, dict):
            return obj
        raise SsiError(f"{path}: response is not JSON")
    raise SsiError(f"{path}: server kept asking for an encrypted payload")


def legacy_row(r: dict) -> dict:
    """A list-kunjungan-umum row in the old list-claim field names.

    No `screening_date`: the row has none. Its `register_date` is the day the
    patient REGISTERED (seen live 2026-12-22: the 22 Dec list held rows
    registered on the 21st), even though ASIK's own page labels it
    screening_date. The list is filtered by screening date server-side; the
    real date comes with the detail (checked by the scraper)."""
    patient = r.get("patient") if isinstance(r.get("patient"), dict) else {}
    return {
        "reg_id": r.get("reg_id"),
        "ticket_number": r.get("ticket_number"),
        "register_date": r.get("register_date"),
        "screening_date": None,
        "patient_nik": str(patient.get("nik") or "").strip(),
        "patient_full_name": patient.get("fullname") or "",
        "patient_birth_date": patient.get("birth_date"),
        "faskes_code": r.get("faskes_code"),
        "faskes_name": r.get("faskes_name"),
        "screening_count_all": r.get("screening_count_all"),
        "screening_count_done": r.get("screening_count_done"),
    }


def list_page(page, *, tab_name: str, date: str | None, page_num: int = 1,
              nik: str = "", user: dict | None = None) -> tuple[list[dict], dict]:
    """One page of a Pelayanan tab: (rows in legacy names, meta).

    Mirrors the page's own request. A NIK search drops the date filter, as the
    page does. Raises SsiError when the response is not the known shape."""
    user = user if user is not None else page_user(page)
    use_date = "" if nik else (date or "")
    payload = {
        "page": page_num, "limit": PAGE_SIZE, "faskes_code": user.get("faskes_code", ""),
        "screening_start_date": use_date, "screening_end_date": use_date,
        "partner_code": user.get("partner_code", ""), "ticket_number": "",
        "patient_nik": nik, "patient_name": "", "status": TAB_STATUS[tab_name],
    }
    resp = post(page, LIST_PATH, payload, user=user)
    data = resp.get("data") if isinstance(resp, dict) else None
    rows = data.get("list") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise SsiError(f"{LIST_PATH}: unrecognised response shape")
    meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    return [legacy_row(r) for r in rows if isinstance(r, dict)], meta


def normalize_detail(data: dict) -> dict:
    """detail-screening-ssi `data` with the old field names restored — the same
    mapping ASIK's own page applies (`xe` in its bundle)."""
    out = dict(data)
    out["screening_forms"] = [
        {**f,
         "FormCode": f.get("FormCode") or f.get("form_code") or "",
         "FormName": f.get("FormName") or f.get("form_name") or "",
         "FormLink": f.get("FormLink") or f.get("form_link") or "",
         "FormResult": f.get("FormResult", f.get("form_result")),
         "IsSubmitForm": bool(f.get("IsSubmitForm", f.get("is_submit_form", False))),
         "SubmitFormDate": f.get("SubmitFormDate", f.get("submit_form_date"))}
        for f in (data.get("screening_forms") or []) if isinstance(f, dict)
    ]
    out["screening_layanan"] = [
        {**lay, "list_pemeriksaan": [
            {**p, "IsSubmitForm": bool(p.get("IsSubmitForm", p.get("is_submit_form", False)))}
            for p in (lay.get("list_pemeriksaan") or []) if isinstance(p, dict)
        ]}
        for lay in (data.get("screening_layanan") or []) if isinstance(lay, dict)
    ]
    return out


def detail(page, *, reg_id: str, ticket_number: str = "") -> dict:
    """The patient's detail (normalised). Raises SsiError when ASIK has none."""
    resp = post(page, DETAIL_PATH, {"reg_id": reg_id, "ticket_number": ticket_number or ""})
    data = resp.get("data") if isinstance(resp, dict) else None
    if not isinstance(data, dict) or not data:
        raise SsiError(f"{DETAIL_PATH}: no detail for reg_id {reg_id}")
    return normalize_detail(data)


def tatalaksana(page, *, faskes_code: str, reg_id: str, program_code: str,
                screening_year: str) -> dict:
    """The patient's tatalaksana `data`, as the page requests it from Pelayanan.

    Its response shape has not been observed live yet (2026-12-22): the caller
    must refuse a shape it does not recognise rather than read it as empty."""
    resp = post(page, TATALAKSANA_PATH, {
        "screening_year": screening_year or "",
        "find_1": {"faskes_code": faskes_code or "", "intervensi_id": ""},
        "find_2": {"faskes_code": faskes_code or "", "reg_id": reg_id, "program_code": program_code or "pkg"},
    })
    data = resp.get("data") if isinstance(resp, dict) else None
    if not isinstance(data, dict):
        raise SsiError(f"{TATALAKSANA_PATH}: unrecognised response shape")
    return data
