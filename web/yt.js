/* MTK web bridge: lets the YouTube-based MTK apps run in Safari / any browser (iPhone PWA). */
(function () {
  if (window.MTKApp) return;
  try {
    var ns = location.pathname.replace(/[^\/]*$/, '') + '|', SP = Storage.prototype, g0 = SP.getItem, s0 = SP.setItem, r0 = SP.removeItem;
    SP.getItem = function (k) { return g0.call(this, ns + k); };
    SP.setItem = function (k, v) { return s0.call(this, ns + k, v); };
    SP.removeItem = function (k) { return r0.call(this, ns + k); };
  } catch (e) {}
  var W = window, D = document, ov = null, pl = null, cur = null, tmr = 0, q = [];
  function api(cb) {
    if (W.YT && W.YT.Player) return cb();
    q.push(cb);
    if (D.getElementById('mtk-yt-api')) return;
    W.onYouTubeIframeAPIReady = function () { var a = q; q = []; a.forEach(function (f) { f(); }); };
    var s = D.createElement('script'); s.id = 'mtk-yt-api'; s.src = 'https://www.youtube.com/iframe_api'; D.head.appendChild(s);
  }
  function pos() { try { return [Math.floor(pl.getCurrentTime() || 0), Math.floor(pl.getDuration() || 0)]; } catch (e) { return [0, 0]; } }
  function save() { if (cur && cur.key && pl) { var p = pos(); if (p[1]) W.__mtkSetPos && W.__mtkSetPos(cur.key, p[0], p[1]); } }
  function close(next, fromPop) {
    if (!ov) return;
    save(); clearInterval(tmr);
    try { pl && pl.destroy(); } catch (e) {}
    ov.remove(); ov = pl = null; D.documentElement.style.overflow = '';
    if (!fromPop && history.state && history.state.mtkp) history.back();
    if (next) W.__mtkNext && W.__mtkNext(); else W.__mtkDone && W.__mtkDone();
  }
  W.addEventListener('popstate', function () { if (ov) close(false, true); });
  function btn(t, f) { var b = D.createElement('button'); b.textContent = t; b.style.cssText = 'background:#222;color:#fff;border:0;border-radius:10px;padding:12px 18px;font:600 16px system-ui;margin:6px'; b.onclick = f; return b; }
  function play(id, key, title, start, next) {
    if (ov) close(false);
    cur = { id: id, key: key, next: next };
    ov = D.createElement('div');
    ov.style.cssText = 'position:fixed;inset:0;z-index:2147483646;background:#000;display:flex;flex-direction:column;padding-top:env(safe-area-inset-top)';
    var bar = D.createElement('div');
    bar.style.cssText = 'display:flex;align-items:center;gap:10px;padding:8px 12px;color:#fff;font:600 15px system-ui;direction:rtl';
    var x = btn('✕', function () { close(false); }); x.style.padding = '8px 14px';
    var tt = D.createElement('div'); tt.textContent = title || ''; tt.style.cssText = 'flex:1;overflow:hidden;white-space:nowrap;text-overflow:ellipsis';
    bar.appendChild(x); bar.appendChild(tt);
    if (next) { var nb = btn('التالي ◀', function () { close(true); }); nb.style.padding = '8px 14px'; bar.appendChild(nb); }
    var box = D.createElement('div'); box.style.cssText = 'flex:1;position:relative';
    var el = D.createElement('div'); box.appendChild(el);
    ov.appendChild(bar); ov.appendChild(box); D.body.appendChild(ov);
    D.documentElement.style.overflow = 'hidden';
    history.pushState({ mtkp: 1 }, '');
    api(function () {
      if (!ov || cur.id !== id) return;
      pl = new W.YT.Player(el, {
        width: '100%', height: '100%', videoId: id, host: 'https://www.youtube-nocookie.com',
        playerVars: { autoplay: 1, start: Math.floor(start || 0), playsinline: 1, rel: 0, modestbranding: 1, hl: 'ar', cc_lang_pref: 'ar', fs: 1 },
        events: {
          onReady: function (e) { W.__mtkSetPos && W.__mtkSetPos('', 0, 0); try { e.target.playVideo(); } catch (er) {} tmr = setInterval(save, 10000); },
          onStateChange: function (e) { if (e.data === 0) close(!!next); },
          onError: function (e) {
            W.__mtkSetPos && W.__mtkSetPos('', 0, 0);
            if (e.data === 101 || e.data === 150) {
              box.innerHTML = '';
              var m = D.createElement('div'); m.style.cssText = 'color:#fff;text-align:center;font:600 17px system-ui;padding:40px 20px;direction:rtl';
              m.textContent = 'صاحب الفيديو ما بيسمح يشتغل برّا يوتيوب';
              m.appendChild(D.createElement('br'));
              m.appendChild(btn('افتح بيوتيوب', function () { save(); W.open('https://www.youtube.com/watch?v=' + id + (start ? '&t=' + Math.floor(start) : ''), '_blank'); }));
              if (next) m.appendChild(btn('الحلقة يلي بعدها', function () { close(true); }));
              box.appendChild(m);
            } else { close(false); W.__mtkErr && W.__mtkErr('unavailable'); }
          }
        }
      });
    });
  }
  W.MTKApp = {
    play: play,
    cancel: function () {},
    tv: function () { return false; }
  };
})();
