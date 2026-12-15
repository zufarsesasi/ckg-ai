"""Verify SIMPUS -> CKG Bot SSO launch tokens.

SIDAK-BE mints a compact RS256 JWS (iss "simpus", aud "ckg-bot", exp = iat+60,
random jti) for a logged-in SIMPUS admin puskesmas; the browser hands it to
POST /auth/simpus-sso. Only the public key lives here (SIMPUS_SSO_PUBLIC_KEY_FILE).
"""

import re
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any, NamedTuple

import jwt
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from app.config import settings

LEEWAY_S = 30
# Launch tokens live 60 s. A token whose exp lies further ahead than this is
# refused, so the replay-guard key (REPLAY_TTL_S) always outlives the window in
# which the token would still verify (exp + LEEWAY_S).
MAX_REMAINING_S = 90
REPLAY_TTL_S = 120
_JTI_RE = re.compile(r"[0-9a-f]{32}")
_PG_INT_MAX = 2_147_483_647  # users.simpus_user_id / puskesmas.simpus_puskesmas_id are INTEGER
PUSKESMAS_NAME_MAX = 200


class SsoKeyUnavailable(RuntimeError):
    """Public key not configured or unreadable — the endpoint is disabled."""


class InvalidLaunchToken(ValueError):
    pass


class LaunchClaims(NamedTuple):
    simpus_user_id: int
    username: str
    name: str
    role: int
    puskesmas_id: int
    jti: str
    # SIMPUS puskesmas name for auto-provisioning (newer SIDAK-BE only; None
    # when absent — the old "not linked" 403 then applies).
    puskesmas_name: str | None = None
    # SIMPUS wilayah of the puskesmas, sanitized (see _opt_wilayah_claim); None
    # when absent or malformed. Feeds the ASIK default-alamat autofill.
    wilayah: dict[str, Any] | None = None


@lru_cache(maxsize=4)
def _load_key(path: str) -> RSAPublicKey:
    # lru_cache does not cache exceptions: a missing file is retried on the next
    # request, a successfully parsed key is read once.
    with open(path, "rb") as f:
        key = load_pem_public_key(f.read())
    if not isinstance(key, RSAPublicKey):
        raise TypeError("SIMPUS SSO public key is not an RSA key")
    return key


def public_key() -> RSAPublicKey:
    path = settings.SIMPUS_SSO_PUBLIC_KEY_FILE
    if not path:
        raise SsoKeyUnavailable("SIMPUS_SSO_PUBLIC_KEY_FILE is not set")
    try:
        return _load_key(path)
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm) as e:
        raise SsoKeyUnavailable(f"cannot load SIMPUS SSO public key: {e}") from e


def _int_claim(claims: dict[str, Any], name: str) -> int:
    v = claims.get(name)
    if not isinstance(v, int) or isinstance(v, bool):
        raise InvalidLaunchToken(f"claim {name!r} must be an integer")
    return v


def _str_claim(claims: dict[str, Any], name: str) -> str:
    v = claims.get(name)
    if not isinstance(v, str) or not v.strip():
        raise InvalidLaunchToken(f"claim {name!r} must be a non-empty string")
    return v.strip()


def _opt_name_claim(claims: dict[str, Any], name: str) -> str | None:
    """Optional string claim: absent / null / blank → None; non-string → invalid
    token; trimmed and cut to PUSKESMAS_NAME_MAX characters."""
    v = claims.get(name)
    if v is None:
        return None
    if not isinstance(v, str):
        raise InvalidLaunchToken(f"claim {name!r} must be a string")
    return v.strip()[:PUSKESMAS_NAME_MAX].strip() or None


WILAYAH_LEVELS = ("provinsi", "kabupaten", "kecamatan", "kelurahan")
_WILAYAH_KODE_RE = re.compile(r"[0-9]{1,16}")
_WILAYAH_NAMA_MAX = 100


def _opt_wilayah_claim(claims: dict[str, Any]) -> dict[str, Any] | None:
    """Optional `wilayah` claim, parsed LENIENTLY: it never invalidates the
    token. Each level is {"kode": digits, "nama": str | None} or None (a level
    with a bad kode is dropped to None, a bad nama to None). Not an object, or
    no level left → None."""
    raw = claims.get("wilayah")
    if not isinstance(raw, dict):
        return None
    out: dict[str, Any] = {}
    for key in WILAYAH_LEVELS:
        lv = raw.get(key)
        kode = lv.get("kode") if isinstance(lv, dict) else None
        if isinstance(kode, int) and not isinstance(kode, bool):
            kode = str(kode)
        if not isinstance(kode, str) or not _WILAYAH_KODE_RE.fullmatch(kode.strip()):
            out[key] = None
            continue
        nama = lv.get("nama")
        nama = nama.strip()[:_WILAYAH_NAMA_MAX].strip() if isinstance(nama, str) else ""
        out[key] = {"kode": kode.strip(), "nama": nama or None}
    return out if any(out.values()) else None


def verify_launch_token(token: str, key: RSAPublicKey) -> LaunchClaims:
    """Signature, alg (RS256 only), iss, aud, exp and claim shapes. Raises
    InvalidLaunchToken. Role and replay are the caller's checks."""
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=settings.SIMPUS_SSO_AUDIENCE,
            issuer=settings.SIMPUS_SSO_ISSUER,
            options={"require": ["exp", "aud", "iss", "jti", "sub"]},
            leeway=LEEWAY_S,
        )
    except jwt.PyJWTError as e:
        raise InvalidLaunchToken(str(e)) from e

    now = int(datetime.now(UTC).timestamp())
    if _int_claim(claims, "exp") > now + MAX_REMAINING_S:
        raise InvalidLaunchToken("token lifetime too long")
    jti = claims["jti"]
    if not isinstance(jti, str) or not _JTI_RE.fullmatch(jti):
        raise InvalidLaunchToken("claim 'jti' must be 32 lowercase hex characters")
    sub = claims["sub"]
    if not (isinstance(sub, str) and sub.isascii() and sub.isdigit() and len(sub) <= 10) or not (
        0 < int(sub) <= _PG_INT_MAX
    ):
        raise InvalidLaunchToken("claim 'sub' must be a positive numeric string")
    puskesmas_id = _int_claim(claims, "puskesmas_id")
    if not 0 < puskesmas_id <= _PG_INT_MAX:
        raise InvalidLaunchToken("claim 'puskesmas_id' out of range")
    username = _str_claim(claims, "username")
    name = claims.get("name")
    return LaunchClaims(
        simpus_user_id=int(sub),
        username=username,
        name=name.strip() if isinstance(name, str) and name.strip() else username,
        role=_int_claim(claims, "role"),
        puskesmas_id=puskesmas_id,
        jti=jti,
        puskesmas_name=_opt_name_claim(claims, "puskesmas_name"),
        wilayah=_opt_wilayah_claim(claims),
    )
