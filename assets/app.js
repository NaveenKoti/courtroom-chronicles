/* Courtroom Chronicles: search/filter on the index, audio player on episode pages. No dependencies. */
(function () {
  "use strict";
  function norm(s) { return (s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim(); }
  /* What someone types in a search box: accents dropped, and "26/11", "26-11", "M.C." or "Jehovah's" joined up into
     "2611", "mc", "jehovahs". build.py stores every word both ways (search_norm), so either spelling finds it. */
  function qnorm(s) {
    s = (s || "").toLowerCase();
    if (s.normalize) s = s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
    return norm(s.replace(/(\d)[\/.\-](?=\d)/g, "$1").replace(/([a-z])\.(?=[a-z])/g, "$1").replace(/['\u2019]/g, ""));
  }
  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) {} return null; }

  /* ---------- phone menu: show the Menu button and fold the links behind it ---------- */
  (function () {
    var top = document.querySelector(".top"), btn = top && top.querySelector(".menubtn"), nav = document.getElementById("mainnav");
    if (!btn || !nav) return;
    btn.hidden = false; top.classList.add("has-menu");
    /* mark the section the visitor is in */
    Array.prototype.forEach.call(nav.querySelectorAll("a"), function (l) {
      if (!l.hash && location.pathname.indexOf(l.pathname) === 0) l.setAttribute("aria-current", location.pathname === l.pathname ? "page" : "true");
    });
    function set(open) { top.classList.toggle("open", open); btn.setAttribute("aria-expanded", open ? "true" : "false"); }
    btn.addEventListener("click", function () { set(btn.getAttribute("aria-expanded") !== "true"); });
    nav.addEventListener("click", function (ev) { if (ev.target.closest("a")) set(false); });
    document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && top.classList.contains("open")) { set(false); btn.focus(); } });
  })();

  /* ---------- analytics events (only if Google Analytics is switched on in site.json) ---------- */
  function track(name, params) { try { if (window.gtag) window.gtag("event", name, params || {}); } catch (e) {} }
  document.addEventListener("click", function (ev) {
    var a = ev.target.closest && ev.target.closest("a[href]");
    if (!a) return;
    if (a.classList.contains("want")) { track("pack_interest", { pack: a.getAttribute("data-pack") || "any" }); return; }
    if (a.id === "feedback") { track("feedback_click", { page: location.pathname }); return; }
    var h = a.getAttribute("href") || "", map = [["spotify.com", "spotify"], ["apple.com", "apple"], ["youtube.com", "youtube"], ["anchor.fm", "rss"]];
    for (var i = 0; i < map.length; i++) if (h.indexOf(map[i][0]) > -1) { track("listen_click", { platform: map[i][1], page: location.pathname }); break; }
  });

  /* ---------- like / dislike per episode: kept in this browser only, sent to Google Analytics ---------- */
  (function () {
    var boxes = document.querySelectorAll(".fb");
    function paint(box, v) {
      Array.prototype.forEach.call(box.querySelectorAll(".fbb"), function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-v") === v ? "true" : "false"); });
      var t = box.querySelector(".fbt"); if (t) t.textContent = v ? "Thanks for the feedback" : "";
    }
    Array.prototype.forEach.call(boxes, function (box) { paint(box, store("cc_fb_" + box.getAttribute("data-ep")) || ""); box.hidden = false; });
    document.addEventListener("click", function (ev) {
      var b = ev.target.closest && ev.target.closest(".fbb"); if (!b) return;
      var box = b.closest(".fb"), id = box.getAttribute("data-ep"), v = b.getAttribute("data-v"), cur = store("cc_fb_" + id) || "";
      var next = cur === v ? "" : v;
      store("cc_fb_" + id, next || null);
      paint(box, next);
      /* the same episode can show on the card and on its page; keep every copy in step */
      Array.prototype.forEach.call(document.querySelectorAll('.fb[data-ep="' + id + '"]'), function (o) { paint(o, next); });
      track("episode_feedback", { episode_id: id, episode_number: +box.getAttribute("data-n"), vote: next || "none", previous_vote: cur || "none", page: location.pathname });
    });
  })();

  /* ---------- listening history, kept in this browser only: position, length, finished, last episode ---------- */
  var RATES = [1, 1.25, 1.5, 1.75, 2, 0.85];
  function savedRate() { var r = parseFloat(store("cc-rate")); return RATES.indexOf(r) > -1 ? r : 1.5; }   /* 1.5x until the visitor picks another speed */
  function setRate(au, r) { au.defaultPlaybackRate = au.playbackRate = r; }
  function nextRate(au) { var r = RATES[(RATES.indexOf(au.playbackRate) + 1) % RATES.length]; setRate(au, r); store("cc-rate", String(r)); return r; }
  function minsLeft(id) {
    var p = parseFloat(store("cc-pos-" + id)), d = parseFloat(store("cc-dur-" + id));
    return p > 30 && d > p + 10 ? Math.max(1, Math.round((d - p) / 60)) : 0;
  }
  /* Watches one <audio>: resumes, saves progress, and fills the phone lock screen. ep = {id, n, title, href} */
  function remember(au, getEp) {
    var last = 0;
    function save() { var e = getEp(); if (!e || !au.duration || au.ended) return; store("cc-pos-" + e.id, String(au.currentTime)); store("cc-dur-" + e.id, String(au.duration)); }
    au.addEventListener("timeupdate", function () { var now = Date.now(); if (now - last > 4000) { last = now; save(); } });
    au.addEventListener("pause", save);
    window.addEventListener("pagehide", save);
    au.addEventListener("play", function () {
      var e = getEp(); if (!e) return;
      store("cc-last", JSON.stringify(e));
      if ("mediaSession" in navigator && window.MediaMetadata) {
        navigator.mediaSession.metadata = new MediaMetadata({ title: e.title, artist: "Courtroom Chronicles", album: "EP" + ("00" + e.n).slice(-3) });
        try {
          navigator.mediaSession.setActionHandler("seekbackward", function () { au.currentTime = Math.max(0, au.currentTime - 15); });
          navigator.mediaSession.setActionHandler("seekforward", function () { au.currentTime = Math.min(au.duration || 1e9, au.currentTime + 30); });
        } catch (x) {}
      }
    });
    au.addEventListener("ended", function () { var e = getEp(); if (!e) return; store("cc-pos-" + e.id, null); store("cc-done-" + e.id, "1"); store("cc-last", null); track("episode_finished", { episode_id: e.id, page: location.pathname }); });
    return save;
  }

  var searchTimer;
  var qEl = document.getElementById("q");
  if (qEl) qEl.addEventListener("input", function () { clearTimeout(searchTimer); searchTimer = setTimeout(function () { if (qEl.value.trim().length > 2) track("site_search", { term: qEl.value.trim().slice(0, 60) }); }, 1200); });

  /* ---------- index: search, topic filter, sort ---------- */
  var list = document.getElementById("list");
  if (list) {
    var q = document.getElementById("q"), sort = document.getElementById("sort"), cnt = document.getElementById("count"),
        none = document.getElementById("none"), chips = document.querySelectorAll("#topics .chip"),
        cards = Array.prototype.slice.call(list.children), topic = "", season = "",
        seasonChips = document.querySelectorAll("#seasons .chip"), themeChips = document.querySelectorAll("#themes .chip"), theme = "";
    var params = new URLSearchParams(location.search);
    if (params.get("q")) q.value = params.get("q");
    if (params.get("topic")) { topic = params.get("topic").toLowerCase(); }
    if (params.get("season")) { season = params.get("season"); }
    if (params.get("theme")) { theme = params.get("theme"); }
    var PAGE = 12, limit = PAGE, more = document.getElementById("more");
    /* Each card carries a short search text (data-s). The full case notes of every episode are in a separate file that
       loads the first time someone uses the search, so a search also reaches the summary, timeline, judgment and sources. */
    var full = {}, idxState = 0;
    function loadIndex() {
      if (idxState || !window.fetch) return;
      idxState = 1;
      fetch(q.getAttribute("data-index") || "assets/search-index.json").then(function (r) { if (!r.ok) throw r; return r.json(); })
        .then(function (d) { full = (d && d.eps) || {}; idxState = 2; if (q.value.trim()) apply(true); })
        .catch(function () { idxState = 0; });
    }
    /* All cards stay in the HTML (search engines see them); the list only shows the first PAGE matches until "Load more". */
    function hit(c, terms) {
      var s = c.getAttribute("data-s") + " " + (full[c.getAttribute("data-n")] || "");
      return terms.every(function (t) { return s.indexOf(t) > -1; });
    }
    function apply(keep) {
      if (keep !== true) limit = PAGE;
      var typed = qnorm(q.value), terms = typed.split(" ").filter(Boolean), matches = 0;
      if (terms.length) loadIndex();
      /* "26 11" typed with a space: if the joined form ("2611") finds an episode, search for that instead */
      var alt = typed.replace(/(^|\s)(\d{1,2}) (\d{1,2})(?=\s|$)/g, "$1$2$3");
      if (alt !== typed) {
        var altTerms = alt.split(" ").filter(Boolean);
        if (cards.some(function (c) { return hit(c, altTerms); })) terms = altTerms;
      }
      cards.sort(function (a, b) { var d = a.getAttribute("data-n") - b.getAttribute("data-n"); return sort.value === "old" ? d : -d; })
           .forEach(function (c) { list.appendChild(c); });
      cards.forEach(function (c) {
        var ok = hit(c, terms);
        if (ok && topic) ok = c.getAttribute("data-t").indexOf("|" + topic + "|") > -1;
        if (ok && season) ok = c.getAttribute("data-season") === season;
        if (ok && theme) ok = c.getAttribute("data-th") === theme;
        if (ok) matches++;
        c.hidden = !ok || matches > limit;
      });
      var shown = Math.min(matches, limit);
      cnt.textContent = matches > shown ? "Showing " + shown + " of " + matches + " episodes" : matches + (matches === 1 ? " episode" : " episodes");
      none.hidden = matches !== 0;
      if (more) { more.hidden = matches <= limit; more.textContent = "Load more episodes (" + (matches - shown) + " left)"; }
      chips.forEach(function (b) { b.classList.toggle("on", b.getAttribute("data-t") === topic); });
      seasonChips.forEach(function (b) { b.classList.toggle("on", b.getAttribute("data-season") === season); });
      themeChips.forEach(function (b) { b.classList.toggle("on", b.getAttribute("data-th") === theme); });
    }
    if (more) more.addEventListener("click", function () { limit += PAGE; apply(true); track("load_more", { shown: limit }); });
    q.addEventListener("input", function () { apply(); }); sort.addEventListener("change", function () { apply(); });
    q.addEventListener("focus", loadIndex);
    seasonChips.forEach(function (b) { b.addEventListener("click", function () { season = b.getAttribute("data-season"); apply(); track("season_filter", { season: season || "all" }); }); });
    chips.forEach(function (b) { b.addEventListener("click", function () { topic = b.getAttribute("data-t"); apply(); }); });
    themeChips.forEach(function (b) { b.addEventListener("click", function () { theme = b.getAttribute("data-th"); apply(); track("theme_filter", { theme: theme || "all" }); }); });
    apply();
  }

  /* ---------- search link in the menu: put the cursor in the search box ---------- */
  function focusSearch() { var b = document.getElementById("q"); if (b && location.hash === "#q") b.focus(); }
  window.addEventListener("hashchange", focusSearch); focusSearch();

  /* ---------- tags page: find a tag ---------- */
  var tq = document.getElementById("tq");
  if (tq) {
    var groups = Array.prototype.slice.call(document.querySelectorAll(".taggroup"));
    tq.addEventListener("input", function () {
      var terms = qnorm(tq.value).split(" ").filter(Boolean), any = false;
      groups.forEach(function (g) {
        var hit = false;
        Array.prototype.forEach.call(g.querySelectorAll(".chip"), function (c) {
          var s = c.getAttribute("data-k"); if (!s) { s = norm(c.textContent) + " " + qnorm(c.textContent); c.setAttribute("data-k", s); }
          var ok = terms.every(function (t) { return s.indexOf(t) > -1; });
          c.hidden = !ok; if (ok) hit = true;
        });
        g.hidden = !hit; if (hit) any = true;
      });
      document.getElementById("tempty").hidden = any;
      document.getElementById("tsearch").href = "../?q=" + encodeURIComponent(tq.value.trim());
    });
  }

  /* ---------- law finder / glossary / rulings filter ---------- */
  var lq = document.getElementById("lq");
  if (lq) {
    var rows = document.querySelectorAll(".lawlist li");
    var rthemes = document.querySelectorAll("#rthemes .chip"), rth = "";
    var clr = document.getElementById("lclear"), em = document.getElementById("lempty");
    function applyLaw() {
      var terms = qnorm(lq.value).split(" ").filter(Boolean);
      rows.forEach(function (r) { var s = r.getAttribute("data-s"); r.hidden = !terms.every(function (t) { return s.indexOf(t) > -1; }); });
      document.querySelectorAll(".lawgroup").forEach(function (g) {
        var themeOk = !rth || g.getAttribute("data-th") === rth;
        var hit = !!g.querySelector("li:not([hidden])");
        g.hidden = !(themeOk && (hit || (!terms.length && !g.querySelector("li"))));
        if (g.setOpen) g.setOpen(!!terms.length && hit);   /* phones: closed letters and Acts open while filtering */
        if (g.classList.contains("rcase") && terms.length) g.open = hit;   /* open matching cases while filtering */
      });
      var any = document.querySelector(".lawlist li:not([hidden])");
      if (em) em.hidden = !!any || (!terms.length && !rth);
      if (clr) clr.hidden = !terms.length;
      rthemes.forEach(function (c) { c.classList.toggle("on", c.getAttribute("data-th") === rth); });
    }
    /* Phones: glossary letters and law finder Acts start closed and open on tap. Without JavaScript they stay open. */
    if (window.matchMedia && window.matchMedia("(max-width:640px)").matches) {
      document.querySelectorAll("section.lawgroup[id]").forEach(function (g) {
        var h = g.querySelector("h2"), list = g.querySelector(".lawlist");
        if (!h || !list) return;
        var b = document.createElement("button"), n = document.createElement("span"), count = list.children.length;
        b.type = "button"; b.className = "gtoggle"; b.textContent = h.textContent;
        n.className = "gcount"; n.textContent = count + (g.id.indexOf("g-") === 0 ? (count === 1 ? " term" : " terms") : (count === 1 ? " provision" : " provisions"));
        b.appendChild(n); h.textContent = ""; h.appendChild(b);
        list.id = list.id || g.id + "-list"; b.setAttribute("aria-controls", list.id);
        g.setOpen = function (o) { g.classList.toggle("shut", !o); b.setAttribute("aria-expanded", o ? "true" : "false"); };
        b.addEventListener("click", function () { g.setOpen(g.classList.contains("shut")); });
        g.setOpen(false);
      });
      var openHash = function () {
        var t = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1)));
        var g = t && t.closest(".lawgroup");
        if (g && g.setOpen) { g.setOpen(true); g.scrollIntoView(); }
      };
      window.addEventListener("hashchange", openHash);
      document.querySelectorAll(".azbar a,.acttabs a").forEach(function (a) { a.addEventListener("click", function () { setTimeout(openHash, 0); }); });
      openHash();
    }
    lq.addEventListener("input", applyLaw);
    rthemes.forEach(function (c) { c.addEventListener("click", function () { rth = c.getAttribute("data-th"); applyLaw(); }); });
    if (clr) clr.addEventListener("click", function () { lq.value = ""; lq.dispatchEvent(new Event("input")); lq.focus(); });
  }

  /* ---------- share / copy ---------- */
  var cp = document.querySelector("[data-copy]");
  if (cp) cp.addEventListener("click", function () {
    var u = cp.getAttribute("data-copy");
    (navigator.clipboard ? navigator.clipboard.writeText(u) : Promise.reject()).then(function () { cp.textContent = "Link copied"; }, function () { window.prompt("Copy this link", u); });
  });
  var sh = document.querySelector("[data-share]");
  if (sh && navigator.share) {
    sh.hidden = false;
    sh.addEventListener("click", function () { navigator.share({ title: sh.getAttribute("data-share"), url: sh.getAttribute("data-url") }).catch(function () {}); });
  }

  /* ---------- the bar at the bottom: controls any <audio> ---------- */
  function makeBar(au, onClose) {
    function fmt(t) { t = Math.max(0, Math.floor(t || 0)); var m = Math.floor(t / 60), s = t % 60; return m + ":" + (s < 10 ? "0" : "") + s; }
    var bar = document.createElement("div"); bar.className = "mp"; bar.setAttribute("role", "region"); bar.setAttribute("aria-label", "Audio player"); bar.hidden = true;
    bar.innerHTML = '<div class="mpt"><strong></strong><span class="mps"></span></div>' +
      '<button type="button" class="mpb" aria-label="Back 15 seconds">-15</button>' +
      '<button type="button" class="mpp" aria-label="Play">&#9654;</button>' +
      '<button type="button" class="mpf" aria-label="Forward 30 seconds">+30</button>' +
      '<input type="range" class="mpr" min="0" max="100" value="0" step="0.5" aria-label="Seek">' +
      '<button type="button" class="mpv" aria-label="Playback speed"></button>' +
      '<button type="button" class="mpx" aria-label="Close player">&#10005;</button>';
    document.body.appendChild(bar);
    var q = function (c) { return bar.querySelector(c); }, pp = q(".mpp"), rg = q(".mpr"), st = q(".mps"), sp = q(".mpv");
    function paint() { pp.innerHTML = au.paused ? "&#9654;" : "&#10074;&#10074;"; pp.setAttribute("aria-label", au.paused ? "Play" : "Pause"); }
    function rate() { sp.textContent = au.playbackRate + "\u00d7"; sp.setAttribute("aria-label", "Playback speed " + au.playbackRate); }
    pp.addEventListener("click", function () { if (au.paused) au.play(); else au.pause(); });
    q(".mpb").addEventListener("click", function () { au.currentTime = Math.max(0, au.currentTime - 15); });
    q(".mpf").addEventListener("click", function () { au.currentTime = Math.min(au.duration || 1e9, au.currentTime + 30); });
    sp.addEventListener("click", function () { nextRate(au); });
    rg.addEventListener("input", function () { if (au.duration) au.currentTime = au.duration * rg.value / 100; });
    q(".mpx").addEventListener("click", function () { au.pause(); show(false); if (onClose) onClose(); });
    au.addEventListener("play", paint); au.addEventListener("pause", paint); au.addEventListener("ratechange", rate);
    au.addEventListener("timeupdate", function () { if (au.duration && !au.ended) { rg.value = String(au.currentTime / au.duration * 100); st.textContent = fmt(au.currentTime) + " / " + fmt(au.duration); } });
    function show(on) { bar.hidden = !on; document.body.classList.toggle("has-mp", on); }
    rate(); paint();
    return { show: show, title: function (t) { q(".mpt strong").textContent = t; st.textContent = ""; }, status: st };
  }
  function epName(n, t) { return "EP" + ("00" + n).slice(-3) + ": " + t; }

  /* ---------- lists: play from a card ---------- */
  (function () {
    var btns = Array.prototype.slice.call(document.querySelectorAll(".cplay"));
    if (!btns.length) return;
    var bar = null, au = null, cur = null, save = null;
    function label(b) {
      var l = b.querySelector(".pl"); if (!l) return;
      if (!l.getAttribute("data-t")) l.setAttribute("data-t", l.textContent);
      var id = b.getAttribute("data-id"), m = minsLeft(id), c = b.closest(".card");
      l.textContent = m ? "Resume \u00b7 " + m + " min left" : l.getAttribute("data-t");
      if (c) c.classList.toggle("done", !m && store("cc-done-" + id) === "1");
    }
    function build() {
      au = document.createElement("audio"); au.preload = "none"; setRate(au, savedRate()); document.body.appendChild(au);
      save = remember(au, function () { return cur; });
      bar = makeBar(au, function () { btns.forEach(label); });
      /* resume where this browser stopped; one listener, so switching cards quickly cannot mix up two episodes */
      au.addEventListener("loadedmetadata", function () { var p = cur ? parseFloat(store("cc-pos-" + cur.id)) : 0; if (p > 5 && p < au.duration - 10) au.currentTime = p; });
      /* if the file cannot load, send the visitor to the episode page, which has the Spotify and Apple fallbacks */
      au.addEventListener("error", function () { if (cur && cur.href) location.href = cur.href; });
      au.addEventListener("ended", function () {
        btns.forEach(label);
        /* offer the next card on show; never start it uninvited */
        var vis = btns.filter(function (b) { var c = b.closest(".card"); return c && !c.hidden && store("cc-done-" + b.getAttribute("data-id")) !== "1"; }), at = -1, all = btns.filter(function (b) { return b.closest(".card"); });
        all.forEach(function (b, i) { if (b.getAttribute("data-id") === cur.id) at = i; });
        var nx = vis.filter(function (b) { return all.indexOf(b) > at; })[0] || vis[0];
        if (!nx) return;
        bar.status.innerHTML = ""; var a = document.createElement("a"); a.href = nx.getAttribute("data-href"); a.textContent = "Up next: " + epName(nx.getAttribute("data-n"), nx.getAttribute("data-title"));
        a.addEventListener("click", function (ev) { ev.preventDefault(); start(nx); track("up_next_click", { episode_id: nx.getAttribute("data-id") }); });
        bar.status.appendChild(a);
      });
    }
    function start(b) {
      if (!bar) build();
      var id = b.getAttribute("data-id");
      if (cur && cur.id === id && !au.paused) { au.pause(); return; }
      if (!cur || cur.id !== id) {
        if (cur) save();
        cur = null; au.pause();
        cur = { id: id, n: b.getAttribute("data-n"), title: b.getAttribute("data-title"), href: new URL(b.getAttribute("data-href"), location.href).pathname };
        au.src = b.getAttribute("data-src"); setRate(au, savedRate());
        bar.title(epName(cur.n, cur.title));
        track("play_click", { episode_id: id, episode_number: +cur.n, page: location.pathname });
      }
      bar.show(true);
      var pr = au.play(); if (pr && pr.catch) pr.catch(function () { /* autoplay blocked or load failed: the error handler covers load failures */ });
    }
    btns.forEach(function (b) { b.hidden = false; label(b); b.addEventListener("click", function () { start(b); }); });

    /* home page: carry on with the last episode */
    var box = document.getElementById("resume"), last = null;
    try { last = JSON.parse(store("cc-last") || "null"); } catch (e) {}
    var lb = last && btns.filter(function (b) { return b.getAttribute("data-id") === last.id && b.closest(".card"); })[0], left = lb ? minsLeft(last.id) : 0;
    if (box && left) {
      box.innerHTML = '<div class="resume"><div><p class="small">Continue listening \u00b7 ' + left + ' min left</p><strong><a></a></strong></div><button type="button" class="cplay"><span aria-hidden="true">&#9654;</span> Resume</button></div>';
      var ra = box.querySelector("a"); ra.href = lb.getAttribute("data-href"); ra.textContent = epName(lb.getAttribute("data-n"), lb.getAttribute("data-title"));
      box.querySelector("button").addEventListener("click", function () { start(lb); box.hidden = true; track("resume_click", { episode_id: last.id }); });
      box.hidden = false;
    }
    /* "Surprise me": a random case this browser has not finished */
    var su = document.getElementById("surprise");
    if (su) {
      su.hidden = false;
      su.addEventListener("click", function () {
        var pool = btns.filter(function (b) { return b.closest(".card"); }), fresh = pool.filter(function (b) { return store("cc-done-" + b.getAttribute("data-id")) !== "1"; });
        pool = fresh.length ? fresh : pool;
        var pick = pool[Math.floor(Math.random() * pool.length)];
        track("surprise_click", { episode_id: pick.getAttribute("data-id") });
        location.href = pick.getAttribute("data-href");
      });
    }
  })();

  /* ---------- episode page: player ---------- */
  /* Phones: start with Legal principles and The law then and now closed, so the page is shorter. */
  if (window.matchMedia && window.matchMedia("(max-width:640px)").matches) {
    document.querySelectorAll("details.coll").forEach(function (d) { d.removeAttribute("open"); });
  }
  var p = document.querySelector(".player");
  if (!p) return;
  var audio = p.querySelector("audio"), stat = p.querySelector(".pstat"), speed = p.querySelector(".speed"),
      embed = p.querySelector(".embed"), key = "cc-pos-" + p.getAttribute("data-id");

  function frame(kind) {
    var f = document.createElement("iframe");
    f.loading = "lazy";
    if (kind === "apple") {
      f.src = p.getAttribute("data-apple"); f.title = "Courtroom Chronicles on Apple Podcasts"; f.style.minHeight = "450px";
      f.allow = "autoplay *; encrypted-media *; fullscreen *; clipboard-write";
      f.setAttribute("sandbox", "allow-forms allow-popups allow-same-origin allow-scripts allow-storage-access-by-user-activation allow-top-navigation-by-user-activation");
    } else {
      f.src = "https://open.spotify.com/embed/show/" + encodeURIComponent(p.getAttribute("data-spotify")) + "?utm_source=generator";
      f.title = "Courtroom Chronicles on Spotify";
      f.allow = "autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture";
    }
    return f;
  }

  function showEmbed(msg) {
    audio.hidden = true; speed.hidden = true;
    stat.textContent = msg || "";
    if (!embed.hidden) return;
    var sp = p.getAttribute("data-spotify"), ap = p.getAttribute("data-apple");
    if (!sp && !ap) return;
    var holder = document.createElement("div"), cur = null;
    function pick(kind, btn) {
      if (cur === kind) return; cur = kind;
      holder.innerHTML = ""; holder.appendChild(frame(kind));
      if (btn) Array.prototype.forEach.call(embed.querySelectorAll(".tabs button"), function (b) { b.setAttribute("aria-pressed", b === btn ? "true" : "false"); });
    }
    if (sp && ap) {
      var tabs = document.createElement("div"); tabs.className = "tabs";
      [["spotify", "Spotify"], ["apple", "Apple Podcasts"]].forEach(function (k) {
        var b = document.createElement("button"); b.type = "button"; b.className = "btn ghost"; b.textContent = k[1];
        b.setAttribute("aria-pressed", k[0] === "spotify" ? "true" : "false");
        b.addEventListener("click", function () { pick(k[0], b); }); tabs.appendChild(b);
      });
      embed.appendChild(tabs);
    }
    embed.appendChild(holder); embed.hidden = false;
    pick(sp ? "spotify" : "apple");
  }

  function ready() {
    var ep = { id: p.getAttribute("data-id"), n: p.getAttribute("data-num"), title: p.getAttribute("data-name"), href: location.pathname };
    audio.hidden = false; setRate(audio, savedRate());
    speed.hidden = false;
    function rate() { speed.textContent = audio.playbackRate + "\u00d7"; speed.setAttribute("aria-label", "Playback speed " + audio.playbackRate); }
    rate(); audio.addEventListener("ratechange", rate);
    speed.addEventListener("click", function () { nextRate(audio); });
    var m = minsLeft(ep.id); if (m) stat.textContent = "Press play to carry on, " + m + " min left.";
    audio.addEventListener("loadedmetadata", function () { var s = parseFloat(store(key)); if (s > 5 && s < audio.duration - 10) { audio.currentTime = s; stat.textContent = "Resumed where you left off."; } });
    remember(audio, function () { return ep; });
    audio.addEventListener("play", function () { track("play_click", { episode_id: ep.id, episode_number: +ep.n, page: location.pathname }); }, { once: true });
    audio.addEventListener("error", function () { if (bar) bar.show(false); showEmbed("This audio file could not be loaded here. Play it on Spotify below."); });
    /* reading on while listening: the controls follow in a bar at the bottom once the player is off the screen */
    var bar = null, off = false, closed = false;
    function sync() {
      var on = off && !closed && audio.currentTime > 0 && !audio.ended;
      if (on && !bar) { bar = makeBar(audio, function () { closed = true; }); bar.title(epName(ep.n, ep.title)); }
      if (bar) bar.show(on);
    }
    audio.addEventListener("play", function () { closed = false; sync(); });
    audio.addEventListener("ended", function () {
      sync(); stat.textContent = "";
      var h = p.getAttribute("data-next"); if (!h || p.querySelector(".upnext")) return;
      var d = document.createElement("p"), l = document.createElement("a"); d.className = "upnext"; d.textContent = "Up next: ";
      l.href = h; l.textContent = p.getAttribute("data-nexttitle"); d.appendChild(l); p.querySelector(".pbar").after(d);
      l.addEventListener("click", function () { track("up_next_click", { from: ep.id }); });
    });
    if (window.IntersectionObserver) new IntersectionObserver(function (es) { off = !es[es.length - 1].isIntersecting; sync(); }).observe(audio);
  }

  if (audio.getAttribute("src")) { ready(); return; }

  /* No audio URL baked into the page: try the RSS feed directly, else fall back to the Spotify player. */
  var rss = p.getAttribute("data-rss"), title = p.getAttribute("data-title"), num = parseInt(p.getAttribute("data-num"), 10);
  if (!rss || !window.fetch) { showEmbed("Play this episode on Spotify below."); return; }
  stat.textContent = "Loading audio…";
  fetch(rss, { mode: "cors" }).then(function (r) { if (!r.ok) throw new Error("feed"); return r.text(); }).then(function (txt) {
    var doc = new DOMParser().parseFromString(txt, "text/xml"), items = Array.prototype.slice.call(doc.querySelectorAll("item")), hit = null;
    var re = new RegExp("\\b(ep|episode)\\s*0*" + num + "\\b");
    items.forEach(function (it) {
      if (hit) return;
      var t = norm((it.querySelector("title") || {}).textContent);
      if (t && title && (t.indexOf(title) > -1 || (title.indexOf(t) > -1 && t.length > 12))) hit = it;
    });
    if (!hit) items.forEach(function (it) { if (hit) return; if (re.test(norm((it.querySelector("title") || {}).textContent))) hit = it; });
    var enc = hit && hit.querySelector("enclosure");
    if (!enc || !enc.getAttribute("url")) throw new Error("nomatch");
    audio.src = enc.getAttribute("url"); stat.textContent = ""; ready();
  }).catch(function () { showEmbed("Play this episode on Spotify below."); });
})();
