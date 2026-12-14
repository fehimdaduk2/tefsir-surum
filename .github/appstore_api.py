"""App Store Connect API: the signed token and the calls (appstore_ekran.py)."""
import base64, json, os, sys, time, urllib.error, urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils

API = "https://api.appstoreconnect.apple.com"
KEY = serialization.load_pem_private_key(open(os.environ["P8"], "rb").read(), password=None)


def token():
    b = lambda d: base64.urlsafe_b64encode(d).rstrip(b"=")
    h = b(json.dumps({"alg": "ES256", "kid": os.environ["KID"], "typ": "JWT"}).encode())
    n = int(time.time())
    p = b(json.dumps({"iss": os.environ["ISS"], "iat": n, "exp": n + 900, "aud": "appstoreconnect-v1"}).encode())
    r, s = utils.decode_dss_signature(KEY.sign(h + b"." + p, ec.ECDSA(hashes.SHA256())))
    return (h + b"." + p + b"." + b(r.to_bytes(32, "big") + s.to_bytes(32, "big"))).decode()


def call(method, path, body=None, ok409=False):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + token(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read()
            return json.loads(t) if t else {}
    except urllib.error.HTTPError as e:
        t = e.read().decode(errors="replace")
        if ok409 and e.code == 409:
            return {"_conflict": t}
        sys.exit(f"HATA {method} {path}: {e.code} {t[:1500]}")


