/* App Store önizleme videosu: iPhone 14 simülatöründe «-ekranjs» ile çalışır. Önce bölümler bir kez açılıp ısıtılır,
   sonra bir saniyelik mor işaret (kesim noktası) ve 29,5 saniyelik sahneler, altta yazıyla. */
(async () => {
  const L = typeof DIL === "string" ? DIL : "tr";
  const CAP = {
    tr: ["62 tefsir, aynı ekranda", "Tecvid renkli mushaf", "183 bin hadis, senet ve şerhleriyle", "Haritalarla siyer", "Dört mezhebe göre fıkıh", "Hepsinde tek aramada"],
    en: ["62 tafsirs on one screen", "The mushaf in tajweed colours", "183,000 hadiths with chains and commentaries", "The Seerah with maps", "Fiqh of the four schools", "One search across them all"],
    ar: ["62 تفسيرًا في شاشة واحدة", "المصحف بألوان التجويد", "أكثر من 183 ألف حديث بأسانيدها وشروحها", "السيرة النبوية على الخرائط", "الفقه على المذاهب الأربعة", "بحث واحد في الكتب كلها"],
  }[L] || [];
  const Q = L === "tr" ? "rahmet" : "رحمة";
  const W = ms => new Promise(r => setTimeout(r, ms));
  const step = async f => { try { await f(); } catch (e) {} };
  const until = async (f, max = 30000) => { const t = Date.now(); while (Date.now() - t < max) { try { if (f()) return true; } catch (e) {} await W(200); } return false; };
  const shown = sel => { const e = document.querySelector(sel); return e && e.offsetParent !== null; };
  const esc = () => document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  const kapat = async () => {
    await step(() => tilStop()); await step(() => closeSearch()); await step(() => closeFikih()); await step(() => closeDrawers());
    await step(() => { if (!$("syrWrap").hidden) closeSiyer(); }); await step(() => { if (!$("present").hidden) closePresent(); }); await step(() => closeKuranOku());
    await step(() => { $("infoWrap").hidden = true; }); await step(() => document.querySelectorAll(".modal-wrap").forEach(w => w.hidden = true));
  };
  const col = () => document.querySelector(".col .body, .col");
  const st = document.createElement("style");
  st.textContent = `#onzCap{position:fixed;left:50%;bottom:calc(30px + env(safe-area-inset-bottom,0px));transform:translate(-50%,16px);opacity:0;z-index:2147483646;
    transition:opacity .35s,transform .35s;background:rgba(8,58,47,.95);color:#fff;font:700 21px/1.35 ${L === "ar" ? '"Noto Naskh Arabic","Amiri",serif' : '-apple-system,"SF Pro Display",system-ui,sans-serif'};
    padding:12px 22px;border-radius:16px;border:1.5px solid rgba(240,207,122,.75);box-shadow:0 10px 34px rgba(0,0,0,.35);text-align:center;width:max-content;max-width:86vw;pointer-events:none}
    #onzCap.on{opacity:1;transform:translate(-50%,0)} #onzMark{position:fixed;inset:0;z-index:2147483647;background:#ff00ff}`;
  document.head.appendChild(st);
  const cap = document.createElement("div"); cap.id = "onzCap"; cap.dir = L === "ar" ? "rtl" : "ltr"; document.body.appendChild(cap);
  const yaz = async t => { cap.classList.remove("on"); await W(t ? 250 : 0); if (t) { cap.textContent = t; cap.classList.add("on"); } };

  const S = [
    async () => { go(2, 255); await W(1300); col() && col().scrollBy({ top: 380, behavior: "smooth" }); await W(1100);
      // two other tafsirs in turn (İbn Kesîr, Taberî, Kurtubî: whichever are not the one on the screen)
      const T = [...document.querySelectorAll("#tabs .tab")].filter(x => ["ibnkesir", "taberi", "kurtubi", "razi"].includes(x.dataset.id) && x.getAttribute("aria-selected") !== "true");
      if (T[0]) { T[0].click(); T[0].scrollIntoView({ inline: "center", block: "nearest" }); } await W(1300);
      if (T[1]) { T[1].click(); T[1].scrollIntoView({ inline: "center", block: "nearest" }); } },
    async () => { state.tj = true; store.set("tajweed", true); $("btnRead").click(); },
    async () => { const f = await hdFindNo(0, 1); await openHadisPanel(); await hdView([f.id], "x", null); await W(2600);
      const sc = $("infoBody").closest(".modal"); if (sc) sc.scrollBy({ top: 360, behavior: "smooth" }); },
    async () => { await openSiyer(); await until(() => $("syrMain").textContent.length > 300, 40000); syEvent("hicret"); },
    async () => { await openFikih(); await until(() => shown(".fh-hero"), 60000); await W(2000); await fkMeseleTable(0); },
    async () => { openSearch(); await W(400); $("sSura").checked = true; document.querySelectorAll("#searchWrap .sres").forEach(e => e.remove()); const q = $("sQ"); q.value = ""; for (const ch of Q) { q.value += ch; await W(110); } $("sForm").requestSubmit(); },
  ];
  const SURE = [5000, 4500, 5500, 5000, 5200, 4300];

  await until(() => !$("boot") || $("boot").hidden || getComputedStyle($("boot")).display === "none", 120000); await W(2000);
  for (let i = 0; i < 6; i++) { await step(() => tourEnd()); await W(300); }
  await kapat();
  // warm-up: every part once (the packs are read the first time), without captions
  for (const f of S) { await step(f); await W(4000); await kapat(); await W(800); }
  await step(async () => { await openFikih(); await fkMeseleTable(0); await until(() => shown(".ms-t"), 60000); await W(1500); await kapat(); });
  // the search, over the 62 tafsirs in this sûre (fast enough on a phone); its results wait until it is done
  await step(async () => { openSearch(); $("sSura").checked = true; $("sQ").value = Q; $("sForm").requestSubmit(); await W(1500);
    await until(() => document.querySelector("#searchWrap .sres") && !/Aran|Search|يبحث|جارٍ/.test($("sStatus") ? $("sStatus").textContent : ""), 90000); await W(2000); await kapat(); });
  go(1, 1); await W(1200); go(2, 255); col() && col().scrollTo(0, 0); await W(2500);
  // the cut mark, then the scenes
  await W(3000);
  const raf = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const mk = document.createElement("div"); mk.id = "onzMark"; document.body.appendChild(mk); await raf(); await W(1500); mk.remove(); await raf(); await W(100);
  for (let i = 0; i < S.length; i++) {
    const t0 = Date.now(); if (i) await kapat();
    yaz(CAP[i]); await step(S[i]);
    const kalan = SURE[i] - (Date.now() - t0); if (kalan > 0) await W(kalan);
  }
  yaz(""); await W(3000);
  document.title = "ONIZLEME-BITTI";
})(); 0
