(function(){
  'use strict';
  if (window.__mtkPrimeSpa || window.top !== window.self) return;
  if (!/moviztime\./i.test(location.hostname)) return;
  window.__mtkPrimeSpa = true;
  try { window.open = function(){ return null; }; } catch(e) {}

  var BRAND = window.__MTK_BRAND || 'MTK PRIME';
  var BASE = location.origin;
  var TABS = [
    { id: 'home', label: 'الرئيسية', url: '/' },
    { id: 'y2026', label: 'أفلام 2026', url: '/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-2026/' },
    { id: 'y2025', label: 'أفلام 2025', url: '/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-2025/' },
    { id: 'series', label: 'مسلسلات', url: '/series/' },
    { id: 'top250', label: 'IMDb Top 250', url: '/category/imdb-top-250/' }
  ];

  var cache = {};
  var state = { tab: 'home', page: 1, query: '', modal: false };

  function cleanTitle(t) {
    return (t || '').replace(/مشاهدة\s+|مترجم\s+اون\s+لاين|اون\s+لاين|كامل\s*/gi, '').replace(/\s+/g, ' ').trim();
  }

  function parseCards(html) {
    var doc = new DOMParser().parseFromString(html, 'text/html');
    var out = [], seen = {};
    doc.querySelectorAll('article.pinbox').forEach(function(art) {
      var a = art.querySelector('a[href]');
      var img = art.querySelector('img');
      if (!a || !img) return;
      var u = a.getAttribute('href') || '';
      if (!u || seen[u]) return;
      seen[u] = 1;
      var rawT = a.getAttribute('title') || img.getAttribute('alt') || a.textContent || '';
      var t = cleanTitle(rawT);
      var p = img.getAttribute('data-src') || img.getAttribute('src') || '';
      var bEl = art.querySelector('._quality_tag');
      var b = bEl ? (bEl.textContent || '').trim() : '';
      var s = u.indexOf('/series/') !== -1 || /مسلسل/.test(rawT);
      var ym = rawT.match(/\b(20\d{2}|19\d{2})\b/);
      out.push({ u: u, t: t || rawT.trim(), p: p, b: b, s: s, y: ym ? ym[1] : '' });
    });
    return out;
  }

  function fetchHtml(url) {
    if (cache[url]) return Promise.resolve(cache[url]);
    var full = url.indexOf('http') === 0 ? url : (BASE + url);
    return fetch(full, { credentials: 'same-origin' })
      .then(function(r) { return r.text(); })
      .then(function(t) { cache[url] = t; return t; });
  }

  function fetchCards(url) {
    return fetchHtml(url).then(parseCards).catch(function() { return []; });
  }

  function showToast(msg, spin) {
    var el = document.getElementById('mp-toast');
    if (!el) return;
    el.innerHTML = (spin ? '<span class="mp-spin"></span>' : '') + '<span>' + msg + '</span>';
    el.classList.add('on');
    clearTimeout(el._t);
    el._t = setTimeout(function() { el.classList.remove('on'); }, spin ? 9000 : 3000);
  }
  function hideToast() {
    var el = document.getElementById('mp-toast');
    if (el) el.classList.remove('on');
  }

  function triggerVidhls(vidUrl) {
    showToast('جاري فتح المشغّل...', true);
    var f = document.getElementById('mp-vid');
    if (!f) {
      f = document.createElement('iframe');
      f.id = 'mp-vid';
      f.style.cssText = 'position:fixed;right:0;bottom:0;width:2px;height:2px;opacity:.01;border:0;pointer-events:none;z-index:-1';
      document.body.appendChild(f);
    }
    f.src = 'about:blank';
    setTimeout(function() { f.src = vidUrl; }, 40);
  }

  window.__mtkResetVid = function() {
    hideToast();
    var f = document.getElementById('mp-vid');
    if (f) f.src = 'about:blank';
  };

  function epNum(s) {
    var m = (s || '').match(/\d+/);
    return m ? parseInt(m[0], 10) : 99999;
  }

  function openMovie(item) {
    showToast('جاري تجهيز الفيلم...', true);
    fetchHtml(item.u).then(function(html) {
      var m = html.match(/https?:\/\/[^'"\s]*vidhls\.com\/player\/index\.php\?[^'"\s]+/i);
      if (m) {
        triggerVidhls(m[0]);
      } else {
        showToast('لم يتم العثور على رابط البث لهذا الفيلم', false);
      }
    }).catch(function() { showToast('تعذّر تحميل الفيلم', false); });
  }

  function openSeries(item) {
    showToast('جاري تحميل الحلقات...', true);
    fetchHtml(item.u).then(function(html) {
      hideToast();
      var doc = new DOMParser().parseFromString(html, 'text/html');
      var eps = [], seen = {};
      var box = doc.querySelector('.ep-items.sr1') || doc.querySelector('.ep-items');
      if (box) {
        box.querySelectorAll('.ep-item').forEach(function(bt) {
          var oc = bt.getAttribute('onclick') || '';
          var um = oc.match(/https?:\/\/[^'"\s]*vidhls\.com\/player\/index\.php\?[^'"\s]+/i);
          var lbl = (bt.textContent || '').trim();
          if (um && !seen[lbl]) {
            seen[lbl] = 1;
            eps.push({ t: lbl, u: um[0], n: epNum(lbl) });
          }
        });
      }
      eps.sort(function(a, b) { return a.n - b.n; });
      if (!eps.length) {
        var m = html.match(/https?:\/\/[^'"\s]*vidhls\.com\/player\/index\.php\?[^'"\s]+/i);
        if (m) { triggerVidhls(m[0]); return; }
        showToast('لا توجد حلقات متاحة حالياً', false);
        return;
      }
      // Also find related seasons
      var seasons = [], sSeen = {};
      doc.querySelectorAll('a[href*="/series/"]').forEach(function(a) {
        var hu = a.getAttribute('href') || '';
        var ht = cleanTitle(a.getAttribute('title') || a.textContent || '');
        if (!hu || !ht || sSeen[hu] || hu === item.u) return;
        var baseWord = item.t.replace(/مسلسل|الموسم.*/g, '').trim().split(/\s+/).slice(0, 2).join(' ').toLowerCase();
        if (baseWord.length >= 3 && ht.toLowerCase().indexOf(baseWord) !== -1 && /الموسم/.test(ht)) {
          sSeen[hu] = 1;
          var sm = ht.match(/الموسم\s+\S+/);
          seasons.push({ u: hu, t: sm ? sm[0] : ht, full: ht });
        }
      });
      renderSeriesModal(item, eps, seasons);
    }).catch(function() { showToast('تعذّر تحميل المسلسل', false); });
  }

  function renderSeriesModal(item, eps, seasons) {
    state.modal = true;
    var ov = document.getElementById('mp-modal');
    ov.innerHTML = '';
    ov.classList.add('on');

    var hd = document.createElement('div');
    hd.className = 'mp-mhd';
    hd.innerHTML = '<img class="mp-mpost" src="' + item.p + '"><div class="mp-minfo"><div class="mp-mtag">مسلسل • ' + eps.length + ' حلقة</div><div class="mp-mttl"></div><div class="mp-mseasons"></div></div><button class="mp-mback" id="mp-mclose">✕ رجوع</button>';
    hd.querySelector('.mp-mttl').textContent = item.t;
    hd.querySelector('#mp-mclose').onclick = closeModal;

    var sBox = hd.querySelector('.mp-mseasons');
    seasons.forEach(function(sn) {
      var sb = document.createElement('button');
      sb.className = 'mp-sbtn';
      sb.textContent = sn.t;
      sb.onclick = function() { openSeries({ u: sn.u, t: sn.full, p: item.p, s: true }); };
      sBox.appendChild(sb);
    });
    ov.appendChild(hd);

    var gr = document.createElement('div');
    gr.className = 'mp-epgrid';
    eps.forEach(function(ep) {
      var b = document.createElement('button');
      b.className = 'mp-ep';
      b.innerHTML = '<span class="mp-ep-play">▶</span><span>' + ep.t + '</span>';
      b.onclick = function() { triggerVidhls(ep.u); };
      gr.appendChild(b);
    });
    ov.appendChild(gr);
    setTimeout(function() { var f = gr.querySelector('button'); if (f) f.focus(); }, 100);
  }

  function closeModal() {
    state.modal = false;
    var ov = document.getElementById('mp-modal');
    if (ov) { ov.classList.remove('on'); ov.innerHTML = ''; }
  }

  window.__mtkBack = function() {
    if (state.modal) { closeModal(); return true; }
    if (state.tab !== 'home') { selectTab('home'); return true; }
    return false;
  };

  function makeCard(item) {
    var b = document.createElement('button');
    b.className = 'mp-card';
    var badge = item.b || (item.s ? 'مسلسل' : (item.y || 'HD'));
    b.innerHTML = '<div class="mp-cimg"><img loading="lazy" src="' + item.p + '" alt=""><span class="mp-cbadge">' + badge + '</span><span class="mp-cplay">▶</span></div><div class="mp-cttl"></div>';
    b.querySelector('.mp-cttl').textContent = item.t;
    b.onclick = function() { item.s ? openSeries(item) : openMovie(item); };
    return b;
  }

  function makeRow(title, items, moreTab) {
    if (!items || !items.length) return null;
    var sec = document.createElement('section');
    sec.className = 'mp-sec';
    var top = document.createElement('div');
    top.className = 'mp-shd';
    top.innerHTML = '<h2>' + title + '</h2>';
    if (moreTab) {
      var mr = document.createElement('button');
      mr.className = 'mp-more';
      mr.textContent = 'عرض الكل ←';
      mr.onclick = function() { selectTab(moreTab); };
      top.appendChild(mr);
    }
    sec.appendChild(top);
    var row = document.createElement('div');
    row.className = 'mp-row';
    items.slice(0, 18).forEach(function(it) { row.appendChild(makeCard(it)); });
    sec.appendChild(row);
    return sec;
  }

  function renderHome(main) {
    main.innerHTML = '<div class="mp-loading"><span class="mp-spin"></span> جاري تحميل أحدث الأفلام والمسلسلات...</div>';
    Promise.all([
      fetchCards('/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-2026/'),
      fetchCards('/'),
      fetchCards('/series/'),
      fetchCards('/category/imdb-top-250/')
    ]).then(function(res) {
      if (state.tab !== 'home') return;
      var y26 = res[0], latest = res[1], ser = res[2], top250 = res[3];
      main.innerHTML = '';
      var heroItem = y26[0] || latest[0];
      if (heroItem) {
        var h = document.createElement('div');
        h.className = 'mp-hero';
        h.style.backgroundImage = 'linear-gradient(90deg,rgba(10,12,24,.96) 0%,rgba(10,12,24,.78) 55%,rgba(10,12,24,.25) 100%),url("' + heroItem.p + '")';
        h.innerHTML = '<img class="mp-hpost" src="' + heroItem.p + '"><div class="mp-hbody"><div class="mp-htag">🔥 أحدث إصدار 2026 • HD 1080p</div><div class="mp-httl"></div><button class="mp-hbtn">▶ شاهد الآن</button></div>';
        h.querySelector('.mp-httl').textContent = heroItem.t;
        h.querySelector('.mp-hbtn').onclick = function() { heroItem.s ? openSeries(heroItem) : openMovie(heroItem); };
        main.appendChild(h);
      }
      var r1 = makeRow('🎬 أفلام 2026', y26, 'y2026'); if (r1) main.appendChild(r1);
      var r2 = makeRow('⭐ أحدث المضاف', latest, null); if (r2) main.appendChild(r2);
      var r3 = makeRow('📺 مسلسلات أجنبية', ser, 'series'); if (r3) main.appendChild(r3);
      var r4 = makeRow('🏆 IMDb Top 250', top250, 'top250'); if (r4) main.appendChild(r4);
    });
  }

  function renderGrid(main, url, title, page, append) {
    var purl = page > 1 ? (url.replace(/\/?$/, '/') + 'page/' + page + '/') : url;
    if (!append) main.innerHTML = '<div class="mp-loading"><span class="mp-spin"></span> جاري التحميل...</div>';
    fetchCards(purl).then(function(items) {
      if (!append) {
        main.innerHTML = '<div class="mp-shd"><h2>' + title + '</h2></div><div class="mp-grid" id="mp-gr"></div><div class="mp-pgwrap"><button class="mp-morebtn" id="mp-next">عرض المزيد</button></div>';
      }
      var gr = document.getElementById('mp-gr');
      if (!gr) return;
      if (!items.length && !append) {
        gr.innerHTML = '<div class="mp-empty">لا توجد نتائج</div>';
        var nb0 = document.getElementById('mp-next'); if (nb0) nb0.style.display = 'none';
        return;
      }
      items.forEach(function(it) { gr.appendChild(makeCard(it)); });
      var nb = document.getElementById('mp-next');
      if (nb) {
        nb.style.display = items.length >= 12 ? 'inline-flex' : 'none';
        nb.onclick = function() { state.page++; renderGrid(main, url, title, state.page, true); };
      }
    });
  }

  function selectTab(id) {
    state.tab = id;
    state.page = 1;
    document.querySelectorAll('.mp-tab').forEach(function(b) {
      b.classList.toggle('on', b.dataset.id === id);
    });
    var main = document.getElementById('mp-main');
    if (id === 'home') { renderHome(main); return; }
    var tb = TABS.find(function(x) { return x.id === id; });
    if (tb) renderGrid(main, tb.url, tb.label, 1, false);
  }

  function doSearch(q) {
    q = (q || '').trim();
    if (!q) { selectTab('home'); return; }
    state.tab = 'search';
    state.page = 1;
    document.querySelectorAll('.mp-tab').forEach(function(b) { b.classList.remove('on'); });
    var main = document.getElementById('mp-main');
    renderGrid(main, '/?s=' + encodeURIComponent(q), 'نتائج البحث: ' + q, 1, false);
  }

  function mount() {
    if (document.getElementById('mp-root')) return;
    try { window.stop(); } catch(e) {}
    document.documentElement.lang = 'ar';
    document.documentElement.dir = 'rtl';
    document.title = BRAND;
    var css = ''
      + '*{box-sizing:border-box;margin:0;padding:0}'
      + 'html,body{background:#090b14!important;color:#f8fafc!important;font-family:system-ui,-apple-system,"Segoe UI",Tahoma,sans-serif!important;overflow-x:hidden!important}'
      + 'body>*:not(#mp-root):not(#mp-vid){display:none!important}'
      + '#mp-root{min-height:100vh;background:radial-gradient(ellipse at top,#141a33 0%,#090b14 60%);padding-bottom:48px}'
      + '.mp-nav{position:sticky;top:0;z-index:50;display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:12px 24px;background:rgba(9,11,20,.92);backdrop-filter:blur(12px);border-bottom:1px solid rgba(250,204,21,.14)}'
      + '.mp-logo{font-size:22px;font-weight:900;letter-spacing:.8px;background:linear-gradient(135deg,#fde047,#f59e0b);-webkit-background-clip:text;-webkit-text-fill-color:transparent;white-space:nowrap;cursor:pointer}'
      + '.mp-tabs{display:flex;gap:8px;flex-wrap:wrap;flex:1}'
      + '.mp-tab{background:rgba(255,255,255,.06);color:#cbd5e1;border:1.5px solid transparent;border-radius:999px;padding:7px 16px;font-size:14px;font-weight:700;cursor:pointer;transition:.15s}'
      + '.mp-tab.on,.mp-tab:hover,.mp-tab:focus{background:linear-gradient(135deg,#eab308,#f59e0b);color:#09090b;outline:none;border-color:#fde047}'
      + '.mp-srch{display:flex;align-items:center;background:rgba(255,255,255,.08);border:1.5px solid rgba(255,255,255,.12);border-radius:999px;padding:4px 12px;min-width:200px}'
      + '.mp-srch input{background:transparent;border:0;color:#fff;font-size:14px;outline:none;width:160px;padding:4px}'
      + '.mp-srch button{background:transparent;border:0;color:#facc15;font-size:16px;cursor:pointer;padding:2px 6px}'
      + '#mp-main{padding:18px 24px}'
      + '.mp-hero{display:flex;align-items:center;gap:22px;padding:22px 26px;border-radius:20px;background-size:cover;background-position:center;border:1px solid rgba(250,204,21,.22);margin-bottom:24px;box-shadow:0 16px 40px rgba(0,0,0,.45)}'
      + '.mp-hpost{width:130px;height:192px;object-fit:cover;border-radius:14px;box-shadow:0 10px 28px rgba(0,0,0,.6);flex-shrink:0}'
      + '.mp-htag{display:inline-block;background:rgba(250,204,21,.16);color:#fde047;border:1px solid rgba(250,204,21,.35);padding:4px 12px;border-radius:999px;font-size:12px;font-weight:800;margin-bottom:10px}'
      + '.mp-httl{font-size:26px;font-weight:900;color:#fff;margin-bottom:14px;line-height:1.3}'
      + '.mp-hbtn{background:linear-gradient(135deg,#facc15,#f59e0b);color:#09090b;border:0;border-radius:12px;padding:11px 26px;font-size:16px;font-weight:900;cursor:pointer;box-shadow:0 6px 20px rgba(245,158,11,.35)}'
      + '.mp-hbtn:focus,.mp-hbtn:hover{transform:scale(1.05);outline:3px solid #fff;outline-offset:2px}'
      + '.mp-sec{margin-bottom:26px}'
      + '.mp-shd{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}'
      + '.mp-shd h2{font-size:19px;font-weight:900;color:#f8fafc}'
      + '.mp-more{background:rgba(250,204,21,.12);color:#facc15;border:1px solid rgba(250,204,21,.3);border-radius:999px;padding:5px 14px;font-size:13px;font-weight:800;cursor:pointer}'
      + '.mp-more:focus,.mp-more:hover{background:#facc15;color:#09090b;outline:none}'
      + '.mp-row{display:flex;gap:14px;overflow-x:auto;padding:6px 4px 12px;scrollbar-width:none}'
      + '.mp-row::-webkit-scrollbar{display:none}'
      + '.mp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(148px,1fr));gap:16px;padding:6px 0}'
      + '.mp-card{flex:0 0 148px;background:#121629;border:2px solid rgba(255,255,255,.07);border-radius:14px;overflow:hidden;cursor:pointer;text-align:right;transition:transform .14s ease,border-color .14s ease,box-shadow .14s ease;padding:0;color:#f8fafc}'
      + '.mp-grid .mp-card{width:100%}'
      + '.mp-card:hover,.mp-card:focus{transform:scale(1.06);border-color:#facc15;box-shadow:0 0 0 3px rgba(250,204,21,.35),0 12px 26px rgba(0,0,0,.6);outline:none;z-index:2}'
      + '.mp-cimg{position:relative;aspect-ratio:2/3;background:#0c0f1d;overflow:hidden}'
      + '.mp-cimg img{width:100%;height:100%;object-fit:cover;display:block}'
      + '.mp-cbadge{position:absolute;top:7px;right:7px;background:rgba(9,11,20,.86);color:#fde047;border:1px solid rgba(250,204,21,.4);font-size:11px;font-weight:800;padding:2px 7px;border-radius:7px;max-width:90%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}'
      + '.mp-cplay{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:rgba(9,11,20,.45);color:#facc15;font-size:32px;opacity:0;transition:.14s}'
      + '.mp-card:hover .mp-cplay,.mp-card:focus .mp-cplay{opacity:1}'
      + '.mp-cttl{padding:9px 10px;font-size:13px;font-weight:800;line-height:1.35;height:48px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}'
      + '.mp-pgwrap{text-align:center;margin-top:22px}'
      + '.mp-morebtn{background:linear-gradient(135deg,#eab308,#f59e0b);color:#09090b;border:0;border-radius:12px;padding:11px 32px;font-size:15px;font-weight:900;cursor:pointer}'
      + '.mp-loading,.mp-empty{display:flex;align-items:center;justify-content:center;gap:12px;padding:64px 20px;color:#facc15;font-size:17px;font-weight:800}'
      + '.mp-spin{width:22px;height:22px;border:3px solid rgba(250,204,21,.25);border-top-color:#facc15;border-radius:50%;animation:mpSp .75s linear infinite;display:inline-block}'
      + '@keyframes mpSp{to{transform:rotate(360deg)}}'
      + '#mp-modal{position:fixed;inset:0;z-index:100;background:rgba(9,11,20,.97);overflow-y:auto;padding:24px 28px;display:none}'
      + '#mp-modal.on{display:block}'
      + '.mp-mhd{display:flex;align-items:center;gap:20px;margin-bottom:22px;padding-bottom:18px;border-bottom:1px solid rgba(250,204,21,.2);flex-wrap:wrap}'
      + '.mp-mpost{width:104px;height:152px;object-fit:cover;border-radius:14px;box-shadow:0 10px 24px rgba(0,0,0,.6)}'
      + '.mp-minfo{flex:1;min-width:200px}'
      + '.mp-mtag{color:#facc15;font-size:13px;font-weight:800;margin-bottom:6px}'
      + '.mp-mttl{font-size:24px;font-weight:900;color:#fff;margin-bottom:12px}'
      + '.mp-mseasons{display:flex;gap:8px;flex-wrap:wrap}'
      + '.mp-sbtn{background:rgba(255,255,255,.08);color:#e2e8f0;border:1px solid rgba(250,204,21,.3);border-radius:999px;padding:6px 14px;font-size:13px;font-weight:800;cursor:pointer}'
      + '.mp-sbtn:hover,.mp-sbtn:focus{background:#facc15;color:#09090b;outline:none}'
      + '.mp-mback{background:#181c30;color:#fff;border:1.5px solid rgba(250,204,21,.45);border-radius:12px;padding:10px 20px;font-size:15px;font-weight:800;cursor:pointer}'
      + '.mp-mback:focus,.mp-mback:hover{background:#facc15;color:#09090b;outline:none}'
      + '.mp-epgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(145px,1fr));gap:13px}'
      + '.mp-ep{display:flex;align-items:center;justify-content:center;gap:8px;background:linear-gradient(145deg,#171c33,#101425);color:#f8fafc;border:1.5px solid rgba(250,204,21,.25);border-radius:13px;padding:16px 12px;font-size:16px;font-weight:900;cursor:pointer;transition:.13s}'
      + '.mp-ep-play{color:#facc15;font-size:14px}'
      + '.mp-ep:hover,.mp-ep:focus{background:linear-gradient(135deg,#facc15,#f59e0b);color:#09090b;border-color:#fde047;transform:scale(1.05);outline:none}'
      + '.mp-ep:hover .mp-ep-play,.mp-ep:focus .mp-ep-play{color:#09090b}'
      + '#mp-toast{position:fixed;bottom:26px;left:50%;transform:translateX(-50%);z-index:200;background:rgba(15,18,34,.95);color:#fde047;border:1.5px solid rgba(250,204,21,.5);border-radius:999px;padding:11px 24px;font-size:15px;font-weight:800;display:none;align-items:center;gap:10px;box-shadow:0 12px 30px rgba(0,0,0,.6)}'
      + '#mp-toast.on{display:flex}';

    var st = document.createElement('style');
    st.textContent = css;
    (document.head || document.documentElement).appendChild(st);

    var root = document.createElement('div');
    root.id = 'mp-root';
    root.innerHTML = ''
      + '<header class="mp-nav">'
      +   '<div class="mp-logo" id="mp-logo"></div>'
      +   '<nav class="mp-tabs" id="mp-tabs"></nav>'
      +   '<form class="mp-srch" id="mp-sform"><input id="mp-sq" type="search" placeholder="ابحث عن فيلم أو مسلسل..."><button type="submit">🔍</button></form>'
      + '</header>'
      + '<main id="mp-main"></main>'
      + '<div id="mp-modal"></div>'
      + '<div id="mp-toast"></div>';
    (document.body || document.documentElement).appendChild(root);

    document.getElementById('mp-logo').textContent = BRAND;
    document.getElementById('mp-logo').onclick = function() { selectTab('home'); };
    var tWrap = document.getElementById('mp-tabs');
    TABS.forEach(function(tb) {
      var b = document.createElement('button');
      b.className = 'mp-tab' + (tb.id === 'home' ? ' on' : '');
      b.dataset.id = tb.id;
      b.textContent = tb.label;
      b.onclick = function() { selectTab(tb.id); };
      tWrap.appendChild(b);
    });
    document.getElementById('mp-sform').onsubmit = function(e) {
      e.preventDefault();
      doSearch(document.getElementById('mp-sq').value);
    };

    selectTab('home');
  }

  if (document.body) mount();
  else document.addEventListener('DOMContentLoaded', mount);
})();
