// ==UserScript==
// @name         MTK GOLD
// @namespace    https://abormze.github.io/MTK-MEDIA
// @version      1.0.0
// @description  MTK Gold - أفلام ومسلسلات: عربي، تركي، وثائقي، وأفلام ومسلسلات أجنبية وأنمي وكرتون من مصادرنا، بدون +18
// @match        https://abormze.github.io/MTK-MEDIA/gold/*
// @run-at       document-end
// @grant        none
// @downloadURL  https://abormze.github.io/MTK-MEDIA/mtk-gold.user.js
// @updateURL    https://abormze.github.io/MTK-MEDIA/mtk-gold.user.js
// ==/UserScript==
(function MTKGOLD() {
  'use strict';
  if (window.__gd) return; window.__gd = 1;
  const D = document, W = window, A = W.MTKApp;
  const ROOT = 'https://abormze.github.io/MTK-MEDIA/', BASE = ROOT + 'gold/';
  const J = (k, d) => { try { const v = JSON.parse(localStorage.getItem(k)); return v == null ? d : v; } catch (e) { return d; } };
  const S = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
  const c0 = J('gd-cat', null), c1 = W.__CAT;
  let cat = (c0 && c1 ? (c0.series.length >= c1.series.length ? c0 : c1) : c0 || c1) || { cats: [], series: [] };
  const prog = J('gd-p', {}), last = J('gd-last', {}); let list = J('gd-l', []);
  const mem = {};
  const TV = !!(A && A.tv && A.tv());
  const byId = (id) => cat.series.find((x) => x.id === id);
  let CFG = J('gd-cfg', null) || { sources: [{ k: 'syria', sec: 'عربي' }, { k: 'turkish', sec: 'تركي' }, { k: 'doc', sec: 'وثائقي' }], adult: '', xtream: [], tmdb: '' };
  const ADULT = /\+ ?18|18 ?\+|\bxxx\b|\badults?\b|porn|\bsex|erotic|hentai|nsfw|للكبار|كبار فقط|[إا]باحي|سكس/i;
  const bad = (t) => { t = String(t || ''); if (ADULT.test(t)) return true; try { return !!CFG.adult && new RegExp(CFG.adult, 'i').test(t); } catch (e) { return false; } };
  let secF = J('gd-sec', '');
  const inSec = (x) => !secF || x.sec === secF;
  const gets = {}; let gseq = 0;
  W.__mtkGot = (rid, body) => { const f = gets[rid]; delete gets[rid]; if (f) f(body); };
  const nget = (url) => new Promise((res, rej) => {
    if (!A || !A.get) return fetch(url).then((r) => r.text()).then(res, rej);
    const rid = 'g' + (++gseq), t = setTimeout(() => { delete gets[rid]; rej(new Error('timeout')); }, 90000);
    gets[rid] = (b) => { clearTimeout(t); if (b) res(b); else rej(new Error('empty')); };
    A.get(rid, url);
  });
  const xhost = (sv) => String(sv.host || '').replace(/\/+$/, '');
  const xapi = (sv, act, extra) => nget(xhost(sv) + '/player_api.php?username=' + encodeURIComponent(sv.user) + '&password=' + encodeURIComponent(sv.pass) + '&action=' + act + (extra || '')).then((b) => JSON.parse(b));
  const xtUrl = (sj, e) => { const sv = CFG.xtream[sj.xt.sv]; return xhost(sv) + '/' + (sj.mv ? 'movie' : 'series') + '/' + encodeURIComponent(sv.user) + '/' + encodeURIComponent(sv.pass) + '/' + e.id + '.' + (e.ext || 'mp4'); };
  const day = (t) => { t = +t; if (!t) return ''; const d = new Date(t * 1000); return '' + d.getFullYear() + String(d.getMonth() + 1).padStart(2, '0') + String(d.getDate()).padStart(2, '0'); };
  const cnt = (x) => { if (x.kind === 'movie') return 'فيلم'; const n = mem[x.id] ? mem[x.id].seasons.reduce((a, b) => a + b.eps.length, 0) : x.ne; return (x.ns > 1 ? x.ns + ' أجزاء • ' : '') + (n ? n + ' ' + (x.u || 'حلقة') : 'مسلسل'); };
  function xtSer(x) {
    const t = x.xt;
    if (!CFG.xtream || !CFG.xtream[t.sv]) return Promise.reject(new Error('no server'));
    if (t.kind === 'movie') return Promise.resolve({ id: x.id, name: x.name, mv: 1, xt: t, seasons: [{ s: 1, eps: [{ n: 1, id: t.sid, ext: t.ext, d: 0, img: x.img }] }] });
    return xapi(CFG.xtream[t.sv], 'get_series_info', '&series_id=' + t.sid).then((j) => {
      const all = [].concat(...Object.values((j && j.episodes) || {})), by = {};
      all.forEach((e, i) => { const s = +e.season || 1; (by[s] = by[s] || []).push({ n: +e.episode_num || i + 1, id: e.id, ext: e.container_extension, d: +((e.info || {}).duration_secs) || 0, img: (e.info || {}).movie_image || x.img }); });
      const seasons = Object.keys(by).map(Number).sort((a, b) => a - b).map((s) => ({ s, eps: by[s].sort((a, b) => a.n - b.n) }));
      if (!seasons.length) throw new Error('empty');
      x.ns = seasons.length; x.ne = all.length;
      return { id: x.id, name: x.name, xt: t, seasons };
    });
  }
  const srcSer = (id) => { const x = byId(id); return x && x.xt ? xtSer(x) : fetch(ROOT + ((x && x.src) || 'syria') + '/s/' + id + '.json?h=' + Math.floor(Date.now() / 864e5)).then((r) => r.json()); };
  function tmdb(x) {
    if (!CFG.tmdb || !x || !x.xt || x.tm) return;
    x.tm = 1;
    const qn = x.name.replace(/\(\d{4}\)|\b(4k|uhd|fhd|hd|sd|multi|vf|vostfr)\b|^[A-Z]{2,3}\s*[|:-]\s*/gi, '').trim();
    fetch('https://api.themoviedb.org/3/search/' + (x.kind === 'movie' ? 'movie' : 'tv') + '?include_adult=false&language=ar&api_key=' + encodeURIComponent(CFG.tmdb) + '&query=' + encodeURIComponent(qn)).then((r) => r.json()).then((j) => {
      const r = (j.results || [])[0]; if (!r) return;
      if (r.adult) { cat.series = cat.series.filter((y) => y !== x); if (view === 'ser' && ser === x.id) W.__mtkBack(); return; }
      if (!x.img && r.poster_path) x.img = 'https://image.tmdb.org/t/p/w342' + r.poster_path;
      if (r.overview) x.ov = r.overview;
      if (view === 'ser' && ser === x.id) render();
    }).catch(() => {});
  }
  const th = (id, q) => /^https?:/.test(id || '') ? id : 'https://i.ytimg.com/vi/' + id + '/' + (q || 'mqdefault') + '.jpg';
  const dur = (s) => { s = s || 0; const h = (s / 3600) | 0, m = ((s % 3600) / 60) | 0; return h ? h + ' س ' + m + ' د' : m + ' د'; };
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const key = (sid, s, n) => sid + '.' + s + '.' + n;
  const pctK = (k, d) => { const p = prog[k]; d = (p && p.d) || d; return p && d ? Math.min(100, (p.p / d) * 100) : 0; };
  const norm = (s) => String(s || '').replace(/[\u064B-\u0652\u0640]/g, '').replace(/[أإآٱ]/g, 'ا').replace(/ة/g, 'ه').replace(/ى/g, 'ي').toLowerCase().trim();
  const SN = ['', 'الأول', 'الثاني', 'الثالث', 'الرابع', 'الخامس', 'السادس', 'السابع', 'الثامن', 'التاسع', 'العاشر', 'الحادي عشر', 'الثاني عشر', 'الثالث عشر', 'الرابع عشر', 'الخامس عشر'];

  const css = `
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
  html,body{margin:0;background:#0B0B0A;color:#eee;font-family:system-ui,"Segoe UI",Tahoma,sans-serif;overflow-x:hidden}
  body{padding-bottom:72px}
  #sy-top{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:10px;padding:10px 14px;background:linear-gradient(#0B0B0A,#0B0B0Aee 70%,#0B0B0A00)}
  #sy-top .lg{font-weight:900;font-size:20px;letter-spacing:.5px}
  #sy-top .lg b{color:#fff}#sy-top .lg span{color:#E9B949}
  .hero{position:relative;margin:0 12px 6px;border-radius:14px;overflow:hidden;aspect-ratio:16/9;max-height:62vh;width:calc(100% - 24px);background:#151513}
  .hero img{width:100%;height:100%;object-fit:cover;display:block}
  .hero .sh{position:absolute;inset:0;background:linear-gradient(0deg,#0B0B0A 0%,#0B0B0Acc 22%,transparent 60%)}
  .hero .tx{position:absolute;bottom:14px;right:16px;left:16px}
  .hero h2{margin:0 0 4px;font-size:clamp(20px,5vw,34px)}
  .hero p{margin:0 0 10px;color:#bbb;font-size:13px}
  .hero .ar{position:absolute;top:40%;background:#000a;border:0;color:#fff;width:38px;height:38px;border-radius:50%;font-size:20px}
  .hero .ar.l{left:8px}.hero .ar.r{right:8px}
  .dots{display:flex;gap:5px;justify-content:center;margin:4px 0 8px}.dots i{width:7px;height:7px;border-radius:50%;background:#444}.dots i.on{background:#E9B949;width:18px;border-radius:4px}
  .bt{border:0;border-radius:8px;padding:10px 16px;font-size:15px;font-weight:700;margin-left:6px;color:#fff;background:#ffffff26;font-family:inherit}
  .bt.p{background:#B8860B}
  .row{margin:10px 0 4px}.row h3{margin:0 14px 8px;font-size:17px;display:flex;justify-content:space-between;align-items:center}
  .row h3 .more{font-size:13px;color:#E9C46A;background:none;border:0;font-family:inherit;padding:4px 8px}
  .sc{display:flex;gap:10px;overflow-x:auto;padding:4px 14px 10px;scroll-snap-type:x proximity;scrollbar-width:none}.sc::-webkit-scrollbar{display:none}
  .cd{flex:0 0 auto;width:clamp(150px,42vw,260px);border:0;padding:0;background:#151513;color:#eee;border-radius:10px;overflow:hidden;text-align:right;position:relative;scroll-snap-align:start;font:inherit}
  .cd .im{position:relative;aspect-ratio:16/9;background:#222}.cd img{width:100%;height:100%;object-fit:cover;display:block}
  .cd .n{position:absolute;top:6px;right:6px;background:#000c;color:#E9C46A;font-weight:900;padding:2px 8px;border-radius:6px;font-size:13px}
  .cd .ok{position:absolute;top:6px;left:6px;background:#1f9d55;color:#fff;padding:1px 6px;border-radius:6px;font-size:12px}
  .cd .bar{position:absolute;bottom:0;right:0;left:0;height:4px;background:#ffffff33}.cd .bar i{display:block;height:100%;background:#E9B949}
  .cd .t{padding:7px 9px;font-size:13px;color:#bbb}
  .cd .t b{color:#fff;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:14px;margin-bottom:2px}
  .top .cd{width:clamp(190px,55vw,320px);display:flex;align-items:center;background:none}
  .top .rk{font-size:clamp(60px,16vw,110px);font-weight:900;color:#0B0B0A;-webkit-text-stroke:2px #E9C46A;line-height:1;width:44%;text-align:center}
  .top .im{width:56%;border-radius:8px;overflow:hidden}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(clamp(150px,44vw,240px),1fr));gap:10px;padding:4px 14px}
  .grid .cd{width:auto}
  .chips{display:flex;gap:8px;overflow-x:auto;padding:6px 14px 10px;scrollbar-width:none}.chips::-webkit-scrollbar{display:none}
  .chip{flex:0 0 auto;border:1px solid #333;background:#151513;color:#ddd;border-radius:18px;padding:8px 14px;font-size:14px;font-family:inherit}
  .chip.on{background:#B8860B;border-color:#B8860B;color:#fff}
  .sh2{position:relative;margin:0 12px 8px;border-radius:14px;overflow:hidden;aspect-ratio:21/9;max-height:42vh;background:#151513}
  .sh2 img{width:100%;height:100%;object-fit:cover;display:block;filter:brightness(.55)}
  .sh2 .tx{position:absolute;bottom:12px;right:16px;left:16px}.sh2 h2{margin:0 0 4px;font-size:clamp(20px,5vw,32px)}.sh2 p{margin:0 0 10px;color:#ccc;font-size:13px}
  #sy-nav{position:fixed;bottom:0;right:0;left:0;z-index:6;display:flex;background:#0B0B0Af2;border-top:1px solid #222;padding-bottom:env(safe-area-inset-bottom)}
  #sy-nav button{flex:1;border:0;background:none;color:#999;padding:9px 0 8px;font:inherit;font-size:12px}
  #sy-nav button i{display:block;font-style:normal;font-size:20px}
  #sy-nav button.on{color:#E9C46A}
  .srch{margin:6px 14px 10px;display:flex;gap:8px}.srch input{flex:1;background:#151513;border:1px solid #333;color:#fff;border-radius:10px;padding:12px;font-size:16px}
  .emp{color:#888;text-align:center;padding:40px 20px}
  #sy-load{position:fixed;inset:0;z-index:20;background:#000d;display:none;align-items:center;justify-content:center;flex-direction:column;gap:14px;font-size:16px}
  #sy-load.on{display:flex}#sy-load i{width:46px;height:46px;border:4px solid #333;border-top-color:#E9B949;border-radius:50%;animation:syr 1s linear infinite}
  @keyframes syr{to{transform:rotate(360deg)}}
  #sy-toast{position:fixed;bottom:90px;left:50%;transform:translateX(-50%);background:#222;color:#fff;padding:10px 18px;border-radius:20px;z-index:30;display:none;font-size:14px}
  .f:focus{outline:3px solid #E9C46A;outline-offset:2px;z-index:3}
  .cd.f:focus{transform:scale(1.04)}
  .sc .cd.po{width:140px}.cd.po .im{aspect-ratio:2/3}.cd.po .im img{width:100%;height:100%;object-fit:cover}
  ${TV ? 'body{padding-bottom:0}#sy-nav{position:static;background:none;border:0;gap:6px;margin-right:auto}#sy-nav button{flex:0 0 auto;padding:6px 16px}#sy-nav button i{display:inline;margin-left:6px;font-size:16px}.cd{width:230px}.top .cd{width:300px}.grid{grid-template-columns:repeat(auto-fill,minmax(220px,1fr))}.hero{max-height:52vh}' : ''}
  `;
  D.head.insertAdjacentHTML('beforeend', '<style>' + css + '</style>');
  D.body.innerHTML = '<div id="sy-top"><div class="lg"><b>MTK</b> <span>Gold</span></div></div>'
    + '<div id="sy-main"></div>'
    + '<div id="sy-nav"><button class="f" data-v="home"><i>⌂</i>الرئيسية</button><button class="f" data-v="cats"><i>▦</i>الأقسام</button><button class="f" data-v="list"><i>♥</i>قائمتي</button><button class="f" data-v="find"><i>⌕</i>بحث</button></div>'
    + '<div id="sy-load"><i></i><div>عم نجهّز الحلقة…</div><button class="bt f" id="sy-cancel">إلغاء</button></div><div id="sy-toast"></div>';
  if (TV) D.getElementById('sy-top').appendChild(D.getElementById('sy-nav'));
  const M = D.getElementById('sy-main'), L = D.getElementById('sy-load');
  let view = 'home', back = [], heroI = 0, heroT = 0, cur = null, q = '', cg = J('gd-cg', 0), ser = null, sea = 1;

  const toast = (t) => { const x = D.getElementById('sy-toast'); x.textContent = t; x.style.display = 'block'; clearTimeout(toast.t); toast.t = setTimeout(() => (x.style.display = 'none'), 3500); };
  const loading = (on, t) => { L.classList.toggle('on', !!on); L.children[1].textContent = t || 'عم نجهّز الحلقة…'; if (on) setTimeout(() => D.getElementById('sy-cancel').focus(), 50); };
  D.getElementById('sy-cancel').onclick = () => { A && A.cancel && A.cancel(); loading(false); };

  function getSer(id) {
    if (mem[id]) return Promise.resolve(mem[id]);
    const c = J('gd-s-' + id, null);
    const net = srcSer(id).then((j) => { if (j && j.seasons) { mem[id] = j; S('gd-s-' + id, j); } return j; });
    if (c) { mem[id] = c; net.catch(() => {}); return Promise.resolve(c); }
    return net;
  }

  const pend = {}, EPN = /(?:الحلق[ةه]?|حلق[ةه]|episode|ep)\s*(?:رقم\s*)?(\d{1,4})/i;
  W.__mtkList = (pl, arr) => { const f = pend[pl]; delete pend[pl]; if (f) f(arr); };
  function fresh(id) {
    const sj = mem[id], x = byId(id);
    if (x && x.xt) return Promise.resolve(false);
    if (!A || !A.list || !sj || !x || (sj.fr && Date.now() - sj.fr < 9e5)) return Promise.resolve(false);
    const se = sj.seasons[sj.seasons.length - 1];
    if (!se || !se.pl) return Promise.resolve(false);
    return new Promise((res) => {
      const t = setTimeout(() => { delete pend[se.pl]; res(false); }, 25000);
      pend[se.pl] = (arr) => {
        clearTimeout(t); sj.fr = Date.now();
        if (!arr || !arr.length) return res(false);
        const ids = new Set(), ns = new Set(); sj.seasons.forEach((z) => z.eps.forEach((e) => ids.add(e.id))); se.eps.forEach((e) => ns.add(e.n));
        let mx = se.eps.reduce((a, e) => Math.max(a, e.n), 0), add = 0;
        arr.forEach((v) => {
          if (!v.id || ids.has(v.id) || (v.d && v.d < 300) || /\[(private|deleted)/i.test(v.t || '')) return;
          const m = EPN.exec(v.t || ''); let n = m ? +m[1] : mx + 1;
          if (ns.has(n)) return;
          ns.add(n); ids.add(v.id); mx = Math.max(mx, n); add++;
          se.eps.push({ n, id: v.id, d: v.d || 0, nw: 1 });
        });
        if (add) { se.eps.sort((a, b) => a.n - b.n); x.ne = sj.seasons.reduce((a, b) => a + b.eps.length, 0); }
        S('gd-s-' + id, sj); res(add > 0);
      };
      try { A.list(se.pl); } catch (e) { clearTimeout(t); delete pend[se.pl]; res(false); }
    });
  }
  const seasonOf = (sj, s) => sj.seasons.find((x) => x.s === s) || sj.seasons[0];
  const nextOf = (sj, s, n) => {
    const se = seasonOf(sj, s), i = se.eps.findIndex((e) => e.n === n);
    if (i >= 0 && i + 1 < se.eps.length) return { s: se.s, e: se.eps[i + 1] };
    const k = sj.seasons.indexOf(se);
    return k + 1 < sj.seasons.length ? { s: sj.seasons[k + 1].s, e: sj.seasons[k + 1].eps[0] } : null;
  };
  const sLabel = (sj, s) => sj.seasons.length > 1 ? 'ج' + s + ' • ' : '';

  const inList = (id) => list.indexOf(id) >= 0;
  const toggle = (id) => { list = inList(id) ? list.filter((x) => x !== id) : [id].concat(list); S('gd-l', list); toast(inList(id) ? 'انضاف لقائمتي' : 'انشال من قائمتي'); };

  function play(sj, s, e) {
    if (!sj || !e) return;
    const k = key(sj.id, s, e.n), p = prog[k], d = (p && p.d) || e.d;
    const st = p && d && p.p < d - 60 ? p.p : 0;
    cur = { sj, s, e }; const nx = nextOf(sj, s, e.n);
    last[sj.id] = { s, n: e.n, t: Date.now() }; S('gd-last', last);
    if (!prog[k]) { prog[k] = { p: 0, d: e.d, t: Date.now() }; S('gd-p', prog); }
    const title = sj.name + ' - ' + sLabel(sj, s) + 'الحلقة ' + e.n;
    if (sj.xt) { const u = xtUrl(sj, e); if (A && A.playUrl) A.playUrl(u, k, sj.mv ? sj.name : title, st, nx ? sLabel(sj, nx.s) + 'الحلقة ' + nx.e.n : ''); else W.open(u, '_blank'); return; }
    if (A && A.play) { loading(true); A.play(e.id, k, title, st, nx ? sLabel(sj, nx.s) + 'الحلقة ' + nx.e.n : ''); }
    else W.open('https://www.youtube.com/watch?v=' + e.id + (st ? '&t=' + st : ''), '_blank');
  }
  function resume(id) {
    loading(true, 'عم نجيب الحلقات…');
    getSer(id).then((sj) => fresh(id).then(() => sj)).then((sj) => {
      loading(false);
      const l = last[id]; if (!l) return play(sj, sj.seasons[0].s, sj.seasons[0].eps[0]);
      const se = seasonOf(sj, l.s), e = se.eps.find((x) => x.n === l.n) || se.eps[0];
      if (pctK(key(id, se.s, e.n), e.d) >= 92) { const nx = nextOf(sj, se.s, e.n); if (nx) return play(sj, nx.s, nx.e); }
      play(sj, se.s, e);
    }).catch(() => { loading(false); toast('ما قدرت جيب الحلقات، جرّب كمان مرة'); });
  }
  W.__mtkSetPos = (k, p, d) => {
    loading(false); if (!k) return;
    prog[k] = { p: +p || 0, d: +d || (prog[k] || {}).d || 0, t: Date.now() }; S('gd-p', prog);
    const a = k.split('.'); if (a.length === 3) { last[a[0]] = { s: +a[1], n: +a[2], t: Date.now() }; S('gd-last', last); }
  };
  W.__mtkNext = () => { const nx = cur && nextOf(cur.sj, cur.s, cur.e.n); if (nx) play(cur.sj, nx.s, nx.e); else render(); };
  W.__mtkDone = () => { loading(false); const a = D.activeElement; const sel = a && a.dataset && (a.dataset.ep ? '[data-ep="' + a.dataset.ep + '"]' : a.dataset.sid ? '[data-sid="' + a.dataset.sid + '"]' : ''); render(); if (sel) { const b = M.querySelector(sel); if (b) b.focus(); } };
  W.__mtkErr = (m) => { loading(false); toast('ما اشتغلت الحلقة، جرّب كمان مرة'); if (m) console.log('gold err', m); };
  W.__mtkBack = () => {
    if (L.classList.contains('on')) { A && A.cancel && A.cancel(); loading(false); return true; }
    if (back.length) { const b = back.pop(); view = b.v; ser = b.ser; sea = b.sea; render(); W.scrollTo(0, b.y || 0); focusFirst(b.sel); return true; }
    if (view !== 'home') { go('home'); return true; }
    return false;
  };

  const sCard = (x, o) => {
    o = o || {};
    const l = last[x.id];
    return '<button class="cd f' + (x.xt ? ' po' : '') + '" data-sid="' + x.id + '"><div class="im"><img loading="lazy" src="' + th(x.img) + '">'
      + (o.cw && l ? '<span class="n">' + (x.ns > 1 ? 'ج' + l.s + ' ' : '') + 'ح' + l.n + '</span><span class="bar"><i style="width:' + pctK(key(x.id, l.s, l.n)) + '%"></i></span>' : '')
      + '</div><div class="t"><b>' + esc(x.name) + '</b>' + cnt(x) + '</div></button>';
  };
  const row = (t, arr, o, more) => arr.length ? '<div class="row"><h3>' + t + (more != null ? '<button class="more f" data-cg="' + more + '">عرض الكل ‹</button>' : '') + '</h3><div class="sc">' + arr.map((x) => sCard(x, o)).join('') + '</div></div>' : '';
  const cwList = () => Object.keys(last).sort((a, b) => last[b].t - last[a].t).map(byId).filter(Boolean);
  const topList = () => cat.series.filter(inSec).sort((a, b) => (b.v || 0) - (a.v || 0));

  function heroList() {
    const out = [], add = (x, tag) => { if (x && !out.some((y) => y.x.id === x.id)) out.push({ x, tag }); };
    cwList().slice(0, 2).forEach((x) => add(x, 'كمّل المشاهدة'));
    topList().slice(0, 6).forEach((x) => add(x, 'الأكثر مشاهدة'));
    return out.slice(0, 6);
  }
  function hero() {
    const H = heroList(); if (!H.length) return '';
    heroI = heroI % H.length; const h = H[heroI], x = h.x, l = last[x.id];
    return '<div class="hero"><img src="' + th(x.img, 'maxresdefault') + '" onload="if(this.naturalWidth<=120&&!this.dataset.f){this.dataset.f=1;this.src=\'' + th(x.img, 'hqdefault') + '\'}" onerror="this.onerror=null;this.src=\'' + th(x.img, 'hqdefault') + '\'"><div class="sh"></div>'
      + '<button class="ar r f" data-hr="-1">‹</button><button class="ar l f" data-hr="1">›</button>'
      + '<div class="tx"><p>' + h.tag + '</p><h2>' + esc(x.name) + '</h2><p>' + esc(x.cat) + ' • ' + cnt(x) + (x.live ? ' • <b style="color:#E9C46A">● حلقات جديدة أول بأول</b>' : '') + '</p>'
      + '<button class="bt p f" data-pl="' + x.id + '">▶ ' + (l ? 'كمّل' : 'شاهد') + '</button>'
      + '<button class="bt f" data-sid="' + x.id + '">الحلقات</button>'
      + '<button class="bt f" data-h="' + x.id + '">' + (inList(x.id) ? '♥ بقائمتي' : '♡ قائمتي') + '</button></div></div>'
      + '<div class="dots">' + H.map((_, i) => '<i class="' + (i === heroI ? 'on' : '') + '"></i>').join('') + '</div>';
  }
  function secChips() {
    const ss = []; cat.cats.forEach((c) => { const v = (cat.secs || {})[c]; if (v && ss.indexOf(v) < 0) ss.push(v); });
    if (secF && ss.indexOf(secF) < 0) secF = '';
    return ss.length > 1 ? '<div class="chips">' + [''].concat(ss).map((v) => '<button class="chip f' + (v === secF ? ' on' : '') + '" data-sec="' + esc(v) + '">' + (v ? esc(v) : 'الكل') + '</button>').join('') + '</div>' : '';
  }
  function home() {
    const top = topList().slice(0, 10);
    return secChips() + hero() + row('تابع المشاهدة', cwList().slice(0, 20), { cw: 1 })
      + (top.length ? '<div class="row top"><h3>الأعلى مشاهدة</h3><div class="sc">' + top.map((x, i) => '<button class="cd f" data-sid="' + x.id + '"><span class="rk">' + (i + 1) + '</span><div class="im"><img loading="lazy" src="' + th(x.img) + '"></div></button>').join('') + '</div></div>' : '')
      + row('أُضيف حديثاً', cat.series.filter((x) => inSec(x) && x.add && x.add >= cat.d30).sort((a, b) => (b.add > a.add ? 1 : -1)).slice(0, 20))
      + row('قائمتي', list.map(byId).filter(Boolean))
      + cat.cats.map((c, i) => secF && (cat.secs || {})[c] !== secF ? '' : row(c, cat.series.filter((x) => x.cat === c).sort((a, b) => (b.v || 0) - (a.v || 0)).slice(0, 20), {}, i)).join('');
  }
  function catsView() {
    cg = Math.min(cg, Math.max(0, cat.cats.length - 1));
    const c = cat.cats[cg];
    return '<div class="chips">' + cat.cats.map((n, i) => '<button class="chip f' + (i === cg ? ' on' : '') + '" data-cg="' + i + '">' + esc(n) + '</button>').join('') + '</div>'
      + '<div class="grid">' + cat.series.filter((x) => x.cat === c).map((x) => sCard(x)).join('') + '</div>';
  }
  function listView() {
    const my = list.map(byId).filter(Boolean);
    return my.length ? '<div class="row"><h3>قائمتي</h3></div><div class="grid">' + my.map((x) => sCard(x)).join('') + '</div>' : '<div class="emp">قائمتك فاضية. افتح أي مسلسل واكبس ♡ ليضاف هون.</div>';
  }
  function findView() {
    const n = norm(q);
    const r = n ? cat.series.filter((x) => norm(x.name).indexOf(n) >= 0).slice(0, 60) : [];
    return '<div class="srch"><input class="f" id="sy-q" type="search" placeholder="اسم الفيلم أو المسلسل" value="' + esc(q) + '"></div>'
      + (r.length ? '<div class="grid">' + r.map((x) => sCard(x)).join('') + '</div>' : '<div class="emp">' + (q ? 'ما لقيت شي بهالاسم' : 'اكتب اسم الفيلم أو المسلسل') + '</div>');
  }
  function serView() {
    const x = byId(ser), sj = mem[ser];
    if (!x) return '<div class="emp">المسلسل مش موجود</div>';
    const l = last[x.id];
    let h = '<div class="sh2"><img src="' + th(x.img, 'hqdefault') + '"><div class="tx"><h2>' + esc(x.name) + '</h2><p>' + esc(x.cat) + ' • ' + cnt(x) + (x.live ? ' • <b style="color:#E9C46A">● حلقات جديدة أول بأول</b>' : '') + '</p>' + (x.ov ? '<p style="font-size:13px;opacity:.85;line-height:1.6">' + esc(x.ov) + '</p>' : '')
      + '<button class="bt p f" data-pl="' + x.id + '">▶ ' + (x.kind === 'movie' ? (l ? 'كمّل الفيلم' : 'شاهد الفيلم') : l ? 'كمّل ' + (x.ns > 1 ? 'ج' + l.s + ' ' : '') + 'ح' + l.n : 'شاهد من الأول') + '</button>'
      + '<button class="bt f" data-h="' + x.id + '">' + (inList(x.id) ? '♥ بقائمتي' : '♡ قائمتي') + '</button></div></div>';
    if (!sj) return h + '<div class="emp">عم نجيب الحلقات…</div>';
    if (sj.mv) return h;
    const se = seasonOf(sj, sea);
    if (sj.seasons.length > 1) h += '<div class="chips">' + sj.seasons.map((s) => '<button class="chip f' + (s === se ? ' on' : '') + '" data-se="' + s.s + '">الموسم ' + (SN[s.s] || s.s) + '</button>').join('') + '</div>';
    return h + '<div class="grid">' + se.eps.map((e) => {
      const k = key(x.id, se.s, e.n), p = pctK(k, e.d);
      return '<button class="cd f" data-ep="' + se.s + '.' + e.n + '"><div class="im"><img loading="lazy" src="' + th(e.img || e.id) + '"><span class="n">' + e.n + '</span>'
        + (p >= 92 ? '<span class="ok">✓</span>' : p > 0 ? '<span class="bar"><i style="width:' + p + '%"></i></span>' : '')
        + (e.nw ? '<span class="ok" style="background:#E9B949;left:auto;right:6px;top:34px">جديد</span>' : '') + '</div><div class="t"><b>الحلقة ' + e.n + '</b>' + dur(e.d) + '</div></button>';
    }).join('') + '</div>';
  }
  function render() {
    M.innerHTML = view === 'ser' ? serView() : view === 'cats' ? catsView() : view === 'list' ? listView() : view === 'find' ? findView() : home();
    D.querySelectorAll('#sy-nav button').forEach((b) => b.classList.toggle('on', b.dataset.v === view));
    const i = D.getElementById('sy-q');
    if (i) i.oninput = () => { q = i.value; const pos = i.selectionStart; render(); const j = D.getElementById('sy-q'); j.focus(); try { j.setSelectionRange(pos, pos); } catch (e) {} };
  }
  function focusFirst(sel) { if (!TV) return; const f = (sel && M.querySelector(sel)) || M.querySelector('.f') || D.querySelector('#sy-nav .on'); if (f) f.focus(); }
  function go(v) { back = []; view = v; render(); W.scrollTo(0, 0); focusFirst(); }
  function openSer(id) {
    const a = D.activeElement;
    back.push({ v: view, ser, sea, y: W.scrollY, sel: a && a.dataset && a.dataset.sid ? '[data-sid="' + a.dataset.sid + '"]' : '' });
    tmdb(byId(id));
    view = 'ser'; ser = id; sea = (last[id] && last[id].s) || 1; render(); W.scrollTo(0, 0); focusFirst('.bt.p');
    const rr = () => { if (view === 'ser' && ser === id) { const a2 = D.activeElement, ae = a2 && a2.dataset && (a2.dataset.pl ? '.bt.p' : a2.dataset.ep ? '[data-ep="' + a2.dataset.ep + '"]' : a2.dataset.se ? '[data-se="' + a2.dataset.se + '"]' : ''); render(); if (ae) focusFirst(ae); } };
    getSer(id).then(() => { rr(); return fresh(id); }).then((ch) => { if (ch) { rr(); toast('وصلت حلقات جديدة'); } }).catch(() => toast('ما قدرت جيب الحلقات، جرّب كمان مرة'));
  }

  D.addEventListener('click', (ev) => {
    const t = ev.target.closest('button'); if (!t) return;
    const d = t.dataset;
    if (d.v) return go(d.v);
    if (d.h) { toggle(d.h); render(); const b = M.querySelector('[data-h="' + d.h + '"]'); if (b) b.focus(); return; }
    if (d.sec != null) { secF = d.sec; S('gd-sec', secF); render(); const b = M.querySelector('[data-sec].on'); if (b) b.focus(); return; }
    if (d.cg != null) { cg = +d.cg; S('gd-cg', cg); if (view !== 'cats') go('cats'); else { render(); const b = M.querySelector('.chip.on'); if (b) b.focus(); } return; }
    if (d.hr) { const n = heroList().length; heroI = (heroI + n + +d.hr) % n; heroT = Date.now(); render(); const b = M.querySelector('[data-hr="' + d.hr + '"]'); if (b) b.focus(); return; }
    if (d.se) { sea = +d.se; render(); const b = M.querySelector('.chip.on'); if (b) b.focus(); return; }
    if (d.pl) return resume(d.pl);
    if (d.ep) { const sj = mem[ser]; if (!sj) return; const [s, n] = d.ep.split('.').map(Number); const se = seasonOf(sj, s); return play(sj, se.s, se.eps.find((e) => e.n === n)); }
    if (d.sid) return openSer(d.sid);
  });

  const vis = (e) => e.offsetParent !== null || getComputedStyle(e).position === 'fixed';
  function move(dx, dy) {
    const a = D.activeElement && D.activeElement.classList && D.activeElement.classList.contains('f') ? D.activeElement : null;
    const pool = [...D.querySelectorAll(L.classList.contains('on') ? '#sy-load .f' : '.f')].filter(vis);
    if (!a) { const f = M.querySelector('.f') || pool[0]; if (f) f.focus(); return; }
    const r = a.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    let best = null, bs = 1e12;
    for (const e of pool) {
      if (e === a) continue;
      const q2 = e.getBoundingClientRect(), x = q2.left + q2.width / 2, y = q2.top + q2.height / 2, ex = x - cx, ey = y - cy;
      if (dx && (Math.sign(ex) !== dx || Math.abs(ex) < 8)) continue;
      if (dy && (Math.sign(ey) !== dy || Math.abs(ey) < 8)) continue;
      const s = dx ? Math.abs(ex) + Math.abs(ey) * 4 : Math.abs(ey) * 2 + Math.abs(ex);
      if (s < bs) { bs = s; best = e; }
    }
    if (best) { best.focus({ preventScroll: true }); best.scrollIntoView({ block: 'center', inline: 'center', behavior: 'smooth' }); }
    else if (dy < 0) W.scrollTo({ top: 0, behavior: 'smooth' });
  }
  D.addEventListener('keydown', (ev) => {
    const k = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }[ev.key];
    if (!k) return;
    if (D.activeElement && D.activeElement.tagName === 'INPUT' && k[1] === 0) return;
    ev.preventDefault(); move(k[0], k[1]);
  });

  setInterval(() => { if (view === 'home' && !L.classList.contains('on') && Date.now() - heroT > 6000) { const a = D.activeElement; if (a && a.closest && a.closest('.hero')) return; heroI++; const h = M.querySelector('.hero'); if (h) { const t = D.createElement('div'); t.innerHTML = hero(); h.nextElementSibling && h.nextElementSibling.remove(); h.replaceWith(...t.childNodes); } } }, 6000);

  function mergeYT() {
    const ss = CFG.sources || [];
    return Promise.all(ss.map((s) => fetch(ROOT + s.k + '/cat.json?h=' + Math.floor(Date.now() / 36e5)).then((r) => r.json()).catch(() => null))).then((rs) => {
      const cats = [], secs = {}, series = []; let d30 = '';
      ss.forEach((s, i) => {
        const r = rs[i] && rs[i].series ? rs[i] : null;
        const cs = r ? r.cats : cat.cats.filter((c) => (cat.secs || {})[c] === s.sec);
        const sr = r ? r.series.map((x) => Object.assign({}, x, { src: s.k, sec: s.sec })) : cat.series.filter((x) => x.src === s.k);
        cs.forEach((c) => { if (!bad(c) && cats.indexOf(c) < 0) { cats.push(c); secs[c] = s.sec; } });
        sr.forEach((x) => { if (secs[x.cat] === s.sec && !bad(x.name)) series.push(x); });
        if (r && r.d30 && (!d30 || r.d30 < d30)) d30 = r.d30;
      });
      return { cats, secs, d30: d30 || cat.d30, series };
    });
  }
  function loadXT(sv, si) {
    const P = (a) => xapi(sv, a).catch(() => null);
    return Promise.all([P('get_vod_categories'), P('get_vod_streams'), P('get_series_categories'), P('get_series')]).then(([vc, vs, sc, ss]) => {
      if (!Array.isArray(vs) && !Array.isArray(ss)) throw new Error('xtream down');
      const cats = [], secs = {}, series = [];
      const cmap = (arr, sec) => { const m = {}; (Array.isArray(arr) ? arr : []).forEach((c) => { const n = String(c.category_name || '').trim(); if (n && !bad(n)) { m[c.category_id] = n; if (cats.indexOf(n) < 0) { cats.push(n); secs[n] = sec; } } }); return m; };
      const mv = cmap(vc, 'أفلام'), sr = cmap(sc, 'مسلسلات');
      const add = (v, kind, c, sid) => {
        if (!c || +v.is_adult === 1 || bad(v.name)) return;
        series.push({ id: 'x' + si + kind[0] + sid, name: String(v.name || '').trim(), cat: c, sec: kind === 'movie' ? 'أفلام' : 'مسلسلات', kind, img: (kind === 'movie' ? v.stream_icon : v.cover) || '', v: Math.round((+(v.rating_5based || v.rating) || 0) * 1e5), add: day(kind === 'movie' ? v.added : v.last_modified), xt: { sv: si, kind, sid, ext: v.container_extension } });
      };
      (Array.isArray(vs) ? vs : []).forEach((v) => add(v, 'movie', mv[v.category_id], v.stream_id));
      (Array.isArray(ss) ? ss : []).forEach((v) => add(v, 'series', sr[v.category_id], v.series_id));
      const used = new Set(series.map((x) => x.cat));
      return { cats: cats.filter((c) => used.has(c)), secs, series };
    });
  }
  function refresh() {
    fetch(BASE + 'config.json?h=' + Math.floor(Date.now() / 36e5)).then((r) => r.json()).then((c) => { if (c && c.sources) { CFG = c; S('gd-cfg', c); } }).catch(() => {})
      .then(() => Promise.all([mergeYT()].concat((CFG.xtream || []).map((sv, i) => loadXT(sv, i).catch(() => null)))))
      .then(([y, ...xs]) => {
        const j = { cats: y.cats.slice(), secs: Object.assign({}, y.secs), d30: y.d30, series: y.series.slice() };
        (CFG.xtream || []).forEach((sv, i) => {
          const old = cat.series.filter((x) => x.xt && x.xt.sv === i);
          const r = xs[i] || { cats: cat.cats.filter((c) => old.some((x) => x.cat === c)), secs: cat.secs || {}, series: old };
          r.cats.forEach((c) => { if (j.cats.indexOf(c) < 0) { j.cats.push(c); j.secs[c] = r.secs[c]; } });
          j.series = j.series.concat(r.series);
        });
        if (!j.series.length) return;
        const ch = JSON.stringify([j.cats, j.series.map((x) => x.id + x.ne + x.cat)]) !== JSON.stringify([cat.cats, cat.series.map((x) => x.id + x.ne + x.cat)]);
        cat = j; S('gd-cat', j);
        if (ch && view === 'home' && !(D.activeElement && D.activeElement.closest && D.activeElement.closest('#sy-main'))) render();
      }).catch(() => {});
  }
  refresh(); setInterval(refresh, 6 * 36e5);
  render();
  if (TV) setTimeout(() => { const f = M.querySelector('.hero .bt.p') || M.querySelector('.f'); if (f) f.focus(); }, 100);
})();
