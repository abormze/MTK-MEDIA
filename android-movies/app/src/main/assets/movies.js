(function(){
  'use strict';
  if (window.top !== window.self) {
    if (/egybestvid/i.test(location.hostname)) {
      var tries = 0;
      var iv = setInterval(function() {
        tries++;
        try {
          if (typeof jwplayer === 'function') {
            var pl = jwplayer().getPlaylist && jwplayer().getPlaylist();
            var f = pl && pl[0] && (pl[0].file || (pl[0].sources && pl[0].sources[0] && pl[0].sources[0].file));
            if (f && /\.m3u8/i.test(f)) {
              clearInterval(iv);
              if (window.MTKApp && window.MTKApp.play) { window.MTKApp.play(f, location.origin + '/'); return; }
              try { jwplayer().play(); } catch(e) {}
            }
          }
        } catch(e) {}
        if (tries >= 30) clearInterval(iv);
      }, 250);
    }
    return;
  }
  if (window.__mtkMoviesSpa) return;
  if (!/egydead\./i.test(location.hostname)) return;
  window.__mtkMoviesSpa = true;
  try { window.open = function(){ return null; }; } catch(e) {}

  var BRAND = window.__MTK_BRAND || 'MTK Movies';
  var TABS = [
    { id: 'home', label: 'الرئيسية', slug: '' },
    { id: 'movies', label: 'أفلام', slug: 'Movies' },
    { id: 'series', label: 'مسلسلات', slug: 'series' },
    { id: 'trending', label: 'الأكثر مشاهدة', slug: 'trending' }
  ];

  var cache = {};
  var state = { tab: 'home', page: 1, modal: false };

  function cleanTitle(t) {
    return (t || '').replace(/^(HD|WEB-DL|BluRay|CAM)\s*[-–]?\s*/i, '').replace(/\s+/g, ' ').trim();
  }

  function mapItem(x) {
    if (!x || !x.id) return null;
    var p = x.poster || x.backdrop || '';
    if (p && p.indexOf('http') !== 0) p = location.origin + (p.charAt(0) === '/' ? '' : '/') + p;
    return {
      id: x.id,
      t: cleanTitle(x.name || ''),
      p: p,
      bg: x.backdrop || p,
      y: x.year ? String(x.year) : '',
      r: x.rating ? Number(x.rating).toFixed(1) : '',
      s: !!x.is_series
    };
  }

  function apiGet(url) {
    if (cache[url]) return Promise.resolve(cache[url]);
    return fetch(url, { credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
      .then(function(r) { return r.json(); })
      .then(function(d) { cache[url] = d; return d; });
  }

  function fetchChannel(slug, page) {
    var u = '/api/v1/channel/' + encodeURIComponent(slug) + '?page=' + (page || 1) + '&paginate=lengthAware';
    return apiGet(u).then(function(d) {
      var arr = (d && d.channel && d.channel.content && d.channel.content.data) ? d.channel.content.data : [];
      return arr.map(mapItem).filter(Boolean);
    }).catch(function() { return []; });
  }

  function fetchSearch(q) {
    return apiGet('/api/v1/search/' + encodeURIComponent(q) + '?limit=30').then(function(d) {
      var arr = (d && d.results) ? d.results : [];
      return arr.filter(function(x) { return x && x.model_type === 'title'; }).map(mapItem).filter(Boolean);
    }).catch(function() { return []; });
  }

  function showToast(msg, spin) {
    var el = document.getElementById('mp-toast');
    if (!el) return;
    el.innerHTML = (spin ? '<span class="mp-spin"></span>' : '') + '<span>' + msg + '</span>';
    el.classList.add('on');
    clearTimeout(el._t);
    el._t = setTimeout(function() { el.classList.remove('on'); }, spin ? 10000 : 3000);
  }
  function hideToast() {
    var el = document.getElementById('mp-toast');
    if (el) el.classList.remove('on');
  }

  function triggerEmbed(embedUrl) {
    if (!embedUrl) { showToast('لا يوجد سيرفر متاح حالياً', false); return; }
    var u = embedUrl + (embedUrl.indexOf('?') === -1 ? '?autoplay=1' : '&autoplay=1');
    showToast('جاري فتح المشغّل...', true);
    var f = document.getElementById('mp-vid');
    if (!f) {
      f = document.createElement('iframe');
      f.id = 'mp-vid';
      f.style.cssText = 'position:fixed;right:0;bottom:0;width:2px;height:2px;opacity:.01;border:0;pointer-events:none;z-index:-1';
      document.body.appendChild(f);
    }
    f.src = 'about:blank';
    setTimeout(function() { f.src = u; }, 40);
  }

  window.__mtkResetVid = function() {
    hideToast();
    var f = document.getElementById('mp-vid');
    if (f) f.src = 'about:blank';
  };

  function pickVideo(vids) {
    if (!vids || !vids.length) return '';
    var best = vids.find(function(v) { return v && v.src && /egybestvid|vidhls|m3u8|mp4/i.test(v.src); })
            || vids.find(function(v) { return v && v.src && v.type === 'embed'; })
            || vids.find(function(v) { return v && v.src; });
    return best ? best.src : '';
  }

  function openMovie(item) {
    showToast('جاري تجهيز الفيلم...', true);
    apiGet('/api/v1/titles/' + item.id + '?load=videos').then(function(d) {
      var vids = (d && d.title && d.title.videos) ? d.title.videos : [];
      var src = pickVideo(vids);
      if (src) triggerEmbed(src);
      else showToast('لم يتم العثور على رابط البث لهذا الفيلم', false);
    }).catch(function() { showToast('تعذّر تحميل الفيلم', false); });
  }

  function openSeries(item, seasonNum) {
    showToast('جاري تحميل الحلقات...', true);
    apiGet('/api/v1/titles/' + item.id + '?load=seasons,videos').then(function(d) {
      var sArr = (d && d.seasons && d.seasons.data) ? d.seasons.data : ((d && d.title && d.title.seasons) ? d.title.seasons : []);
      var nums = sArr.map(function(x) { return x.number; }).filter(function(n) { return n > 0; }).sort(function(a, b) { return a - b; });
      if (!nums.length) {
        var vids = (d && d.title && d.title.videos) ? d.title.videos : [];
        var src = pickVideo(vids);
        if (src) { triggerEmbed(src); return; }
        showToast('لا توجد حلقات متاحة حالياً', false);
        return;
      }
      var curS = seasonNum || nums[0];
      apiGet('/api/v1/titles/' + item.id + '/seasons/' + curS + '?load=episodes,videos').then(function(sd) {
        hideToast();
        var eps = (sd && sd.episodes && sd.episodes.data) ? sd.episodes.data : ((sd && sd.season && sd.season.episodes && sd.season.episodes.data) ? sd.season.episodes.data : []);
        eps = eps.slice().sort(function(a, b) { return (a.episode_number || 0) - (b.episode_number || 0); });
        renderSeriesModal(item, nums, curS, eps);
      }).catch(function() { showToast('تعذّر تحميل الحلقات', false); });
    }).catch(function() { showToast('تعذّر تحميل المسلسل', false); });
  }

  function playEpisode(titleId, seasonNum, ep) {
    if (ep && ep.primary_video && ep.primary_video.src) {
      triggerEmbed(ep.primary_video.src);
      return;
    }
    showToast('جاري تجهيز الحلقة...', true);
    apiGet('/api/v1/titles/' + titleId + '/seasons/' + seasonNum + '/episodes/' + ep.episode_number + '?load=videos').then(function(d) {
      var vids = (d && d.episode && d.episode.videos) ? d.episode.videos : [];
      var src = pickVideo(vids);
      if (src) triggerEmbed(src);
      else showToast('لا يوجد رابط بث لهذه الحلقة', false);
    }).catch(function() { showToast('تعذّر تحميل الحلقة', false); });
  }

  function renderSeriesModal(item, seasons, curS, eps) {
    state.modal = true;
    var ov = document.getElementById('mp-modal');
    ov.innerHTML = '';
    ov.classList.add('on');

    var hd = document.createElement('div');
    hd.className = 'mp-mhd';
    hd.innerHTML = '<img class="mp-mpost" src="' + item.p + '"><div class="mp-minfo"><div class="mp-mtag">مسلسل • الموسم ' + curS + ' • ' + eps.length + ' حلقة</div><div class="mp-mttl"></div><div class="mp-mseasons"></div></div><button class="mp-mback" id="mp-mclose">✕ رجوع</button>';
    hd.querySelector('.mp-mttl').textContent = item.t;
    hd.querySelector('#mp-mclose').onclick = closeModal;

    var sBox = hd.querySelector('.mp-mseasons');
    if (seasons.length > 1) {
      seasons.forEach(function(sn) {
        var sb = document.createElement('button');
        sb.className = 'mp-sbtn' + (sn === curS ? ' on' : '');
        sb.textContent = 'الموسم ' + sn;
        sb.onclick = function() { openSeries(item, sn); };
        sBox.appendChild(sb);
      });
    }
    ov.appendChild(hd);

    var gr = document.createElement('div');
    gr.className = 'mp-epgrid';
    eps.forEach(function(ep) {
      var b = document.createElement('button');
      b.className = 'mp-ep';
      b.innerHTML = '<span class="mp-ep-play">▶</span><span>الحلقة ' + ep.episode_number + '</span>';
      b.onclick = function() { playEpisode(item.id, curS, ep); };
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
    var badge = item.s ? 'مسلسل' : (item.y || 'HD');
    b.innerHTML = '<div class="mp-cimg"><img loading="lazy" src="' + item.p + '" alt=""><span class="mp-cbadge">' + badge + '</span>' + (item.r && item.r !== '0.0' ? '<span class="mp-crate">★ ' + item.r + '</span>' : '') + '<span class="mp-cplay">▶</span></div><div class="mp-cttl"></div>';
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
    items.slice(0, 20).forEach(function(it) { row.appendChild(makeCard(it)); });
    sec.appendChild(row);
    return sec;
  }

  function renderHome(main) {
    main.innerHTML = '<div class="mp-loading"><span class="mp-spin"></span> جاري تحميل أحدث الأفلام والمسلسلات...</div>';
    Promise.all([
      fetchChannel('Movies', 1),
      fetchChannel('trending', 1),
      fetchChannel('series', 1)
    ]).then(function(res) {
      if (state.tab !== 'home') return;
      var movs = res[0], tr = res[1], ser = res[2];
      main.innerHTML = '';
      var heroItem = movs[0] || tr[0];
      if (heroItem) {
        var h = document.createElement('div');
        h.className = 'mp-hero';
        h.style.backgroundImage = 'linear-gradient(90deg,rgba(10,12,24,.96) 0%,rgba(10,12,24,.78) 55%,rgba(10,12,24,.25) 100%),url("' + heroItem.bg + '")';
        h.innerHTML = '<img class="mp-hpost" src="' + heroItem.p + '"><div class="mp-hbody"><div class="mp-htag">🔥 أحدث إصدار ' + (heroItem.y || '2026') + ' • HD 1080p</div><div class="mp-httl"></div><button class="mp-hbtn">▶ شاهد الآن</button></div>';
        h.querySelector('.mp-httl').textContent = heroItem.t;
        h.querySelector('.mp-hbtn').onclick = function() { heroItem.s ? openSeries(heroItem) : openMovie(heroItem); };
        main.appendChild(h);
      }
      var r1 = makeRow('🎬 أحدث الأفلام', movs, 'movies'); if (r1) main.appendChild(r1);
      var r2 = makeRow('🔥 الأكثر مشاهدة', tr, 'trending'); if (r2) main.appendChild(r2);
      var r3 = makeRow('📺 أحدث المسلسلات', ser, 'series'); if (r3) main.appendChild(r3);
    });
  }

  function renderGrid(main, slug, title, page, append) {
    if (!append) main.innerHTML = '<div class="mp-loading"><span class="mp-spin"></span> جاري التحميل...</div>';
    fetchChannel(slug, page).then(function(items) {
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
        nb.style.display = items.length >= 20 ? 'inline-flex' : 'none';
        nb.onclick = function() { state.page++; renderGrid(main, slug, title, state.page, true); };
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
    if (tb) renderGrid(main, tb.slug, tb.label, 1, false);
  }

  function doSearch(q) {
    q = (q || '').trim();
    if (!q) { selectTab('home'); return; }
    state.tab = 'search';
    document.querySelectorAll('.mp-tab').forEach(function(b) { b.classList.remove('on'); });
    var main = document.getElementById('mp-main');
    main.innerHTML = '<div class="mp-loading"><span class="mp-spin"></span> جاري البحث...</div>';
    fetchSearch(q).then(function(items) {
      main.innerHTML = '<div class="mp-shd"><h2>نتائج البحث: ' + q + '</h2></div><div class="mp-grid" id="mp-gr"></div>';
      var gr = document.getElementById('mp-gr');
      if (!items.length) { gr.innerHTML = '<div class="mp-empty">لا توجد نتائج</div>'; return; }
      items.forEach(function(it) { gr.appendChild(makeCard(it)); });
    });
  }

  function mount() {
    if (document.getElementById('mp-root')) return;
    document.documentElement.lang = 'ar';
    document.documentElement.dir = 'rtl';
    document.title = BRAND;
    var css = ''
      + '*{box-sizing:border-box;margin:0;padding:0}'
      + 'html,body{background:#090b14!important;color:#f8fafc!important;font-family:system-ui,-apple-system,"Segoe UI",Tahoma,sans-serif!important;overflow-x:hidden!important}'
      + 'body>*:not(#mp-root):not(#mp-vid){display:none!important}'
      + '#mp-root{min-height:100vh;background:radial-gradient(ellipse at top,#26090e 0%,#08080c 58%);padding-bottom:48px}'
      + '.mp-nav{position:sticky;top:0;z-index:50;display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:12px 24px;background:rgba(8,8,12,.94);backdrop-filter:blur(12px);border-bottom:1px solid rgba(229,9,20,.26)}'
      + '.mp-logo{font-size:22px;font-weight:900;letter-spacing:.8px;background:linear-gradient(135deg,#ff3b47,#e50914);-webkit-background-clip:text;-webkit-text-fill-color:transparent;white-space:nowrap;cursor:pointer}'
      + '.mp-tabs{display:flex;gap:8px;flex-wrap:wrap;flex:1}'
      + '.mp-tab{background:rgba(255,255,255,.06);color:#cbd5e1;border:1.5px solid transparent;border-radius:999px;padding:7px 16px;font-size:14px;font-weight:700;cursor:pointer;transition:.15s}'
      + '.mp-tab.on,.mp-tab:hover,.mp-tab:focus{background:linear-gradient(135deg,#ff2a38,#e50914);color:#ffffff;outline:none;border-color:#ff6b74}'
      + '.mp-srch{display:flex;align-items:center;background:rgba(255,255,255,.08);border:1.5px solid rgba(255,255,255,.12);border-radius:999px;padding:4px 12px;min-width:200px}'
      + '.mp-srch input{background:transparent;border:0;color:#fff;font-size:14px;outline:none;width:160px;padding:4px}'
      + '.mp-srch button{background:transparent;border:0;color:#ff3b47;font-size:16px;cursor:pointer;padding:2px 6px}'
      + '#mp-main{padding:18px 24px}'
      + '.mp-hero{display:flex;align-items:center;gap:22px;padding:22px 26px;border-radius:20px;background-size:cover;background-position:center;border:1px solid rgba(229,9,20,.32);margin-bottom:24px;box-shadow:0 16px 40px rgba(0,0,0,.5)}'
      + '.mp-hpost{width:130px;height:192px;object-fit:cover;border-radius:14px;box-shadow:0 10px 28px rgba(0,0,0,.6);flex-shrink:0}'
      + '.mp-htag{display:inline-block;background:rgba(229,9,20,.2);color:#ff6b74;border:1px solid rgba(229,9,20,.45);padding:4px 12px;border-radius:999px;font-size:12px;font-weight:800;margin-bottom:10px}'
      + '.mp-httl{font-size:26px;font-weight:900;color:#fff;margin-bottom:14px;line-height:1.3}'
      + '.mp-hbtn{background:linear-gradient(135deg,#ff2a38,#e50914);color:#ffffff;border:0;border-radius:12px;padding:11px 26px;font-size:16px;font-weight:900;cursor:pointer;box-shadow:0 6px 20px rgba(229,9,20,.45)}'
      + '.mp-hbtn:focus,.mp-hbtn:hover{transform:scale(1.05);outline:3px solid #fff;outline-offset:2px}'
      + '.mp-sec{margin-bottom:26px}'
      + '.mp-shd{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}'
      + '.mp-shd h2{font-size:19px;font-weight:900;color:#f8fafc}'
      + '.mp-more{background:rgba(229,9,20,.15);color:#ff4d58;border:1px solid rgba(229,9,20,.38);border-radius:999px;padding:5px 14px;font-size:13px;font-weight:800;cursor:pointer}'
      + '.mp-more:focus,.mp-more:hover{background:#e50914;color:#ffffff;outline:none}'
      + '.mp-row{display:flex;gap:14px;overflow-x:auto;padding:6px 4px 12px;scrollbar-width:none}'
      + '.mp-row::-webkit-scrollbar{display:none}'
      + '.mp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(148px,1fr));gap:16px;padding:6px 0}'
      + '.mp-card{flex:0 0 148px;background:#141016;border:2px solid rgba(255,255,255,.07);border-radius:14px;overflow:hidden;cursor:pointer;text-align:right;transition:transform .14s ease,border-color .14s ease,box-shadow .14s ease;padding:0;color:#f8fafc}'
      + '.mp-grid .mp-card{width:100%}'
      + '.mp-card:hover,.mp-card:focus{transform:scale(1.06);border-color:#e50914;box-shadow:0 0 0 3px rgba(229,9,20,.4),0 12px 26px rgba(0,0,0,.6);outline:none;z-index:2}'
      + '.mp-cimg{position:relative;aspect-ratio:2/3;background:#0c0a0e;overflow:hidden}'
      + '.mp-cimg img{width:100%;height:100%;object-fit:cover;display:block}'
      + '.mp-cbadge{position:absolute;top:7px;right:7px;background:rgba(229,9,20,.9);color:#ffffff;border:1px solid rgba(255,107,116,.45);font-size:11px;font-weight:800;padding:2px 7px;border-radius:7px}'
      + '.mp-crate{position:absolute;top:7px;left:7px;background:rgba(8,8,12,.86);color:#ff4d58;font-size:11px;font-weight:800;padding:2px 6px;border-radius:7px}'
      + '.mp-cplay{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:rgba(8,8,12,.45);color:#ff2a38;font-size:32px;opacity:0;transition:.14s}'
      + '.mp-card:hover .mp-cplay,.mp-card:focus .mp-cplay{opacity:1}'
      + '.mp-cttl{padding:9px 10px;font-size:13px;font-weight:800;line-height:1.35;height:48px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}'
      + '.mp-pgwrap{text-align:center;margin-top:22px}'
      + '.mp-morebtn{background:linear-gradient(135deg,#ff2a38,#e50914);color:#ffffff;border:0;border-radius:12px;padding:11px 32px;font-size:15px;font-weight:900;cursor:pointer}'
      + '.mp-loading,.mp-empty{display:flex;align-items:center;justify-content:center;gap:12px;padding:64px 20px;color:#ff4d58;font-size:17px;font-weight:800}'
      + '.mp-spin{width:22px;height:22px;border:3px solid rgba(229,9,20,.25);border-top-color:#e50914;border-radius:50%;animation:mpSp .75s linear infinite;display:inline-block}'
      + '@keyframes mpSp{to{transform:rotate(360deg)}}'
      + '#mp-modal{position:fixed;inset:0;z-index:100;background:rgba(8,8,12,.97);overflow-y:auto;padding:24px 28px;display:none}'
      + '#mp-modal.on{display:block}'
      + '.mp-mhd{display:flex;align-items:center;gap:20px;margin-bottom:22px;padding-bottom:18px;border-bottom:1px solid rgba(229,9,20,.26);flex-wrap:wrap}'
      + '.mp-mpost{width:104px;height:152px;object-fit:cover;border-radius:14px;box-shadow:0 10px 24px rgba(0,0,0,.6)}'
      + '.mp-minfo{flex:1;min-width:200px}'
      + '.mp-mtag{color:#ff4d58;font-size:13px;font-weight:800;margin-bottom:6px}'
      + '.mp-mttl{font-size:24px;font-weight:900;color:#fff;margin-bottom:12px}'
      + '.mp-mseasons{display:flex;gap:8px;flex-wrap:wrap}'
      + '.mp-sbtn{background:rgba(255,255,255,.08);color:#e2e8f0;border:1px solid rgba(229,9,20,.38);border-radius:999px;padding:6px 14px;font-size:13px;font-weight:800;cursor:pointer}'
      + '.mp-sbtn.on,.mp-sbtn:hover,.mp-sbtn:focus{background:#e50914;color:#ffffff;outline:none}'
      + '.mp-mback{background:#1d1216;color:#fff;border:1.5px solid rgba(229,9,20,.5);border-radius:12px;padding:10px 20px;font-size:15px;font-weight:800;cursor:pointer}'
      + '.mp-mback:focus,.mp-mback:hover{background:#e50914;color:#ffffff;outline:none}'
      + '.mp-epgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(145px,1fr));gap:13px}'
      + '.mp-ep{display:flex;align-items:center;justify-content:center;gap:8px;background:linear-gradient(145deg,#211217,#140c10);color:#f8fafc;border:1.5px solid rgba(229,9,20,.32);border-radius:13px;padding:16px 12px;font-size:16px;font-weight:900;cursor:pointer;transition:.13s}'
      + '.mp-ep-play{color:#ff3b47;font-size:14px}'
      + '.mp-ep:hover,.mp-ep:focus{background:linear-gradient(135deg,#ff2a38,#e50914);color:#ffffff;border-color:#ff6b74;transform:scale(1.05);outline:none}'
      + '.mp-ep:hover .mp-ep-play,.mp-ep:focus .mp-ep-play{color:#ffffff}'
      + '#mp-toast{position:fixed;bottom:26px;left:50%;transform:translateX(-50%);z-index:200;background:rgba(16,10,13,.96);color:#ff6b74;border:1.5px solid rgba(229,9,20,.55);border-radius:999px;padding:11px 24px;font-size:15px;font-weight:800;display:none;align-items:center;gap:10px;box-shadow:0 12px 30px rgba(0,0,0,.6)}'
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
