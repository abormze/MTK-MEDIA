#!/usr/bin/env python3
"""Generate MTK + (hdfrenchstream.com) from MTK PRIME: userscript, Android app, page."""
import os, re, shutil, json
from PIL import Image, ImageDraw, ImageFont
import qrcode, qrcode.image.svg
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = 'https://abormze.github.io/MTK-MEDIA'
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def sub(s, old, new, n=1):
    c = s.count(old)
    assert c >= 1, 'missing: ' + old[:80]
    return s.replace(old, new) if n == 0 else s.replace(old, new, n)

# ---------- userscript
s = open(os.path.join(R, 'mtk-prime.user.js'), encoding='utf-8').read()
s = sub(s, '// @name         MTK PRIME', '// @name         MTK +')
s = sub(s, '// @version      1.2.1', '// @version      1.0.0')
s = sub(s, 'MTK MEDIA for vidsrcprime:', 'MTK + for hdfrenchstream:')
s = sub(s, '// @match        *://vidsrcprime.site/*\n// @match        *://*.vidsrcprime.site/*',
        '// @match        *://hdfrenchstream.com/*\n// @match        *://*.hdfrenchstream.com/*')
s = sub(s, 'mtk-prime.user.js', 'mtk-plus.user.js', 0)
s = sub(s, '(function MTKPRIME() {', '(function MTKPLUS() {')
s = sub(s, 'IS_SITE = /vidsrcprime/i.test(H)', 'IS_SITE = /hdfrenchstream/i.test(H)')
s = sub(s, '|disable-devtool)/i;', '|disable-devtool|offerlink|dlftv)/i;')
# branding
s = sub(s, "const BR = /vidsrc ?prime/i;", "const BR = /french ?stream/i;")
s = sub(s, "const rb = (v) => v.replace(/(?:https?:\\/\\/)?(?:www\\.)?vidsrcprime\\.site/gi, MY).replace(/VidsRc ?prime|VidSrc ?Prime/gi, 'MTK MEDIA');",
        "const rb = (v) => v.replace(/(?:https?:\\/\\/)?(?:www\\.)?hdfrenchstream\\.com/gi, MY).replace(/HD ?FRENCH ?STREAM|FRENCH ?STREAM/gi, 'MTK +');")
s = sub(s, "else if (x.nodeName === 'IMG' && /blogger\\.googleusercontent/.test(x.src || '')) { x.src = LOGO; x.alt = 'MTK MEDIA'; }",
        "else if (x.nodeName === 'IMG' && /\\/assets\\/images\\/logo\\.png/.test(x.src || '')) { x.src = LOGO; x.alt = 'MTK +'; x.removeAttribute('srcset'); }\n"
        "        else if (x.nodeName === 'IFRAME' && x.parentNode && x.parentNode.id !== 'mtk-pl' && /vidsrc|multiembed|2embed|smashy|vidbinge|vidcore|dlftv/.test(x.src || '')) { x.src = 'about:blank'; x.style.display = 'none'; }")
s = sub(s, 'font-size="46" fill="#fff">MEDIA</text>', 'font-size="46" fill="#fff">+</text>')
s = sub(s, 'href="https://abormze.github.io/MTK-MEDIA/prime/" style="color:#ffb020">تطبيق MTK PRIME', 'href="https://abormze.github.io/MTK-MEDIA/plus/" style="color:#ffb020">تطبيق MTK +')
s = sub(s, "ins,iframe[src*=\"bancadeltempo\"]", ".player-wrapper iframe,.btn-server,.servers,a[href*=\"offerlink\"],ins,iframe[src*=\"bancadeltempo\"]")
# routes: /movie/<slug>-<id>/player.html  /tv/<slug>-<id>/player.html?season=S&episode=E
s = sub(s, """      const m = location.pathname.match(/^\\/watch\\/(movie|tv)\\/(\\d+)([^/]*)(?:\\/(\\d+)\\/(\\d+))?/);
      return m ? { t: m[1], id: m[2], slug: m[2] + m[3], s: +(m[4] || 1), e: +(m[5] || 1) } : null;""",
"""      const m = location.pathname.match(/^\\/(movie|tv)\\/([^/]*?-?(\\d+))\\/player\\.html$/);
      if (!m) return null;
      const q = new URLSearchParams(location.search), qs = q.get('season'), qe = q.get('episode');
      return { t: m[1], id: m[3], slug: m[2], s: qs != null && qs !== '' ? +qs : 1, e: +(qe || 1) };""")
s = sub(s, "const slugT = (sl) => sl.replace(/^\\d+-?/, '')", "const slugT = (sl) => sl.replace(/-?\\d+$/, '')")
ep = "const epUrl = (slug, s, e) => '/tv/' + slug + '/player.html?season=' + s + '&episode=' + e;\n    "
s = sub(s, "const wurl = (x) => x.t === 'movie' ? '/watch/movie/' + x.slug : '/watch/tv/' + x.slug + '/' + x.s + '/' + x.e;",
        ep + "const wurl = (x) => x.t === 'movie' ? '/movie/' + x.slug + '/player.html' : epUrl(x.slug, x.s, x.e);")
s = sub(s, "history.replaceState({}, '', `/watch/tv/${c.slug}/${c.s}/${e}`);", "history.replaceState({}, '', epUrl(c.slug, c.s, e));")
s = sub(s, "history.replaceState({}, '', `/watch/tv/${c.slug}/${c.s}/${c.e + 1}`);", "history.replaceState({}, '', epUrl(c.slug, c.s, c.e + 1));")
# CW cards: full navigation (multi-page site)
s = sub(s, "a.addEventListener('click', (ev) => { ev.preventDefault(); ev.stopImmediatePropagation(); history.pushState({}, '', a.getAttribute('href')); }, true);", "")
# close: multi-page site -> go back to the title page
s = sub(s, "setTimeout(() => { if (location.pathname === before && route()) { R.call(history, {}, '', '/'); W.dispatchEvent(new PopStateEvent('popstate')); } }, 400);",
        "setTimeout(() => { if (location.pathname === before && route()) location.href = before.replace(/player\\.html$/, ''); }, 600);")
s = sub(s, "/^\\/watch\\//.test(new URL(url, location.href).pathname)", "/\\/player\\.html$/.test(new URL(url, location.href).pathname)", 0)
s = sub(s, "if (m) url = '/watch/movie/' + m[1];", "if (m) url = '/movie/' + m[1] + '/player.html';")
s = sub(s, "const first = [...D.querySelectorAll('section')].find((x) => x.id !== 'mtk-cw');", "const first = [...D.querySelectorAll('section')].find((x) => x.id !== 'mtk-cw' && !/hero/.test(x.className));")
s = sub(s, "const IS_SITE = /hdfrenchstream/i.test(H)", "const IS_SITE = /hdfrenchstream/i.test(H)")
s = sub(s, "  if (!IS_SITE && !IS_PLAYER) return;", "  if (!IS_SITE && !IS_PLAYER) return;\n  if (IS_SITE && W.top === W && location.pathname === '/') { location.replace('/movies-hd/'); return; }")
s = sub(s, "if (location.pathname !== '/') { if (box) box.remove(); return; }", "if (!/^\\/(movies-hd\\/?)?$/.test(location.pathname)) { if (box) box.remove(); return; }")
s = sub(s, "const record = (r) => {\n", "const record = (r) => {\n      if (!meta.poster) meta = grab(null);\n")
s = sub(s, "    if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', sync); else sync();", """    const nf404 = () => {
      const p = location.pathname, m = p.match(/^\\/(movie|tv)\\/[^/]*-\\d+\\/(player\\.html)?$/), h = D.querySelector('h1');
      if (!m || !h || h.textContent.trim() !== '404') return false;
      const k = 'mtk404:' + p + location.search, n = +(sessionStorage.getItem(k) || 0);
      if (n < 2) { sessionStorage.setItem(k, n + 1); setTimeout(() => location.reload(), 1200); return true; }
      sessionStorage.removeItem(k);
      if (!m[2]) history.replaceState({}, '', p + 'player.html' + (m[1] === 'tv' ? '?season=1&episode=1' : ''));
      return false;
    };
    const boot = () => { if (!nf404()) sync(); };
    if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', boot); else boot();""")
s = sub(s, "return { title: h ? h.textContent.trim() : '',", "return { title: h ? ((h.firstChild && h.firstChild.nodeType === 3 && h.firstChild.textContent.trim()) || h.textContent.trim()) : '',")
open(os.path.join(R, 'mtk-plus.user.js'), 'w', encoding='utf-8').write(s)
assert 'vidsrcprime.site/*' not in s and '/watch/' not in s.replace("'/watch/", ''), 'leftover'

# ---------- Android
src, dst = os.path.join(R, 'android-prime'), os.path.join(R, 'android-plus')
shutil.rmtree(dst, ignore_errors=True)
shutil.copytree(src, dst, ignore=shutil.ignore_patterns('build', '.gradle', '*.apk', 'local.properties'))
shutil.move(os.path.join(dst, 'app/src/main/java/com/mtk/prime'), os.path.join(dst, 'app/src/main/java/com/mtk/plus'))
os.remove(os.path.join(dst, 'app/src/main/assets/mtk-prime.user.js'))
shutil.copy(os.path.join(R, 'mtk-plus.user.js'), os.path.join(dst, 'app/src/main/assets/mtk-plus.user.js'))
for root, _, files in os.walk(dst):
    for fn in files:
        if not fn.endswith(('.java', '.xml', '.gradle')): continue
        p = os.path.join(root, fn); t = open(p, encoding='utf-8').read(); o = t
        t = t.replace('com.mtk.prime', 'com.mtk.plus').replace('mtk-prime.user.js', 'mtk-plus.user.js')
        t = t.replace(BASE + '/prime/version.json', BASE + '/plus/version.json')
        t = t.replace('"https://www.vidsrcprime.site/"', '"https://hdfrenchstream.com/movies-hd/"')
        t = t.replace('(vidsrcprime\\\\.site|', '(hdfrenchstream\\\\.com|vidsrcprime\\\\.site|')
        t = t.replace('host.contains("vidsrcprime")', 'host.contains("hdfrenchstream")')
        t = t.replace('|cloudflareinsights|', '|cloudflareinsights|offerlink|dlftv|')
        t = t.replace('android:label="MTK PRIME"', 'android:label="MTK +"').replace("'MTK-PRIME'", "'MTK-PLUS'")
        t = re.sub(r"versionCode \d+", 'versionCode 1', t); t = re.sub(r"versionName '[^']+'", "versionName '1.0'", t)
        if t != o: open(p, 'w', encoding='utf-8').write(t)
mj = open(os.path.join(dst, 'app/src/main/java/com/mtk/plus/MainActivity.java'), encoding='utf-8').read()
for need in ('hdfrenchstream.com/movies-hd/', 'plus/version.json', 'mtk-plus.user.js', 'host.contains("hdfrenchstream")', 'hdfrenchstream\\\\.com'):
    assert need in mj, need

# icon/banner: MTK + gradient
res = os.path.join(dst, 'app/src/main/res')
for n in ('ic_fg.xml', 'banner.xml'): os.remove(os.path.join(res, 'drawable', n))
nd = os.path.join(res, 'drawable-nodpi'); os.makedirs(nd, exist_ok=True)
def art(W, H, scale, out, bg=(10, 10, 16)):
    img = Image.new('RGB', (W, H), bg); d = ImageDraw.Draw(img)
    f1 = ImageFont.truetype(FONT, round(H * .22 * scale)); f2 = ImageFont.truetype(FONT, round(H * .5 * scale))
    w1 = d.textlength('MTK', font=f1); w2 = d.textlength('+', font=f2)
    gap = H * .02; x = (W - w1 - gap - w2) / 2; cy = H / 2
    # gradient for "+"
    g = Image.new('RGB', (W, H)); gd = ImageDraw.Draw(g)
    for i in range(W): t = i / W; gd.line([(i, 0), (i, H)], fill=(round(0 + 255 * t * .2), round(194 - 60 * t), round(255 - 40 * t)))
    m = Image.new('L', (W, H)); md = ImageDraw.Draw(m)
    md.text((x + w1 + gap, cy), '+', font=f2, fill=255, anchor='lm')
    d.text((x, cy), 'MTK', font=f1, fill='white', anchor='lm')
    img.paste(g, (0, 0), m); img.save(out)
art(432, 432, .62, os.path.join(nd, 'ic_fg.png'))
art(640, 360, 1.0, os.path.join(nd, 'banner.png'))
art(512, 512, .9, os.path.join(R, 'plus', 'icon.png'))
for p in ('mipmap-anydpi-v26/ic_launcher.xml', '../AndroidManifest.xml'):
    q = os.path.join(res, p); t = open(q, encoding='utf-8').read()
    t2 = t.replace('@drawable/ic_fg', '@drawable/ic_fg').replace('@drawable/banner', '@drawable/banner')
    open(q, 'w', encoding='utf-8').write(t2)

# ---------- page
pg = open(os.path.join(R, 'prime/index.html'), encoding='utf-8').read()
pg = pg.replace(BASE + '/prime/', BASE + '/plus/').replace('MTK-PRIME.apk', 'MTK-PLUS.apk').replace('mtk-prime.user.js', 'mtk-plus.user.js')
pg = pg.replace('https://www.vidsrcprime.site/', 'https://hdfrenchstream.com/').replace('<b>MTK</b> PRIME', '<b>MTK</b> +').replace('MTK PRIME', 'MTK +')
if 'icon.png' not in pg: pg = pg.replace('<head>', '<head>\n<link rel="icon" href="icon.png">', 1)
open(os.path.join(R, 'plus/index.html'), 'w', encoding='utf-8').write(pg)
url = BASE + '/plus/MTK-PLUS.apk'
qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, border=4).save(os.path.join(R, 'plus/qr.svg'))
json.dump({'versionCode': 1, 'versionName': '1.0', 'url': url, 'notes': 'MTK + 1.0: أفلام ومسلسلات بدون إعلانات، تشغيل مباشر وترجمة عربي.'},
          open(os.path.join(R, 'plus/version.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
shutil.copy(os.path.join(R, 'android-prime/local.properties'), dst)
print('ok')
