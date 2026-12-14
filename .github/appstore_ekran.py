#!/usr/bin/env python3
"""App Store ekran görüntüleri: bir sürümün bütün dillerindeki iPhone (6.9″) ve iPad (13″) görüntülerini <klasör>/<dil>/<iphone|ipad>/*.jpg
ile değiştirir. Sürüm incelemeyi bekliyorsa önce gönderim geri çekilir (görüntüler ancak öyle değişir); sonra appstore.py yeniden gönderir.

Kullanım: appstore_ekran.py <sürüm> <klasör>     Ortam: KID, ISS, P8 (appstore.py gibi)."""
import glob, hashlib, json, os, sys, time, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(__file__))
V, DIR = sys.argv[1], sys.argv[2]
from appstore_api import call  # noqa: E402

TYPES = {"APP_IPHONE_67": "iphone", "APP_IPAD_PRO_3GEN_129": "ipad"}
EDITABLE = {"PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED", "INVALID_BINARY"}

app = call("GET", "/v1/apps?filter[bundleId]=com.tefsirhadis.kutuphane")["data"][0]["id"]
vs = call("GET", f"/v1/apps/{app}/appStoreVersions?filter[platform]=IOS&filter[versionString]={V}")["data"]
if not vs:
    sys.exit(f"{V} sürümü App Store Connect'te yok")
ver = vs[0]
st = ver["attributes"]["appStoreState"]
print("sürüm", V, st)
if st in ("IN_REVIEW", "PENDING_DEVELOPER_RELEASE", "READY_FOR_SALE", "PROCESSING_FOR_APP_STORE"):
    sys.exit(f"{V} şu an «{st}»: görüntüler bu sürümde değiştirilemez; bir sonraki sürümde yüklenir")
if st == "WAITING_FOR_REVIEW":
    subs = call("GET", f"/v1/reviewSubmissions?filter[app]={app}&filter[platform]=IOS&filter[state]=WAITING_FOR_REVIEW&limit=5")["data"]
    for s in subs:
        call("PATCH", f"/v1/reviewSubmissions/{s['id']}", {"data": {"type": "reviewSubmissions", "id": s["id"], "attributes": {"canceled": True}}})
        print("inceleme gönderimi geri çekildi", s["id"])
    for i in range(60):
        time.sleep(10)
        st = call("GET", f"/v1/appStoreVersions/{ver['id']}")["data"]["attributes"]["appStoreState"]
        print("durum", st)
        if st in EDITABLE:
            break
    else:
        sys.exit("sürüm düzenlenebilir duruma geçmedi")

up = 0
for loc in call("GET", f"/v1/appStoreVersions/{ver['id']}/appStoreVersionLocalizations?limit=50")["data"]:
    l = loc["attributes"]["locale"]
    lang = l[:2] if l[:2] in ("tr", "en", "ar") else "en"
    sets = call("GET", f"/v1/appStoreVersionLocalizations/{loc['id']}/appScreenshotSets?limit=50")["data"]
    for s in sets:  # the older device sizes: Apple scales the 6.9″ and 13″ ones down for them
        t = s["attributes"]["screenshotDisplayType"]
        if t not in TYPES and (t.startswith("APP_IPHONE") or t.startswith("APP_IPAD")):
            call("DELETE", f"/v1/appScreenshotSets/{s['id']}")
            print(l, "eski boyut silindi:", t)
    for t, dev in TYPES.items():
        files = sorted(glob.glob(f"{DIR}/{lang}/{dev}/*.jpg"))
        if not files:
            continue
        s = next((x for x in sets if x["attributes"]["screenshotDisplayType"] == t), None)
        if not s:
            s = call("POST", "/v1/appScreenshotSets", {"data": {"type": "appScreenshotSets", "attributes": {"screenshotDisplayType": t},
                                                              "relationships": {"appStoreVersionLocalization": {"data": {"type": "appStoreVersionLocalizations", "id": loc["id"]}}}}})["data"]
        for old in call("GET", f"/v1/appScreenshotSets/{s['id']}/appScreenshots?limit=50")["data"]:
            call("DELETE", f"/v1/appScreenshots/{old['id']}")
        ids = []
        for f in files:
            data = open(f, "rb").read()
            sh = call("POST", "/v1/appScreenshots", {"data": {"type": "appScreenshots", "attributes": {"fileName": os.path.basename(f), "fileSize": len(data)},
                                                             "relationships": {"appScreenshotSet": {"data": {"type": "appScreenshotSets", "id": s["id"]}}}}})["data"]
            for op in sh["attributes"]["uploadOperations"]:
                part = data[op["offset"]:op["offset"] + op["length"]]
                rq = urllib.request.Request(op["url"], data=part, method=op["method"], headers={h["name"]: h["value"] for h in op.get("requestHeaders") or []})
                urllib.request.urlopen(rq, timeout=120).read()
            call("PATCH", f"/v1/appScreenshots/{sh['id']}", {"data": {"type": "appScreenshots", "id": sh["id"],
                                                                     "attributes": {"uploaded": True, "sourceFileChecksum": hashlib.md5(data).hexdigest()}}})
            ids.append(sh["id"])
            up += 1
        call("PATCH", f"/v1/appScreenshotSets/{s['id']}/relationships/appScreenshots", {"data": [{"type": "appScreenshots", "id": i} for i in ids]})
        print(l, t, len(ids), "görüntü")

# Apple processes them; the version can go to review once all are done
for i in range(60):
    pend = 0
    for loc in call("GET", f"/v1/appStoreVersions/{ver['id']}/appStoreVersionLocalizations?limit=50")["data"]:
        for s in call("GET", f"/v1/appStoreVersionLocalizations/{loc['id']}/appScreenshotSets?limit=50")["data"]:
            for x in call("GET", f"/v1/appScreenshotSets/{s['id']}/appScreenshots?limit=50")["data"]:
                d = (x["attributes"].get("assetDeliveryState") or {}).get("state")
                if d == "FAILED":
                    sys.exit("Apple bir görüntüyü kabul etmedi: " + json.dumps(x["attributes"].get("assetDeliveryState"))[:500])
                if d != "COMPLETE":
                    pend += 1
    print("işlenmeyi bekleyen", pend)
    if not pend:
        break
    time.sleep(10)
print(f"EKRAN GORUNTULERI YUKLENDI {up}")
