#!/usr/bin/env python3
"""İndirme sayıları → yönetim paneli (her saat .github/workflows/sayim.yml). Sayılar herkese açık bir dosyaya
yazılmaz: GitHub'ın bu iş için imzaladığı kısa ömürlü kimlik belgesiyle (OIDC) projenin sayacına gönderilir; sayaç
belgeyi GitHub'ın anahtarlarıyla doğrular (yalnız bu depo, main dalı). Yöntem: güncelleme dosyaları (Guncelleme-*)
ayrı sayılır; tarayıcıların ve denetleyicilerin her dosyadan indirmesi, her sürümün en az indirilen dosyası kadar düşülür."""
import sys, base64, csv, datetime, gzip, json, os, subprocess, tempfile, time, urllib.error, urllib.parse, urllib.request

API = "https://api.github.com/repos/fehimdaduk2/tefsir-surum/releases?per_page=100&page=%d"

# ---- the connections' health (panel › Genel › Bağlantılar): each store and service this job reads, whether it
# answered this hour; a failure is known by the message printed for it, so no reading needs to say it twice ----
SAG_HATA = [("App Store raporu alınamadı", "apple_satis"), ("App Store atlandı", "apple_satis"), ("App Store yorumları", "apple_yorum"),
            ("App Store durumu", "apple_durum"), ("App Store analiz atlandı", "apple_analiz"), ("TestFlight", "testflight"), ("App Store komutu ol", "apple_durum"),
            ("Apple tarihleri alınamadı", "apple_tarih"),
            ("Google Play raporları", "play_rapor"), ("Google Play atlandı", "play_rapor"), ("Android vitals", "play_vitals"), ("Play bellek ölçümü alınamadı", "play_vitals"),
            ("Play LMK", "play_vitals"), ("Google Play yorumları", "play_yorum"), ("Google Play durumu", "play_durum"), ("Play komutu ol", "play_durum"),
            ("Microsoft Store (", "ms_analiz"), ("Microsoft Store analizi alınamadı", "ms_analiz"), ("Microsoft Store atlandı", "ms_analiz"), ("Microsoft Store durumu", "ms_durum"),
            ("Sponsors okunamadı", "sponsor"), ("Sponsors atlandı", "sponsor"), ("Cevap kuyruğu", "sayac"), ("Play komutu okunamadı", "sayac"), ("App Store komutu okunamadı", "sayac")]
SAG = {}
_print = print
def print(*a, **k):
    m = " ".join(str(x) for x in a)
    for pre, ad in SAG_HATA:
        if m.startswith(pre) and ad not in SAG: SAG[ad] = m[:200]
    _print(*a, **k)
SAYAC = "https://tefsir-sayac.tefsirkutuphanesi.workers.dev/indirme"


def kind(n):
    n = n.lower()
    if n.startswith("guncelleme-"): return None
    if n == "kurulum.exe": return "windows"
    if "macos" in n: return "mac"
    if "linux" in n: return "linux"
    if n.endswith(".apk"): return "android"
    return None


def get(url, tok=None):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "tefsir-sayim"})
    if tok: req.add_header("Authorization", "Bearer " + tok)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


# ---- the App Store: Apple's daily sales reports (App Store Connect API, the key the iOS build uses). Only the first
# downloads of the app are counted (product types 1, 1F, 1T); updates (7…) are not. Needs the vendor number
# (App Store Connect › Payments and Financial Reports, top left) as the APPLE_VENDOR_NUMBER secret; without it, skipped.
APP_ID = "6837263950"


def b64u(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def apple_jwt(kid, iss, p8):
    head = b64u(json.dumps({"alg": "ES256", "kid": kid, "typ": "JWT"}).encode())
    now = int(time.time())
    body = b64u(json.dumps({"iss": iss, "iat": now, "exp": now + 900, "aud": "appstoreconnect-v1"}).encode())
    with tempfile.NamedTemporaryFile("w", suffix=".p8", delete=False) as f:
        f.write(p8); key = f.name
    try:
        der = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key], input=(head + "." + body).encode(), capture_output=True, check=True).stdout
    finally:
        os.unlink(key)
    # DER (SEQUENCE of two INTEGERs) → the raw 64-byte r||s a JWT wants
    i = 2 + (der[1] & 0x7f if der[1] & 0x80 else 0)
    def integer(i):
        n = der[i + 1]; v = der[i + 2:i + 2 + n]; return v.lstrip(b"\0").rjust(32, b"\0"), i + 2 + n
    r, i = integer(i); s_, _ = integer(i)
    return head + "." + body + "." + b64u(r + s_)


def appstore():
    kid, iss, p8, vendor = (os.environ.get(k, "").strip() for k in ("APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID", "APPLE_API_KEY_P8", "APPLE_VENDOR_NUMBER"))
    vendor = "".join(ch for ch in vendor if ch.isdigit())   # «Vendor # 9…» pasted whole works too
    if not (kid and iss and p8 and vendor):
        return []
    tok, out = apple_jwt(kid, iss, p8), []
    for back in range(1, 6):
        d = (datetime.date.today() - datetime.timedelta(days=back)).isoformat()
        url = ("https://api.appstoreconnect.apple.com/v1/salesReports?filter[frequency]=DAILY&filter[reportDate]=%s"
               "&filter[reportSubType]=SUMMARY&filter[reportType]=SALES&filter[vendorNumber]=%s&filter[version]=1_1") % (d, vendor)
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok, "Accept": "application/a-gzip"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                rows = gzip.decompress(r.read()).decode("utf-8").splitlines()
        except urllib.error.HTTPError as e:
            if e.code == 404:          # no report for that day (yet, or nothing sold)
                continue
            try:   # Apple's reason (numbers taken out: the log of this public repository is open to all)
                er = (json.loads(e.read().decode(errors="replace")).get("errors") or [{}])[0]
                why = "".join(ch if not ch.isdigit() else "#" for ch in "%s: %s" % (er.get("code", ""), er.get("detail", "")))[:300]
            except Exception: why = ""
            print("App Store raporu alınamadı:", d, e.code, why)
            if "vendor" in str(why).lower():   # the secret itself is masked: only its shape, to tell a typo from a wrong number
                print(f"  (APPLE_VENDOR_NUMBER {len(vendor)} karakter, {'yalnız rakam' if vendor.isdigit() else 'rakam dışı karakter var'})")
            continue
        head = rows[0].split("\t"); ix = {h: n for n, h in enumerate(head)}
        n = 0
        for line in rows[1:]:
            c = line.split("\t")
            if len(c) == len(head) and c[ix["Apple Identifier"]] == APP_ID and c[ix["Product Type Identifier"]].startswith("1"):
                n += int(float(c[ix["Units"]] or 0))
        out.append({"gun": d, "sayi": n})
    return out


# ---- the stores' reviews: the stars, title, text, language, country and version; never the reviewer's name ----
def reviews():
    out = []
    kid, iss, p8 = (os.environ.get(k, "").strip() for k in ("APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID", "APPLE_API_KEY_P8"))
    if kid and iss and p8:
        try:
            req = urllib.request.Request("https://api.appstoreconnect.apple.com/v1/apps/%s/customerReviews?sort=-createdDate&limit=100&include=response" % APP_ID,
                                         headers={"Authorization": "Bearer " + apple_jwt(kid, iss, p8)})
            with urllib.request.urlopen(req, timeout=60) as r:
                j = json.load(r)
                resp = {x["id"]: (x.get("attributes") or {}).get("responseBody") for x in j.get("included", []) if x.get("type") == "customerReviewResponses"}
                for x in j.get("data", []):
                    a = x.get("attributes", {})
                    ts = int(datetime.datetime.fromisoformat(a["createdDate"].replace("Z", "+00:00")).timestamp())
                    rid = (((x.get("relationships") or {}).get("response") or {}).get("data") or {}).get("id")
                    out.append({"id": "app:" + x["id"], "ts": ts, "puan": a.get("rating"), "baslik": a.get("title") or "", "metin": a.get("body") or "", "ulke": (a.get("territory") or "")[:3],
                                "cevap": resp.get(rid) if rid else None})
        except Exception as e:
            print("App Store yorumları alınamadı:", e)
    raw = os.environ.get("GOOGLE_PLAY_ANAHTAR", "").strip()
    if raw:
        try:
            tok = google_token(json.loads(raw), ["https://www.googleapis.com/auth/androidpublisher"])
            req = urllib.request.Request("https://androidpublisher.googleapis.com/androidpublisher/v3/applications/%s/reviews?maxResults=100" % PKG, headers={"Authorization": "Bearer " + tok})
            with urllib.request.urlopen(req, timeout=60) as r:
                for x in json.load(r).get("reviews", []):
                    c = next((k["userComment"] for k in x.get("comments", []) if "userComment" in k), None)
                    if not c: continue
                    dv = next((k["developerComment"] for k in x.get("comments", []) if "developerComment" in k), None)
                    out.append({"id": "play:" + x["reviewId"], "ts": int(c.get("lastModified", {}).get("seconds", 0)), "puan": c.get("starRating"), "metin": (c.get("text") or "").strip(),
                                "dil": (c.get("reviewerLanguage") or "")[:12], "surum": c.get("appVersionName") or "", "cevap": (dv or {}).get("text")})
        except urllib.error.HTTPError as e:
            try: why = json.loads(e.read().decode()).get("error", {}).get("message", "")
            except Exception: why = ""
            print("Google Play yorumları alınamadı: HTTP %d: %s" % (e.code, why[:300]))
        except Exception as e:
            print("Google Play yorumları alınamadı:", e)
    return [x for x in out if x["ts"] > 1.5e9]


# ---- Google Play: the statistics Play Console writes every day as CSV files (UTF-16) into its Cloud Storage bucket,
# read with a service account invited to Play Console (read-only: bulk reports, app quality). The secrets:
# GOOGLE_PLAY_ANAHTAR (the service account's JSON key) and GOOGLE_PLAY_KOVA (gs://pubsite_prod_rev_…); without them, skipped.
PKG = "com.tefsirhadis.kutuphane"


def google_token(key, scopes):
    head = b64u(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    now = int(time.time())
    body = b64u(json.dumps({"iss": key["client_email"], "scope": " ".join(scopes), "aud": "https://oauth2.googleapis.com/token", "iat": now, "exp": now + 3000}).encode())
    with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as f:
        f.write(key["private_key"]); kf = f.name
    try:
        sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", kf], input=(head + "." + body).encode(), capture_output=True, check=True).stdout
    finally:
        os.unlink(kf)
    data = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": head + "." + body + "." + b64u(sig)}).encode()
    with urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=data), timeout=30) as r:
        return json.load(r)["access_token"]


def gcs_csv(tok, bucket, name):
    url = "https://storage.googleapis.com/storage/v1/b/%s/o/%s?alt=media" % (bucket, urllib.parse.quote(name, safe=""))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": "Bearer " + tok}), timeout=60) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404: return []
        try: why = json.loads(e.read().decode()).get("error", {}).get("message", "")
        except Exception: why = ""
        raise RuntimeError("%s okunamadı (%d): %s" % (name.split("/")[-1], e.code, why[:300]))
    for enc in ("utf-16", "utf-8-sig"):
        try:
            text = raw.decode(enc); break
        except UnicodeDecodeError:
            continue
    import csv, io
    return list(csv.DictReader(io.StringIO(text)))


def num(v):
    try: return float(str(v).replace(",", "") or 0)
    except ValueError: return 0.0


def play():
    raw, bucket = os.environ.get("GOOGLE_PLAY_ANAHTAR", "").strip(), os.environ.get("GOOGLE_PLAY_KOVA", "").strip()
    if not (raw and bucket):
        return None
    key = json.loads(raw); bucket = bucket.replace("gs://", "").strip("/").split("/")[0]
    tok = google_token(key, ["https://www.googleapis.com/auth/devstorage.read_only", "https://www.googleapis.com/auth/playdeveloperreporting"])
    today = datetime.date.today(); months = [today.strftime("%Y%m"), (today.replace(day=1) - datetime.timedelta(days=1)).strftime("%Y%m")]
    days, ulke = {}, {}
    try:
        reports(tok, bucket, months, days, ulke)
    except Exception as e:     # the reports may be refused while the vitals are allowed (two different permissions)
        print("Google Play raporları alınamadı:", e)
        # which: no leave at all on the bucket, or only this month's file not written yet (Storage answers 403 for a missing file too)
        try:
            u = "https://storage.googleapis.com/storage/v1/b/%s/o?maxResults=20&fields=items(name)" % bucket
            with urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": "Bearer " + tok}), timeout=30) as r:
                names = [x["name"] for x in json.load(r).get("items", [])]
            print("Kova listelenebiliyor;", len(names), "dosya:", ", ".join(n.split("/")[-1] for n in names[:8]) or "(boş)")
        except urllib.error.HTTPError as e2:
            try: why = json.loads(e2.read().decode()).get("error", {}).get("message", "")
            except Exception: why = ""
            print("Kova listelenemedi: HTTP %d: %s" % (e2.code, why[:300]))
    return finish(tok, today, days, ulke)


def reports(tok, bucket, months, days, ulke):
    for m in months:
        rows = gcs_csv(tok, bucket, "stats/installs/installs_%s_%s_overview.csv" % (PKG, m))
        for r in rows:
            d = r.get("Date"); 
            if not d: continue
            days.setdefault(d, {}).update({"yukle": int(num(r.get("Daily User Installs"))), "kaldir": int(num(r.get("Daily User Uninstalls"))),
                "cyukle": int(num(r.get("Daily Device Installs"))), "ckaldir": int(num(r.get("Daily Device Uninstalls"))),
                "toplam": int(num(r.get("Total User Installs"))), "aktif": int(num(r.get("Active Device Installs")))})
        # the store listing: visitors and acquisitions (what Play Console shows as «Cihaz edinme»)
        try:
            ac = gcs_csv(tok, bucket, "acquisition/retained_installers/retained_installers_%s_%s_overview.csv" % (PKG, m))
        except RuntimeError as e:
            print("Edinme raporu:", e); ac = []
        if not ac and m == months[0]:
            # 6.03: the file was never there under this name (the acquisitions stayed empty): what the bucket holds instead
            try:
                names = []
                for pre in ("acquisition/", "stats/"):
                    u = "https://storage.googleapis.com/storage/v1/b/%s/o?prefix=%s&maxResults=1000&fields=items(name)" % (bucket, pre)
                    with urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": "Bearer " + tok}), timeout=30) as rr:
                        names += [x["name"] for x in json.load(rr).get("items", []) if m in x["name"] and "installs_" not in x["name"]]
                print("Edinme raporu bulunamadı; kovada bu ayın öbür raporları:", ", ".join(names[:40]) or "(yok)")
            except Exception as e:
                print("Edinme klasörü listelenemedi:", str(e)[:200])
        if ac:
            print("Edinme raporu sütunları:", ", ".join(list(ac[0].keys())[:20]))
        # the column names Google has used for the visitors and the acquisitions, older and newer
        pick = lambda r, *ks: next((r[k] for k in r if k and any(k.strip().lower() == x.lower() for x in ks)), None)
        for r in ac:
            d = r.get("Date")
            if d: days.setdefault(d, {}).update({"ziyaret": int(num(pick(r, "Store Listing Visitors", "Store listing visitors"))),
                                                 "edinme": int(num(pick(r, "Store Listing Acquisitions", "Store listing acquisitions", "Installers", "Store listing installers")))})
        for r in gcs_csv(tok, bucket, "stats/ratings/ratings_%s_%s_overview.csv" % (PKG, m)):
            d = r.get("Date")
            if d: days.setdefault(d, {}).update({"puan": round(num(r.get("Daily Average Rating")), 2), "puant": round(num(r.get("Total Average Rating")), 2)})
        for r in gcs_csv(tok, bucket, "stats/installs/installs_%s_%s_country.csv" % (PKG, m)):
            d, cc = r.get("Date"), (r.get("Country") or "").upper()
            if d and len(cc) == 2:
                ulke[(d, cc)] = {"gun": d, "cc": cc, "yukle": int(num(r.get("Daily User Installs"))), "aktif": int(num(r.get("Active Device Installs")))}



def finish(tok, today, days, ulke):
    out = {"gun": [dict(gun=d, **v) for d, v in sorted(days.items())][-62:], "ulke": sorted(ulke.values(), key=lambda x: x["gun"])[-1500:], "vital": []}
    # Android vitals (the Play Developer Reporting API): the crash and ANR rates of the last weeks, where Google has enough users for them
    try:
        end = today - datetime.timedelta(days=2); start = end - datetime.timedelta(days=27)
        ymd = lambda x: {"year": x.year, "month": x.month, "day": x.day}
        vit = {}
        for metric_set, metrics in (("crashRateMetricSet", ["crashRate", "userPerceivedCrashRate", "distinctUsers"]), ("anrRateMetricSet", ["anrRate", "userPerceivedAnrRate"])):
            body = {"timelineSpec": {"aggregationPeriod": "DAILY", "startTime": dict(ymd(start), timeZone={"id": "America/Los_Angeles"}), "endTime": dict(ymd(end), timeZone={"id": "America/Los_Angeles"})}, "metrics": metrics}
            req = urllib.request.Request("https://playdeveloperreporting.googleapis.com/v1beta1/apps/%s/%s:query" % (PKG, metric_set), data=json.dumps(body).encode(),
                                         headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                for row in json.load(r).get("rows", []):
                    st = row["startTime"]; d = "%04d-%02d-%02d" % (st["year"], st["month"], st["day"])
                    for mv in row.get("metrics", []):
                        v = mv.get("decimalValue", {}).get("value")
                        if v is not None: vit.setdefault(d, {})[mv["metric"]] = float(v)
        out["vital"] = [{"gun": d, "cokme": v.get("crashRate"), "pcokme": v.get("userPerceivedCrashRate"), "anr": v.get("anrRate"), "panr": v.get("userPerceivedAnrRate"), "kisi": int(v.get("distinctUsers") or 0)} for d, v in sorted(vit.items())]
        out["bellek"] = bellek(tok, body["timelineSpec"])
    except urllib.error.HTTPError as e:
        try: why = json.loads(e.read().decode()).get("error", {}).get("message", "")
        except Exception: why = ""
        print("Android vitals alınamadı: HTTP %d: %s" % (e.code, why[:400]))
    except Exception as e:
        print("Android vitals alınamadı:", e)
    return out


def bellek(tok, spec):
    """Google Play's memory requirement (from 15 February 2027): the daily P90 of anonymous RSS + swap and of bitmap
    memory, by the app's state (foreground, background …), and the low-memory-kill rate. Reported on Android 16+ only,
    and only where Google has enough users; days without data are simply missing."""
    res = {"gun": {}, "lmk": {}}
    def q(metric_set, metrics, dims):
        body = {"timelineSpec": spec, "metrics": metrics, "dimensions": dims}
        req = urllib.request.Request("https://playdeveloperreporting.googleapis.com/v1beta1/apps/%s/%s:query" % (PKG, metric_set), data=json.dumps(body).encode(),
                                     headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r: return json.load(r).get("rows", [])
    def gun(row): st = row["startTime"]; return "%04d-%02d-%02d" % (st["year"], st["month"], st["day"])
    def val(row):
        return {mv["metric"]: float(mv.get("decimalValue", {}).get("value")) for mv in row.get("metrics", []) if mv.get("decimalValue", {}).get("value") is not None}
    def dim(row, k):
        for dv in row.get("dimensions", []):
            if dv.get("dimension") == k: return dv.get("stringValue") or str(dv.get("int64Value") or "")
        return ""
    for metric_set, metric, i in (("anonRssAndSwapMemoryUsageMetricSet", "anonRssAndSwapMemoryUsageP90", 0), ("bitmapMemoryUsageMetricSet", "bitmapMemoryUsageP90", 1)):
        try:
            rows = q(metric_set, [metric, "distinctUsers"], ["appState"])
            if rows and i == 0: print("Bellek örneği:", json.dumps(rows[-1])[:400])
            for row in rows:
                v, st = val(row), (dim(row, "appState") or "?")[:24]
                if metric not in v: continue
                slot = res["gun"].setdefault(gun(row), {}).setdefault(st, [None, None, 0])
                slot[i] = v[metric]; slot[2] = max(slot[2], int(v.get("distinctUsers") or 0))
        except urllib.error.HTTPError as e:
            print("Play bellek ölçümü alınamadı (%s): HTTP %d %s" % (metric_set, e.code, e.read().decode()[:300]))
        except Exception as e:
            print("Play bellek ölçümü alınamadı (%s): %s" % (metric_set, e))
    try:
        for row in q("lmkRateMetricSet", ["userPerceivedLmkRate", "distinctUsers"], []):
            v = val(row)
            if "userPerceivedLmkRate" in v: res["lmk"][gun(row)] = v["userPerceivedLmkRate"]
    except Exception as e:
        print("Play LMK oranı alınamadı:", e)
    print("Play bellek:", len(res["gun"]), "gün,", len(res["lmk"]), "LMK günü")
    return res


def msstore():
    """Microsoft Store: Partner Center's analytics (araclar/msstore.py): daily acquisitions (by country), failure hits,
    the day's ratings, and the reviews (no names). None while the keys are not set or the analytics is not open yet."""
    if not os.environ.get("MSSTORE_SECRET"):
        return None, []
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import msstore as M
    try:
        tok = M.token(stat=True)
        end = datetime.date.today(); start = end - datetime.timedelta(days=90)
        q = "applicationId=%s&startDate=%s&endDate=%s" % (M.APP, start, end)
        def get(path, extra=""):   # one part failing (a limit, a report not open) leaves the others
            time.sleep(2)
            try:
                r = M.call(tok, "GET", "/analytics/%s?%s%s" % (path, q, extra), ok404=True)
            except SystemExit as e:
                print("Microsoft Store (%s):" % path, str(e)[:200]); return []
            return (r or {}).get("Value", [])
        gun, ulke = {}, {}
        for r in get("appacquisitions", "&aggregationLevel=day&groupby=date,market&top=10000"):
            d = (r.get("date") or "")[:10]; cc = (r.get("market") or "").upper(); n = int(r.get("acquisitionQuantity") or 0)
            if not d: continue
            gun.setdefault(d, {})["edinme"] = gun.get(d, {}).get("edinme", 0) + n
            if len(cc) == 2: ulke[(d, cc)] = ulke.get((d, cc), 0) + n
        for r in get("failurehits", "&aggregationLevel=day&top=10000"):
            d = (r.get("date") or "")[:10]
            if d: gun.setdefault(d, {})["hata"] = gun.get(d, {}).get("hata", 0) + int(r.get("eventCount") or 0)
        for r in get("ratings", "&aggregationLevel=day&top=10000"):
            d = (r.get("date") or "")[:10]
            st = [int(r.get(k) or 0) for k in ("oneStar", "twoStars", "threeStars", "fourStars", "fiveStars")]
            n = sum(st)
            if d and n:
                g = gun.setdefault(d, {}); pn = g.get("puann", 0); pp = g.get("puan", 0)
                g["puan"] = round((pp * pn + sum((i + 1) * c for i, c in enumerate(st))) / (pn + n), 2); g["puann"] = pn + n
        yor = []
        for r in get("reviews", "&top=500"):
            rid = str(r.get("reviewId") or r.get("id") or "")
            if not rid: continue
            try: ts = int(datetime.datetime.fromisoformat((r.get("date") or "")[:19]).replace(tzinfo=datetime.timezone.utc).timestamp())
            except ValueError: continue
            yor.append({"id": "ms:" + rid[:100], "ts": ts, "puan": int(r["rating"]) if r.get("rating") else None, "baslik": r.get("reviewTitle") or "",
                        "metin": r.get("reviewText") or "", "dil": "", "ulke": (r.get("market") or "")[:2].upper(), "surum": (r.get("packageVersion") or "")[:20]})
        out = {"gun": [dict(gun=d, **v) for d, v in sorted(gun.items())], "ulke": [{"gun": d, "cc": cc, "edinme": n} for (d, cc), n in sorted(ulke.items())]}
        return (out if out["gun"] or out["ulke"] else None), yor
    except SystemExit as e:     # msstore.py stops with a message (the analytics not open yet, a key gone): the rest goes on
        print("Microsoft Store analizi alınamadı:", e); return None, []


# ---- each store's newest version and its state, for the panel's «Mağazalar» card: a store that does not answer is
# left out (its keys not set, a permission missing); only versions and states, nothing about anyone ----
def durum(rels):
    out = {}
    r = next((x for x in rels if not x.get("draft") and not x.get("prerelease")), None)
    if r:
        out["github"] = {"surum": r["tag_name"].lstrip("v"), "durum": "yayinda", "ts": r.get("published_at") or ""}
    kid, iss, p8 = (os.environ.get(k, "").strip() for k in ("APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID", "APPLE_API_KEY_P8"))
    if kid and iss and p8:
        try:
            tok = apple_jwt(kid, iss, p8)
            def ag(u):
                with urllib.request.urlopen(urllib.request.Request("https://api.appstoreconnect.apple.com" + u, headers={"Authorization": "Bearer " + tok}), timeout=60) as r:
                    return json.load(r)
            vr = ag("/v1/apps/%s/appStoreVersions?filter[platform]=IOS&limit=5&fields[appStoreVersions]=versionString,appStoreState,appVersionState,createdDate,appStoreVersionPhasedRelease"
                    "&include=appStoreVersionPhasedRelease&fields[appStoreVersionPhasedReleases]=phasedReleaseState,currentDayNumber,startDate" % APP_ID)
            vs = vr.get("data", [])
            vs.sort(key=lambda v: v["attributes"].get("createdDate") or "", reverse=True)
            ph = {x["id"]: x.get("attributes") or {} for x in vr.get("included") or [] if x.get("type") == "appStoreVersionPhasedReleases"}
            def sv(v):
                o = {"surum": v["attributes"].get("versionString"), "durum": v["attributes"].get("appStoreState") or v["attributes"].get("appVersionState")}
                pid = (((v.get("relationships") or {}).get("appStoreVersionPhasedRelease") or {}).get("data") or {}).get("id")
                if pid and pid in ph: o["kademe"] = ph[pid].get("phasedReleaseState"); o["gun"] = ph[pid].get("currentDayNumber")
                return o
            a = {"surumler": [sv(v) for v in vs[:3]]}
            bs = ag("/v1/builds?filter[app]=%s&sort=-uploadedDate&limit=1&fields[builds]=version,processingState,uploadedDate&include=preReleaseVersion&fields[preReleaseVersions]=version" % APP_ID)
            if bs.get("data"):
                b0 = bs["data"][0]["attributes"]; pv = (bs.get("included") or [{}])[0].get("attributes", {}).get("version", "")
                a["yapi"] = {"surum": pv, "no": b0.get("version"), "durum": b0.get("processingState"), "ts": b0.get("uploadedDate") or ""}
            out["appstore"] = a
        except Exception as e:
            print("App Store durumu alınamadı:", str(e)[:200])
    raw = os.environ.get("GOOGLE_PLAY_ANAHTAR", "").strip()
    if raw:
        try:
            tok = google_token(json.loads(raw), ["https://www.googleapis.com/auth/androidpublisher"])
            base = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/%s/edits" % PKG
            def gc(method, u, body=None):
                req = urllib.request.Request(u, method=method, data=None if body is None else json.dumps(body).encode(), headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    t = r.read(); return json.loads(t) if t else {}
            eid = gc("POST", base, {})["id"]
            try:
                tr = gc("GET", "%s/%s/tracks" % (base, eid)).get("tracks", [])
            finally:
                try: gc("DELETE", "%s/%s" % (base, eid))
                except Exception: pass
            p = {}
            for t in tr:
                if t.get("track") not in ("production", "beta", "alpha", "internal"): continue
                p[t["track"]] = [{"surum": x.get("name") or "", "kod": max(map(int, x.get("versionCodes") or [0])), "durum": x.get("status"), "oran": x.get("userFraction")} for x in (t.get("releases") or [])][:3]
            out["play"] = p
        except urllib.error.HTTPError as e:
            print("Google Play durumu alınamadı: HTTP", e.code)
        except Exception as e:
            print("Google Play durumu alınamadı:", str(e)[:200])
    if os.environ.get("MSSTORE_SECRET"):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import msstore as M
        try:
            tok = M.token()
            ap = M.call(tok, "GET", "/applications/%s" % M.APP, ok404=True) or {}
            m = {}
            for k, ad in (("lastPublishedApplicationSubmission", "yayinda"), ("pendingApplicationSubmission", "bekleyen")):
                sid = (ap.get(k) or {}).get("id")
                if not sid: continue
                time.sleep(2)
                sb = M.call(tok, "GET", "/applications/%s/submissions/%s" % (M.APP, sid), ok404=True) or {}
                pk = [x.get("version") or "" for x in (sb.get("applicationPackages") or []) if x.get("fileStatus") != "PendingDelete"]
                surum = max(pk, key=lambda v: [int(n) if n.isdigit() else 0 for n in v.split(".")]) if pk else ""
                m[ad] = {"surum": ".".join(surum.split(".")[:2]), "durum": sb.get("status") or "", "id": sid[-6:]}
            out["msstore"] = m
        except SystemExit as e:
            print("Microsoft Store durumu alınamadı:", str(e)[:200])
        except Exception as e:
            print("Microsoft Store durumu alınamadı:", str(e)[:200])
    out["ts"] = int(time.time())
    return out


# ---- GitHub Sponsors: the support coming in (fehimdaduk2's own read-only key, SPONSORS_TOKEN: a classic token with
# read:user only); amounts, kinds and dates; a sponsor's name only when they chose to be shown publicly ----
def sponsors():
    tok = os.environ.get("SPONSORS_TOKEN", "").strip()
    if not tok:
        return None
    def gq(q):
        req = urllib.request.Request("https://api.github.com/graphql", data=json.dumps({"query": q}).encode(), method="POST",
                                     headers={"Authorization": "bearer " + tok, "Content-Type": "application/json", "User-Agent": "tefsir-sayim"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    ent = "sponsorEntity { ... on User { login } }"   # an organization's name would need read:org; left out
    full = """{ viewer { monthlyEstimatedSponsorsIncomeInCents estimatedNextSponsorsPayoutInCents
      sponsorshipsAsMaintainer(first: 100, includePrivate: true, activeOnly: false) { totalCount nodes { createdAt isActive isOneTimePayment privacyLevel
        tier { monthlyPriceInCents isOneTime isCustomAmount } %s } }
      sponsorsActivities(first: 100, period: ALL, includePrivate: true) { nodes { action timestamp currentPrivacyLevel
        sponsorsTier { monthlyPriceInCents isOneTime } sponsor { ... on User { login } } } } } }""" % ent
    small = """{ viewer { monthlyEstimatedSponsorsIncomeInCents
      sponsorshipsAsMaintainer(first: 100, includePrivate: true) { totalCount nodes { createdAt isOneTimePayment privacyLevel tier { monthlyPriceInCents isOneTime } %s } } } }""" % ent
    d = gq(full)
    if d.get("errors"):
        print("Sponsors: ayrıntılı sorgu olmadı, sade sorgu:", "; ".join(e.get("message", "")[:120] for e in d["errors"])[:400])
        d = gq(small)
        if d.get("errors"):
            print("Sponsors okunamadı:", "; ".join(e.get("message", "")[:120] for e in d["errors"])[:400]); return None
    v = (d.get("data") or {}).get("viewer") or {}
    name = lambda x, pub: ((x or {}).get("login") or "") if pub else ""
    sp = v.get("sponsorshipsAsMaintainer") or {}
    liste = [{"ts": n.get("createdAt") or "", "tutar": ((n.get("tier") or {}).get("monthlyPriceInCents") or 0) / 100,
              "tek": bool(n.get("isOneTimePayment") or (n.get("tier") or {}).get("isOneTime")), "aktif": n.get("isActive", True),
              "ad": name(n.get("sponsorEntity"), n.get("privacyLevel") == "PUBLIC")} for n in (sp.get("nodes") or [])]
    olay = [{"ts": n.get("timestamp") or "", "tur": n.get("action") or "", "tutar": ((n.get("sponsorsTier") or {}).get("monthlyPriceInCents") or 0) / 100,
             "tek": bool((n.get("sponsorsTier") or {}).get("isOneTime")), "ad": name(n.get("sponsor"), n.get("currentPrivacyLevel") == "PUBLIC")}
            for n in ((v.get("sponsorsActivities") or {}).get("nodes") or [])]
    out = {"aylik": (v.get("monthlyEstimatedSponsorsIncomeInCents") or 0) / 100, "sonraki": (v.get("estimatedNextSponsorsPayoutInCents") or 0) / 100,
           "toplam": sp.get("totalCount") or 0, "liste": liste, "olay": olay, "ts": int(time.time())}
    print("Sponsors:", out["toplam"], "destek kaydı,", len(olay), "hareket")
    return out


# ---- the replies written in the panel to the stores' reviews: taken from the counter, sent to each store ----
def oidc():
    return get(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=tefsir-sayac", os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"])["value"]


def cevap_gonder():
    try:
        req = urllib.request.Request(SAYAC.replace("/indirme", "/cevaplar"), headers={"Authorization": "Bearer " + oidc(), "User-Agent": "tefsir-sayim"})
        with urllib.request.urlopen(req, timeout=30) as r:
            bek = json.load(r)
    except Exception as e:
        print("Cevap kuyruğu okunamadı:", str(e)[:150]); return []
    if not bek: return []
    out = []
    def hata(e):
        if isinstance(e, urllib.error.HTTPError):
            try: b = e.read().decode(errors="replace")
            except Exception: b = ""
            return ("HTTP %d %s" % (e.code, b))[:300]
        return str(e)[:300]
    gtok = atok = mtok = None
    for c in bek:
        kay, rid = c["id"].split(":", 1); txt = c["metin"]
        try:
            if kay == "play":
                if gtok is None: gtok = google_token(json.loads(os.environ["GOOGLE_PLAY_ANAHTAR"]), ["https://www.googleapis.com/auth/androidpublisher"])
                u = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/%s/reviews/%s:reply" % (PKG, urllib.parse.quote(rid, safe=""))
                urllib.request.urlopen(urllib.request.Request(u, data=json.dumps({"replyText": txt[:350]}).encode(), method="POST", headers={"Authorization": "Bearer " + gtok, "Content-Type": "application/json"}), timeout=60).read()
            elif kay == "app":
                if atok is None: atok = apple_jwt(*(os.environ[k].strip() for k in ("APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID", "APPLE_API_KEY_P8")))
                body = {"data": {"type": "customerReviewResponses", "attributes": {"responseBody": txt[:5970]}, "relationships": {"review": {"data": {"type": "customerReviews", "id": rid}}}}}
                urllib.request.urlopen(urllib.request.Request("https://api.appstoreconnect.apple.com/v1/customerReviewResponses", data=json.dumps(body).encode(), method="POST",
                                                              headers={"Authorization": "Bearer " + atok, "Content-Type": "application/json"}), timeout=60).read()
            elif kay == "ms":
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                import msstore as M
                if mtok is None: mtok = M.token(stat=True)
                r = M.call(mtok, "POST", "https://manage.devcenter.microsoft.com/v1.0/my/reviews/responses",
                           {"Responses": [{"ApplicationId": M.APP, "ReviewId": rid, "ResponseText": txt[:1000], "SupportEmail": "tefsirhadiskutuphanesi@gmail.com", "IsPublic": True}]}) or {}
                res = (r.get("Result") or [{}])[0]
                if res.get("Successful") is False: raise RuntimeError(res.get("FailureReason") or "Microsoft kabul etmedi")
            else:
                continue
            out.append({"id": c["id"], "ok": True})
        except SystemExit as e:
            out.append({"id": c["id"], "ok": False, "hata": str(e)[:300]})
        except Exception as e:
            out.append({"id": c["id"], "ok": False, "hata": hata(e)})
    print("Yorum cevabı:", sum(1 for x in out if x["ok"]), "gönderildi,", sum(1 for x in out if not x["ok"]), "olmadı")
    return out


# ---- Google Play's staged rollout, from the panel: widen the share, open to all, halt, go on ----
def play_islem():
    try:
        req = urllib.request.Request(SAYAC.replace("/indirme", "/playislem"), headers={"Authorization": "Bearer " + oidc(), "User-Agent": "tefsir-sayim"})
        with urllib.request.urlopen(req, timeout=30) as r:
            o = json.load(r)
    except Exception as e:
        print("Play komutu okunamadı:", str(e)[:150]); return None
    if not o: return None
    try:
        tok = google_token(json.loads(os.environ["GOOGLE_PLAY_ANAHTAR"]), ["https://www.googleapis.com/auth/androidpublisher"])
        base = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/%s/edits" % PKG
        def gc(method, u, body=None):
            req = urllib.request.Request(u, method=method, data=None if body is None else json.dumps(body).encode(), headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                t = r.read(); return json.loads(t) if t else {}
        eid = gc("POST", base, {})["id"]
        tr = gc("GET", "%s/%s/tracks/production" % (base, eid))
        rels = tr.get("releases") or []
        kod = str(o.get("kod") or "")
        x = next((r for r in rels if kod in (r.get("versionCodes") or [])), None) or next((r for r in rels if r.get("status") in ("inProgress", "halted")), None)
        if not x: raise RuntimeError("üretimde kademeli bir sürüm yok")
        islem = o.get("islem")
        if islem == "oran":
            f = float(o.get("oran") or 0)
            if not 0 < f < 1: raise RuntimeError("oran geçersiz")
            x["status"] = "inProgress"; x["userFraction"] = round(f, 3)
        elif islem == "tamam":
            x["status"] = "completed"; x.pop("userFraction", None)
        elif islem == "durdur":
            x["status"] = "halted"
        elif islem == "devam":
            x["status"] = "inProgress"
        else:
            raise RuntimeError("bilinmeyen komut")
        gc("PUT", "%s/%s/tracks/production" % (base, eid), {"track": "production", "releases": rels})
        gc("POST", "%s/%s:commit" % (base, eid))
        print("Play komutu uygulandı:", islem); return {"ok": True}
    except urllib.error.HTTPError as e:
        try: why = json.loads(e.read().decode()).get("error", {}).get("message", "")
        except Exception: why = ""
        print("Play komutu olmadı: HTTP", e.code); return {"ok": False, "hata": ("HTTP %d %s" % (e.code, why))[:300]}
    except Exception as e:
        print("Play komutu olmadı:", str(e)[:150]); return {"ok": False, "hata": str(e)[:300]}


# ---- the App Store: the phased release command from the panel (pause, resume, open to all), like Google Play's ----
def app_islem():
    try:
        req = urllib.request.Request(SAYAC.replace("/indirme", "/appislem"), headers={"Authorization": "Bearer " + oidc(), "User-Agent": "tefsir-sayim"})
        with urllib.request.urlopen(req, timeout=30) as r:
            o = json.load(r)
    except Exception as e:
        print("App Store komutu okunamadı:", str(e)[:150]); return None
    if not o: return None
    try:
        tok = apple_jwt(*(os.environ[k].strip() for k in ("APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID", "APPLE_API_KEY_P8")))
        def ac(method, u, body=None):
            req = urllib.request.Request("https://api.appstoreconnect.apple.com" + u, method=method, data=None if body is None else json.dumps(body).encode(),
                                         headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                t = r.read(); return json.loads(t) if t else {}
        st = {"duraklat": "PAUSED", "devam": "ACTIVE", "tamam": "COMPLETE"}.get(o.get("islem"))
        if not st: raise RuntimeError("bilinmeyen komut")
        vs = ac("GET", "/v1/apps/%s/appStoreVersions?filter[platform]=IOS&filter[versionString]=%s" % (APP_ID, urllib.parse.quote(str(o.get("surum") or "")))).get("data", [])
        if not vs: raise RuntimeError("sürüm bulunamadı")
        pr = ac("GET", "/v1/appStoreVersions/%s/appStoreVersionPhasedRelease" % vs[0]["id"]).get("data")
        if not pr: raise RuntimeError("bu sürümde kademeli yayın yok")
        ac("PATCH", "/v1/appStoreVersionPhasedReleases/%s" % pr["id"], {"data": {"type": "appStoreVersionPhasedReleases", "id": pr["id"], "attributes": {"phasedReleaseState": st}}})
        print("App Store komutu uygulandı:", o.get("islem")); return {"ok": True}
    except urllib.error.HTTPError as e:
        try: why = json.loads(e.read().decode()).get("errors", [{}])[0].get("detail", "")
        except Exception: why = ""
        print("App Store komutu olmadı: HTTP", e.code); return {"ok": False, "hata": ("HTTP %d %s" % (e.code, why))[:300]}
    except Exception as e:
        print("App Store komutu olmadı:", str(e)[:150]); return {"ok": False, "hata": str(e)[:300]}


# ---- the App Store page's numbers (Apple's analytics reports): how often the app was shown and its page opened, the
# first downloads, by day and by where people came from. Apple makes the reports once a day: read once a day (05 UTC)
# or when asked (ANALIZ=1). The first time, the report request is made; the numbers come a day or two later ----
def app_analiz():
    if not (time.gmtime().tm_hour == 5 or os.environ.get("ANALIZ") == "1"): return None
    tok = apple_jwt(*(os.environ[k].strip() for k in ("APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID", "APPLE_API_KEY_P8")))
    def ac(u, method="GET", body=None):
        req = urllib.request.Request(u if u.startswith("http") else "https://api.appstoreconnect.apple.com" + u, method=method, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            t = r.read(); return json.loads(t) if t else {}
    reqs = [x for x in ac("/v1/apps/%s/analyticsReportRequests" % APP_ID).get("data", []) if x["attributes"].get("accessType") == "ONGOING" and not x["attributes"].get("stoppedDueToInactivity")]
    if not reqs:
        ac("/v1/analyticsReportRequests", "POST", {"data": {"type": "analyticsReportRequests", "attributes": {"accessType": "ONGOING"}, "relationships": {"app": {"data": {"type": "apps", "id": APP_ID}}}}})
        print("App Store analiz raporu istendi; sayılar bir iki gün sonra gelir"); return None
    reps = ac("/v1/analyticsReportRequests/%s/reports?limit=200" % reqs[0]["id"]).get("data", [])
    want = {"App Store Discovery and Engagement Standard": "kesif", "App Downloads Standard": "indirme"}
    gun, kaynak, ulke = {}, {}, {}
    for rp in reps:
        k = want.get(rp["attributes"].get("name"))
        if not k: continue
        ins = ac("/v1/analyticsReports/%s/instances?filter[granularity]=DAILY&limit=40" % rp["id"]).get("data", [])
        ins.sort(key=lambda x: x["attributes"].get("processingDate") or "")
        for i in ins[-35:]:
            for sg in ac("/v1/analyticsReportInstances/%s/segments" % i["id"]).get("data", []):
                raw = urllib.request.urlopen(sg["attributes"]["url"], timeout=90).read()
                try: raw = gzip.decompress(raw)
                except Exception: pass
                lines = raw.decode("utf-8", "replace").splitlines()
                if not lines: continue
                d = "\t" if "\t" in lines[0] else ","
                rows = list(csv.reader(lines, delimiter=d)); head = [h.strip() for h in rows[0]]
                ix = {h: n for n, h in enumerate(head)}
                for c in rows[1:]:
                    if len(c) != len(head): continue
                    g = c[ix["Date"]][:10] if "Date" in ix else ""
                    try: n = int(float(c[ix["Counts"]])) if "Counts" in ix else 0
                    except ValueError: n = 0
                    src = c[ix["Source Type"]] if "Source Type" in ix else ""
                    G = gun.setdefault(g, [0, 0, 0]); S = kaynak.setdefault(src or "?", [0, 0, 0])
                    if k == "kesif":
                        ev = c[ix["Event"]] if "Event" in ix else ""
                        j = 0 if ev == "Impression" else 1 if ev == "Page view" else -1
                        if j >= 0: G[j] += n; S[j] += n
                    else:
                        dt = c[ix["Download Type"]] if "Download Type" in ix else ""
                        if dt in ("First-time download", "Redownload"):
                            G[2] += n; S[2] += n
                            if "Territory" in ix: ulke[c[ix["Territory"]]] = ulke.get(c[ix["Territory"]], 0) + n
    if not gun: print("App Store analiz: henüz sayı yok"); return None
    gun = dict(sorted(gun.items())[-35:])
    print("App Store analiz:", len(gun), "gün,", len(kaynak), "kaynak")
    return {"gun": gun, "kaynak": kaynak, "ulke": dict(sorted(ulke.items(), key=lambda x: -x[1])[:15])}


# ---- TestFlight: what the testers sent from the app (a note with a screenshot, or a crash with their words): to the
# panel's inbox ----
def testflight():
    tok = apple_jwt(*(os.environ[k].strip() for k in ("APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID", "APPLE_API_KEY_P8")))
    out = []
    for tur, path in (("ekran", "betaFeedbackScreenshotSubmissions"), ("cokme", "betaFeedbackCrashSubmissions")):
        try:
            req = urllib.request.Request("https://api.appstoreconnect.apple.com/v1/apps/%s/%s?limit=20&sort=-createdDate" % (APP_ID, path), headers={"Authorization": "Bearer " + tok})
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.load(r).get("data", [])
        except urllib.error.HTTPError as e:
            print("TestFlight", tur, "okunamadı: HTTP", e.code); continue
        for x in d:
            a = x.get("attributes") or {}
            out.append({"id": x["id"][:64], "tur": tur, "ts": a.get("createdDate") or "", "m": (a.get("comment") or "")[:1500], "cihaz": a.get("deviceModel") or "",
                        "os": a.get("osVersion") or "", "eposta": a.get("email") or "", "foto": [s.get("url") for s in (a.get("screenshots") or []) if s.get("url")][:3]})
    return out


# ---- Apple's dates (panel › Son tarihler): the signing certificates and provisioning profiles run out each year; an
# iOS build cannot be signed once they have ----
def apple_tarih():
    kid, iss, p8 = (os.environ.get(k, "").strip() for k in ("APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID", "APPLE_API_KEY_P8"))
    if not (kid and iss and p8): return None
    tok, out = apple_jwt(kid, iss, p8), []
    try:
        for path, tur in (("/v1/certificates?limit=50&fields[certificates]=displayName,name,certificateType,expirationDate", "sertifika"),
                          ("/v1/profiles?limit=50&fields[profiles]=name,profileType,profileState,expirationDate", "profil")):
            with urllib.request.urlopen(urllib.request.Request("https://api.appstoreconnect.apple.com" + path, headers={"Authorization": "Bearer " + tok}), timeout=60) as r:
                for x in json.load(r).get("data", []):
                    a = x.get("attributes") or {}
                    if not a.get("expirationDate"): continue
                    if tur == "profil" and a.get("profileState") not in (None, "ACTIVE"): continue
                    out.append({"tur": tur, "ad": (a.get("displayName") or a.get("name") or "")[:60], "cesit": (a.get("certificateType") or a.get("profileType") or "")[:30], "bitis": a["expirationDate"][:10]})
    except Exception as e:
        print("Apple tarihleri alınamadı:", str(e)[:200]); return None
    return out


def main():
    rels, page = [], 1
    while True:
        b = get(API % page, os.environ.get("GITHUB_TOKEN")); rels += b
        if len(b) < 100: break
        page += 1
    rows = {}
    for r in rels:
        main_ = [(kind(a["name"]), a["download_count"]) for a in r["assets"] if kind(a["name"])]
        floor = min((n for _, n in main_), default=0)
        for k, n in main_:
            rows[(k, r["tag_name"])] = rows.get((k, r["tag_name"]), 0) + n - floor
        for a in r["assets"]:
            if a["name"].lower().startswith("guncelleme-"):
                k = kind(a["name"][len("Guncelleme-"):])
                if k: rows[("g-" + k, r["tag_name"])] = rows.get(("g-" + k, r["tag_name"]), 0) + a["download_count"]
    data = [{"tur": k, "surum": v, "sayi": n} for (k, v), n in rows.items()]
    E = lambda *k: all(os.environ.get(x, "").strip() for x in k)
    AP = ("APPLE_API_KEY_ID", "APPLE_API_ISSUER_ID", "APPLE_API_KEY_P8")
    denenen = ["github", "sayac"] + (["apple_durum", "apple_yorum", "testflight", "apple_tarih"] if E(*AP) else []) + (["apple_satis"] if E(*AP, "APPLE_VENDOR_NUMBER") else []) \
        + (["apple_analiz"] if E(*AP) and (time.gmtime().tm_hour == 5 or os.environ.get("ANALIZ") == "1") else []) \
        + (["play_durum", "play_yorum"] if E("GOOGLE_PLAY_ANAHTAR") else []) + (["play_rapor", "play_vitals"] if E("GOOGLE_PLAY_ANAHTAR", "GOOGLE_PLAY_KOVA") else []) \
        + (["ms_durum"] if E("MSSTORE_SECRET") else []) + (["ms_analiz"] if E("MSSTORE_SECRET") else []) + (["sponsor"] if E("SPONSORS_TOKEN") else [])
    try:
        app = appstore()
    except Exception as e:      # the GitHub counts go on even if Apple does not answer
        print("App Store atlandı:", e); app = []
    try:
        gp = play()
    except Exception as e:
        print("Google Play atlandı:", e); gp = None
    try:
        yor = reviews()
    except Exception as e:
        print("Yorumlar atlandı:", e); yor = []
    try:
        ms, msy = msstore()
    except Exception as e:
        print("Microsoft Store atlandı:", e); ms, msy = None, []
    yor = yor + msy
    if ms: print("Microsoft Store:", len(ms["gun"]), "gün,", len(ms["ulke"]), "ülke satırı,", len(msy), "yorum")
    print("Mağaza yorumu:", len(yor))
    if gp: print("Google Play:", len(gp["gun"]), "gün,", len(gp["ulke"]), "ülke satırı,", len(gp["vital"]), "vitals günü")
    if gp and not (gp["gun"] or gp["ulke"] or gp["vital"]): gp = None
    pi = play_islem()   # before the stores' states are read, so the card shows the outcome
    ai = app_islem() if os.environ.get("APPLE_API_KEY_P8") else None
    try:
        aan = app_analiz() if os.environ.get("APPLE_API_KEY_P8") else None
    except urllib.error.HTTPError as e:
        print("App Store analiz atlandı: HTTP", e.code); aan = None
    except Exception as e:
        print("App Store analiz atlandı:", str(e)[:200]); aan = None
    try:
        tfg = testflight() if os.environ.get("APPLE_API_KEY_P8") else []
    except Exception as e:
        print("TestFlight atlandı:", str(e)[:200]); tfg = []
    try:
        dr = durum(rels)
        print("Mağaza durumu:", ", ".join(k for k in dr if k != "ts"))
    except Exception as e:
        print("Mağaza durumu atlandı:", e); dr = None
    try:
        spn = sponsors()
    except Exception as e:
        print("Sponsors atlandı:", str(e)[:200]); spn = None
    cs = cevap_gonder()
    try:
        atr = apple_tarih() if time.gmtime().tm_hour % 6 == 5 or os.environ.get("ANALIZ") == "1" else None
    except Exception as e:
        print("Apple tarihleri alınamadı:", str(e)[:200]); atr = None
    if "apple_tarih" in denenen and atr is None and "apple_tarih" not in SAG: denenen.remove("apple_tarih")   # read every six hours only
    payload = {"github": data, "appstore": app}
    payload["baglanti"] = {ad: SAG.get(ad, "") for ad in denenen}
    if atr is not None: payload["appleTarih"] = atr
    if cs: payload["cevapSonuc"] = cs
    if pi: payload["playSonuc"] = pi
    if ai: payload["appSonuc"] = ai
    if aan: payload["appAnaliz"] = aan
    if tfg: payload["tfGeri"] = tfg
    if dr: payload["durum"] = dr
    if spn: payload["sponsor"] = spn
    if gp: payload["play"] = gp
    if ms: payload["msstore"] = ms
    if yor: payload["yorum"] = yor
    # GitHub's signed identity token for this job
    t = oidc()
    req = urllib.request.Request(SAYAC, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + t, "User-Agent": "tefsir-sayim"})
    with urllib.request.urlopen(req, timeout=30) as r:
        print(r.status, r.read().decode()[:200])


if __name__ == "__main__":
    main()
