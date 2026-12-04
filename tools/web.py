"""Generate iPhone/Safari web (PWA) versions of the YouTube-based MTK/XCONN apps."""
import json, os, shutil
from PIL import Image, ImageDraw, ImageFont
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS = [('syria', 'Arabic Series', 'مسلسلات عربية'), ('doc', 'وثائقي', 'وثائقيات'), ('islamic', 'Islamic', 'إسلامي'),
        ('turkish', 'Turkish', 'مسلسلات تركية'), ('wadi', 'وادي الذئاب', 'وادي الذئاب')]
PAGE = '''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="{short}"><meta name="theme-color" content="#0B0B0A">
<link rel="apple-touch-icon" href="icon.png"><link rel="icon" href="icon.png"><link rel="manifest" href="app.webmanifest">
<title>{name}</title></head><body style="background:#0B0B0A;margin:0">
<script src="{up}web/yt.js"></script>
<script>(function(){{var s=document.createElement('script');s.src='{js}?h='+Math.floor(Date.now()/36e5);document.body.appendChild(s);}})();</script>
</body></html>
'''
def icon(d, brand):
    p = os.path.join(d, 'icon.png')
    if os.path.exists(p): return
    im = Image.new('RGB', (512, 512), '#0B0B0A'); g = ImageDraw.Draw(im)
    g.rounded_rectangle((40, 40, 472, 472), 90, fill='#e50914' if brand == 'MTK' else '#1565c0')
    f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 130)
    g.text((256, 256), brand, font=f, fill='white', anchor='mm'); im.save(p)
for brand, pre, up in (('MTK', '', ''), ('XCONN', 'xconn/', '../')):
    for k, en, ar in APPS:
        d = os.path.join(R, pre, k); os.makedirs(d, exist_ok=True); icon(d, brand)
        name = f'{brand} {en}'
        js = f'../{"" if brand == "MTK" else ""}{brand.lower()}-{k}.user.js'
        open(os.path.join(d, 'app.html'), 'w').write(PAGE.format(short=name, name=name, up='../' + up, js=js))
        json.dump({'name': name, 'short_name': name, 'start_url': 'app.html', 'scope': './', 'display': 'standalone',
                   'background_color': '#0B0B0A', 'theme_color': '#0B0B0A', 'lang': 'ar', 'dir': 'rtl',
                   'icons': [{'src': 'icon.png', 'sizes': '512x512', 'type': 'image/png'}]},
                  open(os.path.join(d, 'app.webmanifest'), 'w'), ensure_ascii=False)
print('ok')

SITES = {'media': 'https://www.fasel-hd.co/', 'prime': 'https://www.vidsrcprime.site/', 'plus': 'https://hdfrenchstream.com/movies-hd/',
         'kids': 'https://cartoony.net/', 'classic': 'https://shoofmax.com/', 'wwe': 'https://shahed4u.here/'}
PKG = {'media': 'media', 'prime': 'prime', 'plus': 'plus', 'kids': 'kids', 'classic': 'classic', 'wwe': 'wwe', 'wadi': 'wadi',
       'syria': 'syria', 'doc': 'doc', 'turkish': 'turkish', 'islamic': 'islamic', 'tv': 'tv'}
STORE = '''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"><meta name="apple-mobile-web-app-title" content="{B} STORE">
<meta name="theme-color" content="#0b1026"><link rel="apple-touch-icon" href="icon.png"><link rel="manifest" href="app.webmanifest">
<title>{B} STORE للآيفون</title><style>
*{{box-sizing:border-box}}body{{margin:0 auto;max-width:560px;background:#0b1026;color:#f5f7ff;font-family:system-ui,-apple-system,sans-serif;padding:calc(18px + env(safe-area-inset-top)) 14px 40px}}
a{{color:inherit;text-decoration:none}}h1{{text-align:center;font-size:30px;margin:8px 0 2px}}h1 b{{color:#ff4f9a}}.sub{{text-align:center;color:#a9b0d6;font-size:14px;margin:0 0 18px}}
h2{{font-size:18px;margin:26px 4px 10px}}.box{{background:#18204a;border:1px solid #27306a;border-radius:16px;padding:12px 14px;margin:10px 0;font-size:14px;color:#a9b0d6;line-height:1.8}}.box b{{color:#fff}}.box ol{{margin:0;padding-right:20px}}
.app{{display:flex;gap:12px;align-items:center;background:#18204a;border:1px solid #27306a;border-radius:16px;padding:12px;margin:10px 0}}
.ic{{width:58px;height:58px;border-radius:14px;flex:none;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:20px;background-size:cover;background-position:center}}
.t{{flex:1;min-width:0}}.t div{{font-weight:800;font-size:16px}}.t span{{display:block;color:#a9b0d6;font-size:12.5px;margin-top:2px}}
.bs{{display:flex;flex-direction:column;gap:6px}}.bt{{background:#ff4f9a;color:#fff;border-radius:11px;padding:9px 14px;font-weight:800;font-size:14px;text-align:center;white-space:nowrap}}.bt.s{{background:#27306a}}
</style></head><body>
<h1><b>{B}</b> STORE</h1><p class="sub">نسخة الآيفون والآيباد، بتشتغل من Safari بدون تثبيت</p>
<div class="box"><b>حط المتجر على الشاشة الرئيسية:</b><ol><li>افتح هالصفحة بـ <b>Safari</b></li><li>اكبس زر المشاركة <b>⬆︎</b> تحت</li><li>اختار <b>«إضافة إلى الشاشة الرئيسية»</b></li></ol>ونفس الشي لكل تطبيق بتفتحو من هون، بيصير إلو أيقونة لحالو.</div>
<h2>بتشتغل دغري</h2>{A}
<h2>بدها إضافة Userscripts (مرة وحدة)</h2>
<div class="box"><ol><li>نزّل تطبيق <a href="https://apps.apple.com/app/userscripts/id1463298887"><b style="color:#ff4f9a">Userscripts</b></a> من App Store (ببلاش)</li><li>الإعدادات ← Safari ← الإضافات ← <b>Userscripts</b>: شغّلها، واسمح إلها على <b>كل المواقع</b></li><li>اكبس <b>«1. ثبّت»</b> جنب التطبيق، وبعدين اكبس <b>«aA»</b> أو أيقونة الإضافات بـ Safari ← Userscripts ← <b>Install</b></li><li>اكبس <b>«2. افتح»</b>. بتطلع واجهة {B} بدل الموقع</li></ol>هالتطبيقات بتشتغل بـ Safari بس، مش من أيقونة الشاشة الرئيسية.</div>{S}
<p class="sub" style="margin-top:26px">للأندرويد والتلفزيون: <a href="{AND}" style="color:#ff4f9a">{B} STORE للأندرويد</a></p>
</body></html>'''
def store(brand, pre):
    import json as _j
    apps = _j.load(open(os.path.join(R, pre, 'store', 'apps.json')))
    up = '../' * (pre.count('/') + 1)
    A, S = [], []
    for a in apps:
        k = a['pkg'].split('.')[-1]
        d = 'mobile' if k == 'media' and not pre else k
        ip = os.path.join(R, pre, d, 'icon.png')
        ic = f'background-image:url(../{d}/icon.png)' if os.path.exists(ip) else f'background:{a.get("color", "#333")}'
        lt = '' if os.path.exists(ip) else a['name'].split(' ', 1)[1][:3]
        head = f'<div class="ic" style="{ic}">{lt}</div><div class="t"><div>{a["name"]}</div><span>{a["info"]}</span></div>'
        if os.path.exists(os.path.join(R, pre, k, 'app.html')):
            A.append(f'<a class="app" href="../{k}/app.html">{head}<div class="bs"><span class="bt">افتح</span></div></a>')
        elif k in SITES:
            js = f'https://abormze.github.io/MTK-MEDIA/{pre}{brand.lower()}-{k}.user.js'
            S.append(f'<div class="app">{head}<div class="bs"><a class="bt s" href="{js}">1. ثبّت</a><a class="bt" href="{SITES[k]}">2. افتح</a></div></div>')
    od = os.path.join(R, pre, 'ios'); os.makedirs(od, exist_ok=True)
    open(os.path.join(od, 'index.html'), 'w').write(STORE.format(B=brand, A=''.join(A), S=''.join(S), AND='../store/'))
    src = os.path.join(R, pre, 'store', 'icon.png') if os.path.exists(os.path.join(R, pre, 'store', 'icon.png')) else os.path.join(R, 'tv', 'icon.png')
    if not os.path.exists(os.path.join(od, 'icon.png')):
        im = Image.new('RGB', (512, 512), '#0b1026'); g = ImageDraw.Draw(im)
        g.rounded_rectangle((40, 40, 472, 472), 90, fill='#ff4f9a')
        f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 110 if brand == 'MTK' else 80)
        g.text((256, 210), brand, font=f, fill='white', anchor='mm'); g.text((256, 330), 'STORE', font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 80), fill='white', anchor='mm'); im.save(os.path.join(od, 'icon.png'))
    json.dump({'name': f'{brand} STORE', 'short_name': f'{brand} STORE', 'start_url': './', 'scope': './', 'display': 'standalone',
               'background_color': '#0b1026', 'theme_color': '#0b1026', 'lang': 'ar', 'dir': 'rtl',
               'icons': [{'src': 'icon.png', 'sizes': '512x512', 'type': 'image/png'}]}, open(os.path.join(od, 'app.webmanifest'), 'w'), ensure_ascii=False)
    print(brand, len(A), 'web', len(S), 'userscript')
store('MTK', ''); store('XCONN', 'xconn/')
