#!/usr/bin/env python3
"""App Store'a gönderim: TestFlight'a yüklenen yapıyı App Store sürümüne bağlar, «Neler yeni» metnini her dilde yazar
ve sürümü Apple incelemesine gönderir (onaylanınca kendiliğinden yayımlanır).

Kullanım (appstore.yml çalıştırır): appstore.py <sürüm> [yapı no]
Ortam: KID, ISS (App Store Connect API anahtarı), AuthKey.p8 yolu P8, NOTLAR (base64 JSON {"tr": [...], "en": [...], "ar": [...]})."""
import base64, json, os, sys, time, urllib.error, urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils

V = sys.argv[1]
YAPI = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else ""
API = "https://api.appstoreconnect.apple.com"
KEY = serialization.load_pem_private_key(open(os.environ["P8"], "rb").read(), password=None)
EDITABLE = {"PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED", "INVALID_BINARY"}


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


def notes():
    try:
        n = json.loads(base64.b64decode(os.environ.get("NOTLAR", "")).decode())
    except Exception:
        n = {}
    out = {}
    for k in ("tr", "en", "ar"):
        v = n.get(k) or []
        if isinstance(v, str):
            v = [x for x in v.splitlines() if x.strip()]
        if v:
            t = "\n".join("• " + x.strip().lstrip("•-– ").strip() for x in v)
            # Apple refuses some transliteration marks in «What's new» (ʿ ʾ): plain apostrophes
            out[k] = t.translate({0x2BF: "'", 0x2BE: "'", 0x2BB: "'", 0x2BC: "'"})[:3900]
    return out


app = call("GET", "/v1/apps?filter[bundleId]=com.tefsirhadis.kutuphane")["data"][0]["id"]
print("uygulama", app)

# 1. the build, once Apple has processed it (up to an hour after the upload)
q = f"/v1/builds?filter[app]={app}&filter[preReleaseVersion.version]={V}&sort=-uploadedDate&limit=5" + (f"&filter[version]={YAPI}" if YAPI else "")
build = None
for i in range(120):
    d = call("GET", q)["data"]
    if d:
        b = d[0]
        st = b["attributes"].get("processingState")
        print("yapı", b["attributes"].get("version"), st)
        if st == "VALID":
            build = b
            break
        if st in ("FAILED", "INVALID"):
            sys.exit("yapı Apple'da geçersiz: " + st)
    else:
        print("yapı henüz görünmüyor")
    time.sleep(30)
if not build:
    sys.exit("yapı bir saatte hazır olmadı")
if build["attributes"].get("usesNonExemptEncryption") is None:
    call("PATCH", f"/v1/builds/{build['id']}", {"data": {"type": "builds", "id": build["id"], "attributes": {"usesNonExemptEncryption": False}}})

# 2. the App Store version: this one if it is there, else the one being prepared renamed, else a new one
vs = call("GET", f"/v1/apps/{app}/appStoreVersions?filter[platform]=IOS&limit=20")["data"]
for x in vs:
    print("sürüm", x["attributes"]["versionString"], x["attributes"]["appStoreState"])
ver = next((x for x in vs if x["attributes"]["versionString"] == V), None)
if ver and ver["attributes"]["appStoreState"] in ("WAITING_FOR_REVIEW", "IN_REVIEW", "PENDING_DEVELOPER_RELEASE", "READY_FOR_SALE", "PROCESSING_FOR_APP_STORE"):
    print(f"{V} zaten gönderilmiş: {ver['attributes']['appStoreState']}")
    print("APPSTORE TAMAM")
    sys.exit(0)
if not ver:
    ver = next((x for x in vs if x["attributes"]["appStoreState"] in EDITABLE), None)
    if ver:
        call("PATCH", f"/v1/appStoreVersions/{ver['id']}", {"data": {"type": "appStoreVersions", "id": ver["id"], "attributes": {"versionString": V, "releaseType": "AFTER_APPROVAL"}}})
    else:
        waiting = [x for x in vs if x["attributes"]["appStoreState"] in ("WAITING_FOR_REVIEW", "IN_REVIEW")]
        if waiting:
            sys.exit(f"başka bir sürüm incelemede ({waiting[0]['attributes']['versionString']}); o bitince yeniden denenmeli")
        ver = call("POST", "/v1/appStoreVersions", {"data": {"type": "appStoreVersions", "attributes": {"platform": "IOS", "versionString": V, "releaseType": "AFTER_APPROVAL"},
                                                             "relationships": {"app": {"data": {"type": "apps", "id": app}}}}})["data"]
vid = ver["id"]
print("App Store sürümü", V, vid)
call("PATCH", f"/v1/appStoreVersions/{vid}/relationships/build", {"data": {"type": "builds", "id": build["id"]}})

# the phased release (as on Google Play): Apple gives the update to automatic updates over seven days once approved;
# the panel (Mağazalar › App Store) can pause it or open it to all
try:
    ph = (call("GET", f"/v1/appStoreVersions/{vid}/appStoreVersionPhasedRelease", ok409=True) or {}).get("data")
except SystemExit as e:   # none yet may also come back as «not found»
    print("kademeli yayın okunamadı:", str(e)[:200]); ph = None
if not ph:
    try:   # a release without it still goes to review
        r = call("POST", "/v1/appStoreVersionPhasedReleases", {"data": {"type": "appStoreVersionPhasedReleases", "attributes": {"phasedReleaseState": "INACTIVE"},
                                                                         "relationships": {"appStoreVersion": {"data": {"type": "appStoreVersions", "id": vid}}}}}, ok409=True)
        print("kademeli yayın:", "zaten var" if "_conflict" in r else "açıldı")
    except SystemExit as e:
        print("kademeli yayın açılamadı:", str(e)[:300])

# the store texts approved in the admin panel (İndirmeler › Mağaza metinleri): the name, subtitle, description,
# keywords and promotional text of this new version (Apple lets them change only with a version)
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import magaza_metin as MM
    T = ((MM.sayac("GET") or {}).get("onay") or {}).get("app")
    if T:
        infos = call("GET", f"/v1/apps/{app}/appInfos")["data"]
        iduz = next((i for i in infos if (i["attributes"].get("appStoreState") or i["attributes"].get("state")) not in ("READY_FOR_SALE", "READY_FOR_DISTRIBUTION")), None)
        class _A: call = staticmethod(call)
        print(MM.app_uygula(T, A=_A, surum_id=vid, info_id=iduz["id"] if iduz else None))
except SystemExit as e:
    print("mağaza metinleri uygulanamadı:", str(e)[:200])
except Exception as e:
    print("mağaza metinleri uygulanamadı:", str(e)[:200])

# 3. «What's new» in each language of the listing
N = notes()
for loc in call("GET", f"/v1/appStoreVersions/{vid}/appStoreVersionLocalizations?limit=50")["data"]:
    l = loc["attributes"]["locale"]
    t = N.get(l[:2]) or N.get("en") or N.get("tr")
    if t:
        call("PATCH", f"/v1/appStoreVersionLocalizations/{loc['id']}", {"data": {"type": "appStoreVersionLocalizations", "id": loc["id"], "attributes": {"whatsNew": t}}})
        print("neler yeni:", l)

# 4. to review: an open submission of the app is used, else a new one
subs = call("GET", f"/v1/reviewSubmissions?filter[app]={app}&filter[platform]=IOS&filter[state]=READY_FOR_REVIEW,UNRESOLVED_ISSUES&limit=5")["data"]
sub = subs[0] if subs else call("POST", "/v1/reviewSubmissions", {"data": {"type": "reviewSubmissions", "attributes": {"platform": "IOS"},
                                                                          "relationships": {"app": {"data": {"type": "apps", "id": app}}}}})["data"]
r = call("POST", "/v1/reviewSubmissionItems", {"data": {"type": "reviewSubmissionItems", "relationships": {
    "reviewSubmission": {"data": {"type": "reviewSubmissions", "id": sub["id"]}},
    "appStoreVersion": {"data": {"type": "appStoreVersions", "id": vid}}}}}, ok409=True)
if "_conflict" in r:
    print("sürüm zaten bu gönderimde:", r["_conflict"][:300])
call("PATCH", f"/v1/reviewSubmissions/{sub['id']}", {"data": {"type": "reviewSubmissions", "id": sub["id"], "attributes": {"submitted": True}}})
print(f"INCELEMEYE GONDERILDI surum={V} yapi={build['attributes'].get('version')}")
print("APPSTORE TAMAM")
