// ==UserScript==
// @name         XCONN WADI
// @namespace    https://abormze.github.io/MTK-MEDIA
// @version      1.0.0
// @description  XCONN وادي الذئاب - الجزء الأول والكمين، كل الحلقات، تابع المشاهدة، قائمتي، الحلقة الجاية، بدون إعلانات
// @match        https://abormze.github.io/MTK-MEDIA/xconn/wadi/*
// @run-at       document-end
// @grant        none
// @downloadURL  https://abormze.github.io/MTK-MEDIA/xconn/xconn-wadi.user.js
// @updateURL    https://abormze.github.io/MTK-MEDIA/xconn/xconn-wadi.user.js
// ==/UserScript==
(function MTKWADI() {
  'use strict';
  if (window.__wd) return; window.__wd = 1;
  const D = document, W = window, A = W.MTKApp;
  const CAT = 'https://abormze.github.io/MTK-MEDIA/xconn/wadi/cat.json';
  const J = (k, d) => { try { const v = JSON.parse(localStorage.getItem(k)); return v == null ? d : v; } catch (e) { return d; } };
  const S = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
  const cat0 = J('wd-cat', null), cat1 = W.__CAT;
  let eps = ((cat0 && cat1 ? (cat0.eps.length >= cat1.eps.length ? cat0 : cat1) : cat0 || cat1) || { eps: [] }).eps;
  const prog = J('wd-p', {}); let list = J('wd-l', []);
  const TV = !!(A && A.tv && A.tv());
  const byN = (n) => eps.find((e) => e.n === n);
  const th = (e, q) => 'https://i.ytimg.com/vi/' + e.id + '/' + (q || 'mqdefault') + '.jpg';
  const dur = (s) => { s = s || 0; const h = (s / 3600) | 0, m = ((s % 3600) / 60) | 0; return h ? h + ' س ' + m + ' د' : m + ' د'; };
  const pct = (e) => { const p = prog[e.n]; const d = (p && p.d) || e.d; return p && d ? Math.min(100, (p.p / d) * 100) : 0; };
  const done = (e) => pct(e) >= 92;
  const nextE = (e) => { const i = eps.indexOf(e); return i >= 0 ? eps[i + 1] : null; };
  const num = (e) => e.m || e.n;
  const lab = (e) => (e.p && e.p !== 'وادي الذئاب الكمين' ? 'ج1 • ' : '') + 'الحلقة ' + num(e);
  const part = (e) => e.p || 'وادي الذئاب الكمين';
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  const css = `
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
  html,body{margin:0;background:#0A0A0D;color:#eee;font-family:system-ui,"Segoe UI",Tahoma,sans-serif;overflow-x:hidden}
  body{padding-bottom:72px}
  #wd-top{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:10px;padding:10px 14px;background:linear-gradient(#0A0A0D,#0A0A0Dee 70%,#0A0A0D00)}
  #wd-top .lg{font-weight:900;font-size:20px;letter-spacing:.5px}
  #wd-top .lg b{color:#C8102E}#wd-top .lg span{color:#E9C46A}
  .hero{position:relative;margin:0 12px 6px;border-radius:14px;overflow:hidden;aspect-ratio:16/9;max-height:62vh;width:calc(100% - 24px);background:#151518}
  .hero img{width:100%;height:100%;object-fit:cover;display:block}
  .hero .sh{position:absolute;inset:0;background:linear-gradient(0deg,#0A0A0D 0%,#0A0A0Dcc 22%,transparent 60%)}
  .hero .tx{position:absolute;bottom:14px;right:16px;left:16px}
  .hero h2{margin:0 0 4px;font-size:clamp(20px,5vw,34px)}
  .hero p{margin:0 0 10px;color:#bbb;font-size:13px}
  .hero .ar{position:absolute;top:40%;background:#000a;border:0;color:#fff;width:38px;height:38px;border-radius:50%;font-size:20px}
  .hero .ar.l{left:8px}.hero .ar.r{right:8px}
  .dots{display:flex;gap:5px;justify-content:center;margin:4px 0 8px}.dots i{width:7px;height:7px;border-radius:50%;background:#444}.dots i.on{background:#C8102E;width:18px;border-radius:4px}
  .bt{border:0;border-radius:8px;padding:10px 16px;font-size:15px;font-weight:700;margin-left:6px;color:#fff;background:#ffffff26}
  .bt.p{background:#C8102E}
  .row{margin:10px 0 4px}.row h3{margin:0 14px 8px;font-size:17px}
  .sc{display:flex;gap:10px;overflow-x:auto;padding:4px 14px 10px;scroll-snap-type:x proximity;scrollbar-width:none}.sc::-webkit-scrollbar{display:none}
  .cd{flex:0 0 auto;width:clamp(150px,42vw,260px);border:0;padding:0;background:#151518;color:#eee;border-radius:10px;overflow:hidden;text-align:right;position:relative;scroll-snap-align:start;font:inherit}
  .cd .im{position:relative;aspect-ratio:16/9;background:#222}.cd img{width:100%;height:100%;object-fit:cover;display:block}
  .cd .n{position:absolute;top:6px;right:6px;background:#000c;color:#E9C46A;font-weight:900;padding:2px 8px;border-radius:6px;font-size:13px}
  .cd .ok{position:absolute;top:6px;left:6px;background:#1f9d55;color:#fff;padding:1px 6px;border-radius:6px;font-size:12px}
  .cd .bar{position:absolute;bottom:0;right:0;left:0;height:4px;background:#ffffff33}.cd .bar i{display:block;height:100%;background:#C8102E}
  .cd .t{padding:7px 9px;font-size:13px;display:flex;justify-content:space-between;color:#bbb}
  .cd .t b{color:#fff}
  .top .cd{width:clamp(190px,55vw,320px);display:flex;align-items:center;background:none}
  .top .rk{font-size:clamp(60px,16vw,110px);font-weight:900;color:#0A0A0D;-webkit-text-stroke:2px #E9C46A;line-height:1;width:44%;text-align:center}
  .top .im{width:56%;border-radius:8px;overflow:hidden}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(clamp(150px,44vw,240px),1fr));gap:10px;padding:4px 14px}
  .grid .cd{width:auto}
  .hrt{position:absolute;bottom:8px;left:6px;border:0;background:#000b;color:#fff;border-radius:50%;width:32px;height:32px;font-size:16px;z-index:2}
  .hrt.on{color:#C8102E}
  .cw{position:relative}
  .chips{display:flex;gap:8px;overflow-x:auto;padding:6px 14px 10px;scrollbar-width:none}.chips::-webkit-scrollbar{display:none}
  .chip{flex:0 0 auto;border:1px solid #333;background:#151518;color:#ddd;border-radius:18px;padding:8px 14px;font-size:14px}
  .chip.on{background:#C8102E;border-color:#C8102E;color:#fff}
  #wd-nav{position:fixed;bottom:0;right:0;left:0;z-index:6;display:flex;background:#0A0A0Df2;border-top:1px solid #222;padding-bottom:env(safe-area-inset-bottom)}
  #wd-nav button{flex:1;border:0;background:none;color:#999;padding:9px 0 8px;font-size:12px;font:inherit;font-size:12px}
  #wd-nav button i{display:block;font-style:normal;font-size:20px}
  #wd-nav button.on{color:#E9C46A}
  .srch{margin:6px 14px 10px;display:flex;gap:8px}.srch input{flex:1;background:#151518;border:1px solid #333;color:#fff;border-radius:10px;padding:12px;font-size:17px}
  .emp{color:#888;text-align:center;padding:40px 20px}
  #wd-load{position:fixed;inset:0;z-index:20;background:#000d;display:none;align-items:center;justify-content:center;flex-direction:column;gap:14px;font-size:16px}
  #wd-load.on{display:flex}#wd-load i{width:46px;height:46px;border:4px solid #333;border-top-color:#C8102E;border-radius:50%;animation:wdr 1s linear infinite}
  @keyframes wdr{to{transform:rotate(360deg)}}
  #wd-toast{position:fixed;bottom:90px;left:50%;transform:translateX(-50%);background:#222;color:#fff;padding:10px 18px;border-radius:20px;z-index:30;display:none;font-size:14px}
  .f:focus{outline:3px solid #E9C46A;outline-offset:2px;z-index:3}
  .cd.f:focus{transform:scale(1.04)}
  ${TV ? 'body{padding-bottom:0}#wd-nav{position:static;background:none;border:0;gap:6px;margin-right:auto}#wd-nav button{flex:0 0 auto;padding:6px 16px}#wd-nav button i{display:inline;margin-left:6px;font-size:16px}.cd{width:230px}.top .cd{width:300px}.grid{grid-template-columns:repeat(auto-fill,minmax(220px,1fr))}.hero{max-height:52vh}' : ''}
  `;
  D.head.insertAdjacentHTML('beforeend', '<style>' + css + '</style>');
  D.body.innerHTML = '<div id="wd-top"><div class="lg"><b>XCONN</b> <span>وادي الذئاب</span></div></div>'
    + '<div id="wd-main"></div>'
    + '<div id="wd-nav"><button class="f" data-v="home"><i>⌂</i>الرئيسية</button><button class="f" data-v="eps"><i>▦</i>الحلقات</button><button class="f" data-v="list"><i>♥</i>قائمتي</button><button class="f" data-v="find"><i>⌕</i>بحث</button></div>'
    + '<div id="wd-load"><i></i><div>عم نجهّز الحلقة…</div><button class="bt f" id="wd-cancel">إلغاء</button></div><div id="wd-toast"></div>';
  if (TV) D.getElementById('wd-top').appendChild(D.getElementById('wd-nav'));
  const M = D.getElementById('wd-main'), L = D.getElementById('wd-load');
  let view = 'home', page = J('wd-pg', 0), heroI = 0, heroT = 0, cur = null, q = '';

  const toast = (t) => { const x = D.getElementById('wd-toast'); x.textContent = t; x.style.display = 'block'; clearTimeout(toast.t); toast.t = setTimeout(() => (x.style.display = 'none'), 3500); };
  const loading = (on) => { L.classList.toggle('on', !!on); if (on) setTimeout(() => D.getElementById('wd-cancel').focus(), 50); };
  D.getElementById('wd-cancel').onclick = () => { A && A.cancel && A.cancel(); loading(false); };

  const inList = (n) => list.indexOf(n) >= 0;
  const toggle = (n) => { list = inList(n) ? list.filter((x) => x !== n) : [n].concat(list); S('wd-l', list); toast(inList(n) ? 'انضافت لقائمتي' : 'انشالت من قائمتي'); };
  const last = () => { let b = null; for (const k in prog) if (!b || prog[k].t > b.t) b = Object.assign({ n: +k }, prog[k]); return b; };
  const resumeEp = () => { const l = last(); if (!l) return eps[0]; const e = byN(l.n); return e && !done(e) ? e : nextE(e) || e; };

  function play(e) {
    if (!e) return;
    const p = prog[e.n]; const d = (p && p.d) || e.d;
    const st = p && d && p.p < d - 60 ? p.p : 0;
    cur = e; const nx = nextE(e);
    if (!prog[e.n]) { prog[e.n] = { p: 0, d: e.d, t: Date.now() }; S('wd-p', prog); }
    else { prog[e.n].t = Date.now(); S('wd-p', prog); }
    if (A && A.play) { loading(true); A.play(e.id, String(e.n), part(e) + ' - الحلقة ' + num(e), st, nx ? lab(nx) : ''); }
    else W.open('https://www.youtube.com/watch?v=' + e.id + (st ? '&t=' + st : ''), '_blank');
  }
  W.__mtkSetPos = (k, p, d) => { loading(false); const n = +k; if (!n) return; prog[n] = { p: +p || 0, d: +d || (byN(n) || {}).d || 0, t: Date.now() }; S('wd-p', prog); };
  W.__mtkNext = () => { const e = cur && nextE(cur); if (e) play(e); else render(); };
  W.__mtkDone = () => { loading(false); const a = D.activeElement; const id = a && a.dataset && a.dataset.n; render(); if (id) { const b = M.querySelector('.cd[data-n="' + id + '"]'); if (b) b.focus(); } };
  W.__mtkErr = (m) => { loading(false); toast('ما اشتغلت الحلقة، جرّب كمان مرة'); if (m) console.log('wadi err', m); };
  W.__mtkBack = () => {
    if (L.classList.contains('on')) { A && A.cancel && A.cancel(); loading(false); return true; }
    if (view !== 'home') { go('home'); return true; }
    return false;
  };

  const card = (e, o) => {
    o = o || {};
    const p = pct(e);
    return '<div class="cw"><button class="cd f" data-n="' + e.n + '"><div class="im"><img loading="lazy" src="' + th(e) + '"><span class="n">' + num(e) + '</span>'
      + (done(e) ? '<span class="ok">✓</span>' : '') + (p > 0 && !done(e) ? '<span class="bar"><i style="width:' + p + '%"></i></span>' : '')
      + '</div><div class="t"><b>' + lab(e) + '</b><span>' + dur(e.d) + '</span></div></button>'
      + (o.heart ? '<button class="hrt f' + (inList(e.n) ? ' on' : '') + '" data-h="' + e.n + '">' + (inList(e.n) ? '♥' : '♡') + '</button>' : '') + '</div>';
  };
  const row = (t, arr, o) => arr.length ? '<div class="row"><h3>' + t + '</h3><div class="sc">' + arr.map((e) => card(e, o)).join('') + '</div></div>' : '';

  function heroList() {
    const out = [], add = (e, tag) => { if (e && !out.some((x) => x.e.n === e.n)) out.push({ e, tag }); };
    const l = last(); if (l) add(resumeEp(), 'كمّل المشاهدة');
    add(eps[0], 'من البداية');
    eps.slice().sort((a, b) => b.v - a.v).slice(0, 3).forEach((e) => add(e, 'الأكثر مشاهدة'));
    add(eps[eps.length - 1], 'آخر حلقة');
    return out.slice(0, 6);
  }
  function hero() {
    const H = heroList(); if (!H.length) return '';
    heroI = heroI % H.length; const h = H[heroI], e = h.e;
    const p = prog[e.n], st = p && p.p > 30 && !done(e);
    return '<div class="hero"><img src="' + th(e, 'maxresdefault') + '" onerror="this.onerror=null;this.src=\'' + th(e, 'hqdefault') + '\'"><div class="sh"></div>'
      + '<button class="ar r f" data-hr="-1">‹</button><button class="ar l f" data-hr="1">›</button>'
      + '<div class="tx"><p>' + h.tag + '</p><h2>الحلقة ' + num(e) + '</h2><p>' + part(e) + ' • ' + dur(e.d) + '</p>'
      + '<button class="bt p f" data-n="' + e.n + '">▶ ' + (st ? 'كمّل' : 'شاهد') + '</button>'
      + '<button class="bt f" data-h="' + e.n + '">' + (inList(e.n) ? '♥ بقائمتي' : '♡ قائمتي') + '</button></div></div>'
      + '<div class="dots">' + H.map((_, i) => '<i class="' + (i === heroI ? 'on' : '') + '"></i>').join('') + '</div>';
  }
  function home() {
    const cw = Object.keys(prog).map((k) => ({ n: +k, t: prog[k].t })).sort((a, b) => b.t - a.t).map((x) => byN(x.n)).filter((e) => e && !done(e) && prog[e.n].p > 20).slice(0, 15);
    const l = last(); const sug = l ? eps.slice(Math.max(0, eps.indexOf(byN(l.n)) + 1)).filter((e) => !done(e)).slice(0, 12) : eps.slice(0, 12);
    const top = eps.slice().sort((a, b) => b.v - a.v).slice(0, 10);
    const my = list.map(byN).filter(Boolean);
    return hero() + row('تابع المشاهدة', cw) + row(l ? 'الحلقات الجاية' : 'ابدأ من الأول', sug)
      + (top.length ? '<div class="row top"><h3>أعلى 10 حلقات</h3><div class="sc">' + top.map((e, i) => '<button class="cd f" data-n="' + e.n + '"><span class="rk">' + (i + 1) + '</span><div class="im"><img loading="lazy" src="' + th(e) + '"></div></button>').join('') + '</div></div>' : '')
      + row('قائمتي', my) + row('آخر الحلقات', eps.slice(-12).reverse());
  }
  function epsView() {
    const pg = []; let g = null;
    eps.forEach((e) => { if (!g || g.p !== part(e) || g.a.length >= 30) { g = { p: part(e), a: [] }; pg.push(g); } g.a.push(e); });
    page = Math.min(page, Math.max(0, pg.length - 1));
    const multi = pg.some((x) => x.p !== pg[0].p);
    let c = '<div class="chips">';
    pg.forEach((x, i) => { c += '<button class="chip f' + (i === page ? ' on' : '') + '" data-pg="' + i + '">' + (multi ? (x.p === 'وادي الذئاب الكمين' ? 'الكمين ' : 'الجزء 1 ') : '') + num(x.a[0]) + ' - ' + num(x.a[x.a.length - 1]) + '</button>'; });
    return c + '</div><div class="grid">' + (pg[page] ? pg[page].a : []).map((e) => card(e, { heart: 1 })).join('') + '</div>';
  }
  function listView() {
    const my = list.map(byN).filter(Boolean);
    return my.length ? '<div class="row"><h3>قائمتي</h3></div><div class="grid">' + my.map((e) => card(e, { heart: 1 })).join('') + '</div>' : '<div class="emp">قائمتك فاضية. اكبس ♡ على أي حلقة لتنضاف هون.</div>';
  }
  function findView() {
    const n = parseInt(String(q).replace(/[٠-٩]/g, (d) => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)), 10);
    const r = n ? eps.filter((e) => String(num(e)).startsWith(String(n))).slice(0, 40) : [];
    return '<div class="srch"><input class="f" id="wd-q" type="tel" inputmode="numeric" placeholder="رقم الحلقة (1 - ' + eps.length + ')" value="' + esc(q) + '"></div>'
      + (r.length ? '<div class="grid">' + r.map((e) => card(e, { heart: 1 })).join('') + '</div>' : '<div class="emp">' + (q ? 'ما في حلقة بهالرقم' : 'اكتب رقم الحلقة') + '</div>');
  }
  function render() {
    M.innerHTML = view === 'eps' ? epsView() : view === 'list' ? listView() : view === 'find' ? findView() : home();
    D.querySelectorAll('#wd-nav button').forEach((b) => b.classList.toggle('on', b.dataset.v === view));
    const i = D.getElementById('wd-q');
    if (i) i.oninput = () => { q = i.value; const pos = i.selectionStart; render(); const j = D.getElementById('wd-q'); j.focus(); try { j.setSelectionRange(pos, pos); } catch (e) {} };
  }
  function go(v) { view = v; render(); W.scrollTo(0, 0); const f = M.querySelector('.f') || D.querySelector('#wd-nav .on'); if (f && TV) f.focus(); }

  D.addEventListener('click', (ev) => {
    const t = ev.target.closest('button'); if (!t) return;
    if (t.dataset.v) return go(t.dataset.v);
    if (t.dataset.h) { toggle(+t.dataset.h); const f = t.dataset.h, isHero = !t.classList.contains('hrt'); render(); const b = M.querySelector((isHero ? '.bt' : '.hrt') + '[data-h="' + f + '"]'); if (b) b.focus(); return; }
    if (t.dataset.pg) { page = +t.dataset.pg; S('wd-pg', page); render(); const b = M.querySelector('.chip.on'); if (b) b.focus(); return; }
    if (t.dataset.hr) { heroI = (heroI + heroList().length + +t.dataset.hr) % heroList().length; heroT = Date.now(); render(); const b = M.querySelector('[data-hr="' + t.dataset.hr + '"]'); if (b) b.focus(); return; }
    if (t.dataset.n) play(byN(+t.dataset.n));
  });

  const vis = (e) => e.offsetParent !== null || getComputedStyle(e).position === 'fixed';
  function move(dx, dy) {
    const a = D.activeElement && D.activeElement.classList && D.activeElement.classList.contains('f') ? D.activeElement : null;
    const pool = [...D.querySelectorAll(L.classList.contains('on') ? '#wd-load .f' : '.f')].filter(vis);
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

  fetch(CAT + '?h=' + Math.floor(Date.now() / 36e5)).then((r) => r.json()).then((j) => {
    if (j && j.eps && j.eps.length >= eps.length * 0.9) { const ch = j.eps.length !== eps.length; eps = j.eps; S('wd-cat', j); if (ch && !D.activeElement.closest('#wd-main')) render(); }
  }).catch(() => {});
  render();
  if (TV) setTimeout(() => { const f = M.querySelector('.hero .bt.p') || M.querySelector('.f'); if (f) f.focus(); }, 100);
})();
