// Browser edition loader. Starts the engine worker, reports progress, then gives the interface a transport that
// hands its requests to that worker instead of a server. Nothing the visitor opens is sent over the network.
(function () {
  'use strict';
  var VERSION = '__VERSION__';
  var WORKER_SOURCE = __WORKER_SOURCE__;

  // Settings such as the theme live in memory only: this edition keeps nothing between visits.
  var memory = new Map();
  window.__nvMemory = {
    getItem: function (k) { return memory.has(k) ? memory.get(k) : null; },
    setItem: function (k, v) { memory.set(k, String(v)); },
    removeItem: function (k) { memory.delete(k); }
  };

  var $ = function (id) { return document.getElementById(id); };
  var boot = $('nv-boot'), bar = $('nv-bar'), meter = $('nv-meter'), note = $('nv-note'), strip = $('nv-strip'), about = $('nv-about');
  var started = performance.now();

  // A start that reports nothing for a while is nearly always a slow connection. Say so and offer to start again,
  // rather than leave a bar that does not move. The words go away as soon as the start moves on.
  var SLOW_AFTER = 45000, quiet = 0, slow = $('nv-slow');
  function settled() { clearTimeout(quiet); slow.hidden = true; }
  function heard() {
    if (boot.classList.contains('nv-failed')) return;
    if (!slow.hidden) $('nv-retry').hidden = true;
    settled();
    quiet = setTimeout(function () { slow.hidden = false; $('nv-retry').hidden = false; }, SLOW_AFTER);
  }
  function progress(text, fraction) {
    var pct = Math.max(2, Math.round(fraction * 100));
    note.textContent = text;
    bar.style.width = pct + '%';
    meter.setAttribute('aria-valuenow', String(pct));
    heard();
  }
  function failed(text) {
    settled();
    boot.classList.add('nv-failed');
    meter.hidden = true;
    note.textContent = text;
    $('nv-retry').hidden = false;
  }
  $('nv-retry').addEventListener('click', function () { location.reload(); });

  // The "About this edition" dialog (opened from the strip above the workspace and from the loading card).
  function openAbout() { if (about.showModal) about.showModal(); else about.setAttribute('open', ''); }
  Array.prototype.forEach.call(document.querySelectorAll('[data-nv-about]'), function (b) { b.addEventListener('click', openAbout); });
  $('nv-about-close').addEventListener('click', function () { if (about.close) about.close(); else about.removeAttribute('open'); });
  about.addEventListener('click', function (e) { if (e.target === about && about.close) about.close(); });
  Array.prototype.forEach.call(document.querySelectorAll('[data-nv-copy]'), function (b) {
    b.addEventListener('click', function () {
      var text = b.getAttribute('data-nv-copy'), done = function (ok) { b.textContent = ok ? 'Copied' : 'Select the address and copy it'; setTimeout(function () { b.textContent = 'Copy'; }, 2500); };
      try { navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(false); }); } catch (e) { done(false); }
    });
  });

  if (typeof WebAssembly !== 'object' || typeof Worker !== 'function') {
    failed('This browser cannot run the analysis engine (it needs WebAssembly and workers). Use a current Chrome, Edge, Firefox or Safari, or the desktop version.');
    return;
  }

  function engineBytes() {
    var parts = window.__NV_ENGINE__ || [], bins = [], n = 0, i, j, at = 0;
    for (i = 0; i < parts.length; i++) { var s = atob(parts[i]); bins.push(s); n += s.length; }
    var out = new Uint8Array(n);
    for (i = 0; i < bins.length; i++) { var b = bins[i]; for (j = 0; j < b.length; j++) out[at + j] = b.charCodeAt(j); at += b.length; }
    window.__NV_ENGINE__ = null;
    return out.buffer;
  }

  // ---- requests: one at a time, measurements before thumbnails ----
  var worker = null, ready = false, seq = 0, waiting = new Map(), first = [], later = [], busy = false;
  function pump() {
    if (busy || !ready) return;
    var job = first.shift() || later.shift();
    if (!job) return;
    busy = true;
    worker.postMessage(job.message, job.transfer);
  }
  function ask(message, transfer, background) {
    return new Promise(function (resolve) {
      message.id = ++seq; message.type = 'call';
      waiting.set(message.id, resolve);
      (background ? later : first).push({ message: message, transfer: transfer || [] });
      pump();
    });
  }
  var CHANGES_FILES = /^\/api\/(import|files\/rename|files\/delete|trash\/restore|trash\/empty)$/;
  function send(address, options, background) {
    var o = options || {}, u = new URL(address, 'http://engine.invalid'), method = String(o.method || 'GET').toUpperCase(), headers = {};
    if (o.headers) new Headers(o.headers).forEach(function (v, k) { headers[k] = v; });
    var body = Promise.resolve(null);
    if (o.body !== undefined && o.body !== null) {
      var packed = new Response(o.body);                       // encodes text, forms and files exactly as a network request would
      if (!headers['content-type'] && packed.headers.get('content-type')) headers['content-type'] = packed.headers.get('content-type');
      body = packed.arrayBuffer();
    }
    return body.then(function (bytes) {
      return ask({ method: method, path: u.pathname, query: u.search.slice(1), headers: headers, body: bytes }, bytes ? [bytes] : [], background);
    }).then(function (m) {
      if (method !== 'GET' && m.status < 400 && CHANGES_FILES.test(u.pathname)) filesChanged();
      var empty = m.status === 204 || m.status === 205 || m.status === 304;
      return new Response(empty ? null : m.body, { status: m.status, headers: m.headers });
    });
  }

  // ---- pictures: the engine's image answers become addresses an <img> can load ----
  var pictures = new Map(), watchers = new Set(), settle = 0;
  function picture(address) {
    var p = pictures.get(address);
    if (!p) {
      p = send(address, null, /\/api\/thumb\?/.test(address)).then(function (r) {
        if (!r.ok) throw new Error('No picture');
        return r.blob();
      }).then(function (blob) { return URL.createObjectURL(blob); });
      pictures.set(address, p);
      p.catch(function () { if (pictures.get(address) === p) pictures.delete(address); });
    }
    return p;
  }
  function filesChanged() {
    var old = Array.from(pictures.values());
    pictures.clear();
    setTimeout(function () { old.forEach(function (p) { p.then(function (u) { URL.revokeObjectURL(u); }, function () { }); }); }, 60000);
    clearTimeout(settle);
    settle = setTimeout(function () { watchers.forEach(function (f) { f(); }); }, 150);
  }

  function startInterface(info) {
    window.__NV_BRIDGE__ = {
      fetch: function (address, options) { return send(address, options, false); },
      picture: picture,
      watch: function (f) { watchers.add(f); return function () { watchers.delete(f); }; },
      info: info
    };
    var seconds = Math.round((performance.now() - started) / 100) / 10;
    Array.prototype.forEach.call(document.querySelectorAll('[data-nv-version]'), function (e) { e.textContent = info.version; });
    $('nv-facts').textContent = 'Engine ' + info.version + ' with ' + info.tools + ' tools on Python ' + info.python + '. This visit: ' + seconds + ' s to start (' + info.download_s.toFixed(1) + ' s downloading, ' + info.start_s.toFixed(1) + ' s starting). Build ' + VERSION + '.';
    var s = document.createElement('script');
    s.src = 'app.js?v=' + VERSION;
    s.onload = function () { settled(); boot.hidden = true; strip.hidden = false; document.body.classList.add('nv-running'); };
    s.onerror = function () { failed('The interface could not be loaded. Check the connection and try again.'); };
    document.body.appendChild(s);
  }

  // The engine is the same script however it is started. A normal web page may start it from memory as a module;
  // a page shown inside a locked-down frame (a preview pane, for instance) may not, so three other forms follow and
  // the first one the browser accepts is used.
  var MODES = ['module from memory', 'module from an embedded address', 'module from the site', 'classic from memory'];
  function ways() {
    var held = function (text) { return URL.createObjectURL(new Blob([text], { type: 'text/javascript' })); };
    return [
      function () { return new Worker(held(WORKER_SOURCE), { type: 'module' }); },
      function () { return new Worker('data:text/javascript;charset=utf-8,' + encodeURIComponent(WORKER_SOURCE), { type: 'module' }); },
      function () { return new Worker('worker.js?v=' + VERSION, { type: 'module' }); },
      // Python's runtime declines classic workers by testing for importScripts; modern browsers can still load it
      // there, so the test is answered the way a module worker would answer it.
      function () { return new Worker(held('self.importScripts = function () { throw new TypeError("not available"); };\n' + WORKER_SOURCE)); }
    ];
  }
  function launch() {
    progress('Preparing the analysis engine', 0.02);
    var engine;
    try { engine = engineBytes(); } catch (e) { failed('The engine files did not arrive completely. Reload the page.'); return; }
    if (!engine.byteLength) { failed('The engine files did not arrive. Reload the page.'); return; }
    var list = ways(), at = -1, reasons = [];
    function next(why) {
      if (why) reasons.push(MODES[at] + ': ' + why);
      at += 1;
      if (at >= list.length) {
        failed('This browser did not allow the analysis engine to start (' + reasons.join('; ') + '). Try a current Chrome, Edge or Firefox, open the page in its own tab, or use the desktop version.');
        return;
      }
      var w = null, alive = false, over = false, mode = at;
      var drop = function (reason) {
        if (over) return;
        over = true; clearTimeout(timer);
        try { if (w) w.terminate(); } catch (e) { }
        next(reason);
      };
      var timer = setTimeout(function () { if (!alive) drop('no answer'); }, 20000);
      try { w = list[at](); } catch (e) { drop('refused'); return; }
      w.onerror = function (e) {
        if (e && e.preventDefault) e.preventDefault();
        if (over) return;
        if (!alive) drop('blocked');
        else if (!ready) failed('The analysis engine could not start in this browser. Try a current Chrome, Edge or Firefox, or use the desktop version.');
      };
      w.onmessage = function (ev) {
        var m = ev.data;
        if (over) return;
        if (m.type === 'hello') {
          alive = true; clearTimeout(timer); worker = w;
          w.postMessage({ type: 'boot', engine: engine.slice(0) });
        } else if (m.type === 'progress') progress(m.text, m.fraction);
        else if (m.type === 'ready') { engine = null; ready = true; m.info.mode = MODES[mode]; progress('Opening the workspace', 1); startInterface(m.info); pump(); }
        else if (m.type === 'failed') {
          // A browser can start the worker and still refuse to load the runtime into that kind of worker: try the next kind.
          if (m.stage === 'runtime' && at < list.length - 1) drop('runtime refused');
          else failed('The analysis engine could not start: ' + m.text + ' Check the connection and try again, or use the desktop version.');
        } else if (m.type === 'reply') { busy = false; var done = waiting.get(m.id); waiting.delete(m.id); if (done) done(m); pump(); }
      };
    }
    next();
  }
  launch();
})();
