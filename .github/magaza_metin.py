#!/usr/bin/env python3
"""Mağaza metinleri (panel › İndirmeler › Mağaza metinleri; .github/workflows/magaza-metin.yml).
oku: üç mağazanın şu anki metinlerini (Türkçe, İngilizce, Arapça) okur ve panele gönderir.
yaz: panelde onaylanan metinleri uygular — Google Play hemen; App Store'da tanıtım metni (promotional text) hemen, ad,
alt başlık, açıklama ve anahtar kelimeler düzenlenebilir bir sürüm varsa ona, yoksa bir sonraki sürümle (appstore.py);
Microsoft Store bir sonraki sürümle (araclar/msstore.py). Sonra yeniden okur.
Metinler sayaçtan GitHub'ın bu iş için imzaladığı kimlik belgesiyle alınır ve oraya gönderilir; anahtar saklanmaz.
Kullanım: magaza_metin.py oku | yaz"""
import json, os, sys, time, urllib.error, urllib.request

H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(H)
sys.path.insert(0, os.path.join(R, "araclar")); sys.path.insert(0, H)
import sayim  # google_token, oidc, PKG, APP_ID

SAYAC = "https://tefsir-sayac.tefsirkutuphanesi.workers.dev/magazametin"
DILLER = ("tr", "en", "ar")
dil = lambda c: str(c).replace("_", "-").split("-")[0].lower()


def sayac(method, body=None):
    req = urllib.request.Request(SAYAC, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + sayim.oidc(), "Content-Type": "application/json", "User-Agent": "tefsir-magaza"})
    with urllib.request.urlopen(req, timeout=30) as r:
        t = r.read()
    try: return json.loads(t) if t else {}
    except ValueError: return {"cevap": t.decode(errors="replace")[:100]}   # «ok» after a POST


# ---- Google Play: the listing of each language (title 30, short 80, full description 4000) ----
def play_ac():
    tok = sayim.google_token(json.loads(os.environ["GOOGLE_PLAY_ANAHTAR"]), ["https://www.googleapis.com/auth/androidpublisher"])
    base = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/%s/edits" % sayim.PKG
    def gc(method, u, body=None):
        req = urllib.request.Request(u, method=method, data=None if body is None else json.dumps(body).encode(), headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                t = r.read(); return json.loads(t) if t else {}
        except urllib.error.HTTPError as e:
            raise RuntimeError("Google Play HTTP %d: %s" % (e.code, e.read().decode(errors="replace")[:300]))
    return gc, base


def play_oku():
    gc, base = play_ac(); eid = gc("POST", base, {})["id"]
    try:
        L = gc("GET", "%s/%s/listings" % (base, eid)).get("listings", [])
    finally:
        try: gc("DELETE", "%s/%s" % (base, eid))
        except Exception: pass
    return {dil(l["language"]): {"title": l.get("title") or "", "shortDescription": l.get("shortDescription") or "", "fullDescription": l.get("fullDescription") or ""}
            for l in L if dil(l["language"]) in DILLER}


def play_yaz(T):
    gc, base = play_ac(); eid = gc("POST", base, {})["id"]
    have = {dil(l["language"]): l["language"] for l in gc("GET", "%s/%s/listings" % (base, eid)).get("listings", [])}
    n = 0
    for d, x in T.items():
        if d not in DILLER or not x.get("title"): continue
        code = have.get(d) or {"tr": "tr-TR", "en": "en-US", "ar": "ar"}[d]
        gc("PUT", "%s/%s/listings/%s" % (base, eid, code), {"language": code, "title": x["title"][:30], "shortDescription": x.get("shortDescription", "")[:80], "fullDescription": x.get("fullDescription", "")[:4000]})
        n += 1
    gc("POST", "%s/%s:commit" % (base, eid))
    return "Google Play: %d dil güncellendi" % n


# ---- the App Store: the name and subtitle (app info), the description, keywords and promotional text (version) ----
EDIT = {"PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED", "INVALID_BINARY"}
CANLI = {"READY_FOR_SALE", "READY_FOR_DISTRIBUTION"}
APP_ALAN = ("description", "keywords", "promotionalText")


def app_durum():
    import appstore_api as A
    st = lambda x: x["attributes"].get("appStoreState") or x["attributes"].get("appVersionState") or x["attributes"].get("state") or ""
    vs = A.call("GET", "/v1/apps/%s/appStoreVersions?filter[platform]=IOS&limit=10" % sayim.APP_ID)["data"]
    vs.sort(key=lambda v: v["attributes"].get("createdDate") or "", reverse=True)
    canli = next((v for v in vs if st(v) in CANLI), None); duz = next((v for v in vs if st(v) in EDIT), None)
    infos = A.call("GET", "/v1/apps/%s/appInfos" % sayim.APP_ID)["data"]
    icanli = next((i for i in infos if st(i) in CANLI), None); iduz = next((i for i in infos if st(i) not in CANLI), None)
    return A, st, canli, duz, icanli, iduz


def app_lok(A, path):
    return {dil(x["attributes"]["locale"]): x for x in A.call("GET", path)["data"] if dil(x["attributes"]["locale"]) in DILLER}


def app_oku():
    A, st, canli, duz, icanli, iduz = app_durum()
    v = canli or duz; out = {d: {} for d in DILLER}
    if v:
        for d, x in app_lok(A, "/v1/appStoreVersions/%s/appStoreVersionLocalizations" % v["id"]).items():
            out[d].update({k: x["attributes"].get(k) or "" for k in APP_ALAN})
    i = icanli or iduz
    if i:
        for d, x in app_lok(A, "/v1/appInfos/%s/appInfoLocalizations" % i["id"]).items():
            out[d].update({"name": x["attributes"].get("name") or "", "subtitle": x["attributes"].get("subtitle") or ""})
    return {d: x for d, x in out.items() if x}, {"surum": v["attributes"].get("versionString") if v else "", "duzenlenebilir": duz["attributes"].get("versionString") if duz else ""}


def app_uygula(T, A=None, surum_id=None, info_id=None):
    """The approved texts on the App Store. Called by «yaz» (the promotional text on the version on sale; the rest on a
    version that can still be edited) and by appstore.py for the new version (surum_id, info_id)."""
    if A is None:
        A, st, canli, duz, icanli, iduz = app_durum()
    else:
        canli, duz = None, {"id": surum_id} if surum_id else None; icanli, iduz = None, {"id": info_id} if info_id else None
    yapildi, bekliyor = [], []
    def yama(path, tur, d, attrs):
        attrs = {k: v for k, v in attrs.items() if v}
        if attrs: A.call("PATCH", path, {"data": {"type": tur, "id": path.rsplit("/", 1)[1], "attributes": attrs}})
    if canli:
        for d, x in app_lok(A, "/v1/appStoreVersions/%s/appStoreVersionLocalizations" % canli["id"]).items():
            if T.get(d, {}).get("promotionalText") is not None:
                yama("/v1/appStoreVersionLocalizations/%s" % x["id"], "appStoreVersionLocalizations", d, {"promotionalText": T[d]["promotionalText"][:170]}); yapildi.append("tanıtım metni (" + d + ")")
    if duz:
        for d, x in app_lok(A, "/v1/appStoreVersions/%s/appStoreVersionLocalizations" % duz["id"]).items():
            t = T.get(d) or {}
            yama("/v1/appStoreVersionLocalizations/%s" % x["id"], "appStoreVersionLocalizations", d, {"description": (t.get("description") or "")[:4000], "keywords": (t.get("keywords") or "")[:100], "promotionalText": (t.get("promotionalText") or "")[:170]})
        yapildi.append("açıklama, anahtar kelimeler")
    else:
        bekliyor.append("açıklama, anahtar kelimeler")
    if iduz:
        for d, x in app_lok(A, "/v1/appInfos/%s/appInfoLocalizations" % iduz["id"]).items():
            t = T.get(d) or {}
            yama("/v1/appInfoLocalizations/%s" % x["id"], "appInfoLocalizations", d, {"name": (t.get("name") or "")[:30], "subtitle": (t.get("subtitle") or "")[:30]})
        yapildi.append("ad, alt başlık")
    else:
        bekliyor.append("ad, alt başlık")
    return "App Store: " + (", ".join(dict.fromkeys(yapildi)) or "—") + " uygulandı" + ("; bir sonraki sürümle: " + ", ".join(bekliyor) if bekliyor else "")


# ---- the Microsoft Store: the description and keywords of the published submission (written with the next release) ----
def ms_oku():
    import msstore as M
    tok = M.token(); ap = M.call(tok, "GET", "/applications/%s" % M.APP)
    sid = (ap.get("lastPublishedApplicationSubmission") or {}).get("id")
    if not sid: return {}
    sb = M.call(tok, "GET", "/applications/%s/submissions/%s" % (M.APP, sid))
    out = {}
    for lang, L in (sb.get("listings") or {}).items():
        b = L.get("baseListing") or {}
        if dil(lang) in DILLER: out[dil(lang)] = {"description": b.get("description") or "", "keywords": ", ".join(b.get("keywords") or [])}
    return out


def oku():
    canli, hata = {"ts": int(time.time())}, []
    for ad, f in (("play", play_oku), ("app", app_oku), ("ms", ms_oku)):
        try:
            r = f()
            if ad == "app": canli["app"], canli["appBilgi"] = r
            else: canli[ad] = r
            print(ad, "okundu:", ", ".join(sorted((canli[ad] or {}).keys())))
        except SystemExit as e:
            hata.append("%s: %s" % (ad, str(e)[:200])); print(ad, "okunamadı:", e)
        except Exception as e:
            hata.append("%s: %s" % (ad, str(e)[:200])); print(ad, "okunamadı:", e)
    return canli, hata


def main():
    islem = sys.argv[1] if len(sys.argv) > 1 else "oku"
    sonuc = []
    if islem == "yaz":
        T = (sayac("GET") or {}).get("onay") or {}
        for ad, f in (("play", play_yaz), ("app", app_uygula)):
            if not T.get(ad): continue
            try: sonuc.append(f(T[ad]))
            except Exception as e: sonuc.append("%s: OLMADI · %s" % ({"play": "Google Play", "app": "App Store"}[ad], str(e)[:250]))
        if T.get("ms"): sonuc.append("Microsoft Store: bir sonraki sürümle")
        print("\n".join(sonuc))
        time.sleep(5)
    canli, hata = oku()
    ok = not any("OLMADI" in s for s in sonuc)
    sayac("POST", {"canli": canli, "sonuc": {"islem": islem, "ok": ok, "mesaj": " · ".join(sonuc + hata)[:900]}})
    if not ok: sys.exit("bir mağazaya yazılamadı")


if __name__ == "__main__":
    main()
