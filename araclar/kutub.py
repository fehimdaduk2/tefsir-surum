#!/usr/bin/env python3
"""The Arabic page listing every work in the library (docs/ar/kutub.html): tafsirs, hadith books, commentaries,
fiqh, dictionaries, sira and biography sources, by their Arabic titles and authors."""
import json, re, html, importlib.util
S = __import__('os').environ.get('KATALOG', 'katalog')   # the program's catalogs (/api/meta, hadis/info, fikih meta, siyer/meta, bio/meta) saved here
spec = importlib.util.spec_from_file_location('tf', __import__('os').environ.get('TEFSIR_ADLARI', '../fehim1/veri-hazirlama/ceviri/tefsirler.py')); tf = importlib.util.module_from_spec(spec); spec.loader.exec_module(tf)
TEXTRA = {'nahhas-nasih': ('الناسخ والمنسوخ', 'أبو جعفر النحاس'), 'ibnulcevzi-nevasih': ('نواسخ القرآن', 'ابن الجوزي')}
E = html.escape
def hijri(s):
    m = re.search(r'ö\.\s*(\d{2,4})', s or ''); return m.group(1) if m else ''
def item(title, author, year='', note=''):
    a = E(author) + (' <span class="y">(ت %sهـ)</span>' % year if year else '')
    return '<li><b>%s</b><span class="a">%s</span>%s</li>' % (E(title), a, ('<span class="n">%s</span>' % E(note)) if note else '')

# ---- tafsirs ----
d = json.load(open(S + '/meta.json')); L = d['meta']['t'] + d['extra']; lk = set(d['locked'])
GR = [('Rivâyet', 'التفسير بالمأثور'), ('Dirâyet', 'التفسير بالدراية'), ('Muhtasar', 'التفاسير المختصرة'), ("Lugat ve İ'râb", 'اللغة والإعراب'), ('İşârî', 'التفسير الإشاري'), ('Çağdaş', 'التفاسير المعاصرة'), ('Seçmeler', 'تفاسير منتقاة'), ('Nesh', 'الناسخ والمنسوخ')]
taf = []
for g, ga in GR:
    xs = [x for x in L if x.get('g') == g and x.get('l') == 'ar' and x['id'] not in lk]
    if not xs: continue
    li = []
    for x in xs:
        t = tf.T.get(x['id']); ti, au = (t[2], t[3]) if t else TEXTRA.get(x['id'], (x['n'], x['a']))
        li.append(item(ti, au, hijri(x.get('d'))))
    taf.append((ga, li))
ntaf = sum(len(l) for _, l in taf)

# ---- hadith books ----
h = json.load(open(S + '/hinfo.json'))
HA = [('البخاري', 256), ('مسلم بن الحجاج', 261), ('أبو داود السجستاني', 275), ('الترمذي', 279), ('النسائي', 303), ('ابن ماجه', 273), ('مالك بن أنس، رواية يحيى بن يحيى الليثي', 179), ('مالك بن أنس، رواية محمد بن الحسن الشيباني', 189),
      ('أحمد بن حنبل', 241), ('الحاكم النيسابوري', 405), ('ابن حبان', 354), ('ابن خزيمة', 311), ('الدارمي', 255), ('ابن أبي شيبة', 235), ('عبد الرزاق الصنعاني', 211), ('البيهقي', 458), ('نور الدين الهيثمي', 807)]
had = [item(b['ar'], HA[i][0], str(HA[i][1])) for i, b in enumerate(h['books'])]

# ---- commentaries ----
SH = [('فتح الباري بشرح صحيح البخاري', 'ابن حجر العسقلاني', 852), ('عمدة القاري شرح صحيح البخاري', 'بدر الدين العيني', 855), ('إرشاد الساري لشرح صحيح البخاري', 'القسطلاني', 923), ('شرح صحيح البخاري', 'ابن بطال', 449),
      ('أعلام الحديث في شرح صحيح البخاري', 'الخطابي', 388), ('المنهاج شرح صحيح مسلم بن الحجاج', 'النووي', 676), ('إكمال المعلم بفوائد مسلم', 'القاضي عياض', 544), ('عون المعبود شرح سنن أبي داود', 'شمس الحق العظيم آبادي', 1329),
      ('معالم السنن', 'الخطابي', 388), ('تحفة الأحوذي بشرح جامع الترمذي', 'المباركفوري', 1353), ('حاشية السندي على سنن الترمذي', 'أبو الحسن السندي', 1138), ('التعليق الممجد على موطأ محمد', 'عبد الحي اللكنوي', 1304),
      ('الاستذكار الجامع لمذاهب فقهاء الأمصار', 'ابن عبد البر', 463), ('شرح الزرقاني على موطأ الإمام مالك', 'محمد الزرقاني', 1122), ('حاشية السندي على سنن النسائي', 'أبو الحسن السندي', 1138),
      ('زهر الربى على المجتبى', 'جلال الدين السيوطي', 911), ('بلوغ الأماني من أسرار الفتح الرباني', 'أحمد عبد الرحمن البنا الساعاتي', 1378), ('عقود الزبرجد على مسند الإمام أحمد', 'جلال الدين السيوطي', 911)]
shr = [item(t, a, str(y)) for t, a, y in SH]

# ---- fiqh ----
f = json.load(open(S + '/fmeta.json'))
FA = {'kuduri': 'أبو الحسين القدوري', 'muhtar': 'ابن مودود الموصلي', 'multeka': 'إبراهيم الحلبي', 'risale': 'ابن أبي زيد القيرواني', 'halil': 'خليل بن إسحاق الجندي', 'takrib': 'أبو شجاع الأصفهاني',
      'hidaye': 'برهان الدين المرغيناني', 'bidaye': 'ابن رشد الحفيد', 'kavanin': 'ابن جزي الكلبي', 'minhac': 'النووي', 'mecmu': 'النووي', 'icma': 'ابن المنذر النيسابوري', 'kafi': 'ابن قدامة المقدسي',
      'mugni': 'ابن قدامة المقدسي', 'ihtilaf': 'ابن هبيرة', 'mecelle': 'لجنة المجلة برئاسة أحمد جودت باشا', 'bedai': 'علاء الدين الكاساني', 'reddulmuhtar': 'ابن عابدين', 'umde': 'ابن قدامة المقدسي',
      'zad': 'شرف الدين الحجاوي', 'cessas': 'أبو بكر الجصاص', 'ibnularabi': 'أبو بكر ابن العربي', 'herrasi': 'إلكيا الهراسي', 'bulug': 'ابن حجر العسقلاني', 'subul': 'محمد بن إسماعيل الصنعاني',
      'sasi': 'أبو علي الشاشي', 'kutluboga': 'قاسم بن قطلوبغا', 'karafi': 'شهاب الدين القرافي', 'muvafakat': 'أبو إسحاق الشاطبي', 'varakat': 'جلال الدين المحلي', 'mustasfa': 'أبو حامد الغزالي',
      'ravza': 'ابن قدامة المقدسي', 'esbah': 'زين الدين ابن نجيم', 'lubab': 'عبد الغني الميداني', 'fevakih': 'أحمد بن غنيم النفراوي', 'fethkarib': 'ابن قاسم الغزي', 'udde': 'بهاء الدين المقدسي',
      'fethkadir': 'كمال الدين ابن الهمام', 'ihtiyar': 'ابن مودود الموصلي', 'mecma': 'شيخي زاده داماد أفندي', 'nihaye': 'شمس الدين الرملي', 'derdir': 'أحمد الدردير', 'ravz': 'منصور بن يونس البهوتي',
      'furuk': 'شهاب الدين القرافي', 'suyuti': 'جلال الدين السيوطي', 'lahham': 'ابن اللحام', 'neyl': 'الشوكاني'}
MZ = ['الفقه الحنفي', 'الفقه المالكي', 'الفقه الشافعي', 'الفقه الحنبلي']
TUR = {'ahkam': 'أحكام القرآن', 'usul': 'أصول الفقه', 'kavaid': 'القواعد الفقهية', 'hadis': 'أحاديث الأحكام'}
fq = {}
for b in f['books']:
    key = TUR.get(b['tur']) or MZ[b['m']]
    fq.setdefault(key, []).append(item(b['ar'], FA.get(b['id'], ''), hijri(b['by'])))
fqo = [k for k in MZ + list(TUR.values()) if k in fq]
nfq = len(f['books'])

# ---- dictionaries, sira, biographies ----
LG = [('النهاية في غريب الحديث والأثر', 'ابن الأثير', 606), ('مشارق الأنوار على صحاح الآثار', 'القاضي عياض', 544), ('لسان العرب', 'ابن منظور', 711), ('الصحاح تاج اللغة وصحاح العربية', 'الجوهري', 393),
      ('القاموس المحيط', 'الفيروزآبادي', 817), ('تاج العروس من جواهر القاموس', 'مرتضى الزبيدي', 1205), ('معجم مقاييس اللغة', 'ابن فارس', 395), ('المصباح المنير في غريب الشرح الكبير', 'الفيومي', 770)]
lug = [item(t, a, str(y)) for t, a, y in LG]
sm = json.load(open(S + '/smeta.json'))
syr = [item(v['ar'], v['ba'], hijri(v.get('by'))) for v in sm['kaynak'].values()]
bm = json.load(open(S + '/bmeta.json'))
bio = [item(x['ar'], x.get('ba', ''), hijri(x.get('by'))) for x in bm['meta']['src']]

SEC = [('tafsir', 'التفسير', '%d تفسيرًا' % ntaf, taf),
       ('hadith', 'الحديث', '17 كتابًا وأكثر من 183 ألف حديث بأسانيدها', [('', had)]),
       ('shuruh', 'شروح الحديث', '%d شرحًا تظهر تحت الحديث' % len(shr), [('', shr)]),
       ('fiqh', 'الفقه وأصوله', '%d كتابًا في المذاهب الأربعة' % nfq, [(k, fq[k]) for k in fqo]),
       ('sira', 'السيرة النبوية', '%d مصدرًا قديمًا مع الخرائط' % len(syr), [('', syr)]),
       ('rijal', 'التراجم والرجال', '%d مصدرًا في تراجم الرواة والعلماء' % len(bio), [('', bio)]),
       ('lugha', 'المعاجم', '%d معاجم قديمة' % len(lug), [('', lug)])]
total = ntaf + 17 + len(shr) + nfq + len(syr) + len(bio) + len(lug)

body = ''
for sid, t, sub, groups in SEC:
    body += '<section id="%s"><h2>%s <small>%s</small></h2>' % (sid, t, E(sub))
    for g, li in groups:
        if g: body += '<h3>%s</h3>' % E(g)
        body += '<ul>%s</ul>' % ''.join(li)
    body += '</section>'

tracker = re.search(r'<script>/\* kullanım sayacı.*?</script>', open('docs/ar/index.html').read(), re.S).group(0)
desc = 'قائمة كتب مكتبة التفسير والحديث: %d تفسيرًا منها الطبري وابن كثير والقرطبي والرازي، والكتب الستة ومسند أحمد بأسانيدها و%d شرحًا منها فتح الباري، و%d كتابًا في الفقه على المذاهب الأربعة، والسيرة والتراجم والمعاجم. مجاني بلا إعلانات ويعمل دون اتصال.' % (ntaf, len(shr), nfq)
page = '''<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>قائمة الكتب: %(total)d كتابًا في التفسير والحديث والفقه | مكتبة التفسير والحديث</title>
<meta name="description" content="%(desc)s">
<link rel="canonical" href="https://fehimdaduk2.github.io/tefsir-surum/ar/kutub.html">
<meta property="og:title" content="قائمة الكتب: مكتبة التفسير والحديث"><meta property="og:description" content="%(desc)s"><meta property="og:type" content="website"><meta property="og:url" content="https://fehimdaduk2.github.io/tefsir-surum/ar/kutub.html"><meta property="og:image" content="https://fehimdaduk2.github.io/tefsir-surum/img/icon256.png">
<link rel="icon" href="../img/icon32.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Amiri:wght@400;700&family=Noto+Kufi+Arabic:wght@400;600;700&display=swap">
<style>
:root { --bg: #faf8f3; --card: #fff; --line: #e6e1d6; --text: #1c2421; --muted: #5d6762; --brand: #14735a; --brand-2: #0b3f3a; --gold: #c9962f; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --bg: #101614; --card: #17201d; --line: #2a3531; --text: #e8ece9; --muted: #9aa6a0; --brand: #3fb58f; --brand-2: #8fd8bd; --gold: #e2b85a; } }
:root[data-theme="dark"] { --bg: #101614; --card: #17201d; --line: #2a3531; --text: #e8ece9; --muted: #9aa6a0; --brand: #3fb58f; --brand-2: #8fd8bd; --gold: #e2b85a; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font-family: "Noto Kufi Arabic", system-ui, sans-serif; line-height: 1.8; }
.wrap { max-width: 1040px; margin: 0 auto; padding: 0 16px; }
header { background: linear-gradient(135deg, #0b3f3a, #14735a); color: #fff; padding: 28px 0 34px; }
header a.home { color: #f6e7c1; text-decoration: none; font-size: 14px; }
header h1 { font-family: Amiri, serif; font-size: clamp(28px, 5vw, 42px); margin: 10px 0 6px; }
header p { margin: 0; opacity: .92; max-width: 760px; }
.cta { display: inline-block; margin-top: 16px; background: #c9962f; color: #fff; padding: 10px 20px; border-radius: 999px; text-decoration: none; font-weight: 600; }
nav.toc { position: sticky; top: 0; z-index: 5; background: var(--bg); border-bottom: 1px solid var(--line); }
nav.toc .wrap { display: flex; gap: 8px; overflow-x: auto; padding-top: 10px; padding-bottom: 10px; align-items: center; }
nav.toc a { white-space: nowrap; color: var(--brand); text-decoration: none; font-size: 14px; padding: 4px 12px; border: 1px solid var(--line); border-radius: 999px; background: var(--card); }
nav.toc input { margin-inline-start: auto; min-width: 180px; font: inherit; font-size: 14px; padding: 6px 12px; border: 1px solid var(--line); border-radius: 999px; background: var(--card); color: var(--text); }
section { margin: 30px 0; }
h2 { font-family: Amiri, serif; font-size: 30px; color: var(--brand-2); margin: 0 0 8px; border-bottom: 2px solid var(--gold); display: inline-block; }
h2 small { font-family: "Noto Kufi Arabic", sans-serif; font-size: 14px; color: var(--muted); font-weight: 400; margin-inline-start: 8px; }
h3 { font-size: 16px; color: var(--gold); margin: 18px 0 8px; }
ul { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 8px; }
li { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 10px 14px; display: flex; flex-direction: column; }
li b { font-family: Amiri, serif; font-size: 20px; font-weight: 700; line-height: 1.5; }
li .a { color: var(--muted); font-size: 13.5px; }
li .y { opacity: .85; }
li .n { font-size: 12.5px; color: var(--brand); }
li[hidden], section[hidden], h3[hidden] { display: none; }
.note { color: var(--muted); font-size: 14px; }
footer { border-top: 1px solid var(--line); padding: 24px 0 40px; color: var(--muted); font-size: 14px; }
footer a { color: var(--brand); }
</style>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"SoftwareApplication","name":"مكتبة التفسير والحديث","applicationCategory":"EducationalApplication","operatingSystem":"Windows, macOS, Linux, Android","offers":{"@type":"Offer","price":"0","priceCurrency":"USD"},"inLanguage":"ar","url":"https://fehimdaduk2.github.io/tefsir-surum/ar/"}</script>
</head><body>
<header><div class="wrap"><a class="home" href="./">‹ مكتبة التفسير والحديث</a>
<h1>قائمة الكتب</h1>
<p>%(total)d كتابًا من أمهات كتب التفسير والحديث وشروحه والفقه والسيرة والتراجم واللغة، بنصوصها العربية الأصلية مع الجزء والصفحة. البرنامج مجاني بلا إعلانات ولا حساب، ويعمل دون اتصال بالإنترنت على الحاسوب والهاتف.</p>
<a class="cta" href="./#indir">تنزيل البرنامج مجانًا</a></div></header>
<nav class="toc"><div class="wrap"><a href="#tafsir">التفسير</a><a href="#hadith">الحديث</a><a href="#shuruh">الشروح</a><a href="#fiqh">الفقه</a><a href="#sira">السيرة</a><a href="#rijal">التراجم</a><a href="#lugha">المعاجم</a><input id="q" type="search" placeholder="ابحث عن كتاب أو مؤلف…" aria-label="ابحث عن كتاب"></div></nav>
<main class="wrap">
<p class="note">وتُضاف كتب أخرى تباعًا؛ وبعض التفاسير المعاصرة تظهر في البرنامج وتُفتح عند حصول الإذن من أصحاب الحقوق، ويُتاح تفسير السعدي في الأول من يناير 2027.</p>
%(body)s
</main>
<footer><div class="wrap">مكتبة التفسير والحديث · <a href="./">الصفحة الرئيسة</a> · <a href="gizlilik.html">سياسة الخصوصية</a></div></footer>
<script>
(() => { const q = document.getElementById("q"), norm = s => s.replace(/[\\u064B-\\u065F\\u0670\\u0640]/g, "").replace(/[أإآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي").toLowerCase();
  const L = [...document.querySelectorAll("main li")].map(li => [li, norm(li.textContent)]);
  q.addEventListener("input", () => { const v = norm(q.value.trim());
    for (const [li, t] of L) li.hidden = !!v && !t.includes(v);
    document.querySelectorAll("main section").forEach(s => { s.hidden = !!v && !s.querySelector("li:not([hidden])"); s.querySelectorAll("h3").forEach(h => { const u = h.nextElementSibling; h.hidden = !!v && !(u && u.querySelector("li:not([hidden])")); }); }); });
})();
</script>
%(tracker)s
</body></html>
''' % dict(total=total, desc=E(desc), body=body, tracker=tracker)
open('docs/ar/kutub.html', 'w').write(page)
print('toplam', total, 'tefsir', ntaf, 'şerh', len(shr), 'fıkıh', nfq, 'siyer', len(syr), 'biyografi', len(bio), 'lügat', len(lug), '| boyut', len(page))
