/* Review page: library of renders/designs, frame-accurate player, drawing on the frame,
   comments pinned to a frame or a frame range. Talks to tools/review_server.py. */
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => [...document.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const api = async (url, body) => {
    const r = await fetch(url, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  };

  // ------------------------------------------------------------ who
  let me = localStorage.getItem("review.name") || "";
  const whoBtn = $("#whoBtn");
  const showWho = () => (whoBtn.textContent = me || "Set name");
  const askName = () => new Promise((res) => {
    const d = $("#nameDlg"); $("#nameInput").value = me;
    d.onclose = () => { const v = $("#nameInput").value.trim(); if (v) { me = v; localStorage.setItem("review.name", me); } showWho(); res(); };
    d.showModal();
  });
  whoBtn.onclick = askName;
  showWho();

  // ------------------------------------------------------------ routing
  // #/?tab=changes&q=foo            library, with its tab and search
  // #/m/<id>?tab=changes&q=foo&f=42  player (the tab/search it was opened from, the paused frame)
  // Everything that should survive a refresh lives in the hash; small changes use replaceState
  // (no hashchange, so the page doesn't reload the clip).
  const TABS = ["all", "needs_review", "changes", "approved"];
  const STATUS_LABEL = { needs_review: "Needs review", changes: "Changes needed", approved: "Approved" };
  const SORTS = ["name", "timeline", "newest"];
  let library = null, libFilter = "all", libQuery = "", libSort = "name";
  const parseHash = () => {
    const h = location.hash.replace(/^#/, "") || "/";
    const qi = h.indexOf("?");
    return { path: qi < 0 ? h : h.slice(0, qi), params: new URLSearchParams(qi < 0 ? "" : h.slice(qi + 1)) };
  };
  const ctxQuery = (extra = {}) => {
    const p = new URLSearchParams();
    if (libFilter !== "all") p.set("tab", libFilter);
    if (libQuery) p.set("q", libQuery);
    if (libSort !== "name") p.set("sort", libSort);
    for (const [k, v] of Object.entries(extra)) if (v != null) p.set(k, v);
    const s = p.toString();
    return s ? "?" + s : "";
  };
  const libHash = () => "#/" + ctxQuery();
  const mediaHash = (id, extra) => "#/m/" + encodeURIComponent(id) + ctxQuery(extra);
  const setHashQuiet = (h) => { if (location.hash !== h) history.replaceState(null, "", h); };
  window.addEventListener("hashchange", route);
  async function route() {
    const { path, params } = parseHash();
    stopPolling();
    libFilter = TABS.includes(params.get("tab")) ? params.get("tab") : "all";
    libQuery = params.get("q") || "";
    // the order: from the address if it has one, else the last one picked on this computer (Name by default)
    libSort = SORTS.includes(params.get("sort")) ? params.get("sort") : SORTS.includes(localStorage.getItem("review.sort")) ? localStorage.getItem("review.sort") : "name";
    $("#libSearch").value = libQuery;
    $("#libSort").value = libSort;
    $(".brand").href = libHash();
    if (path.startsWith("/m/")) {
      const f = parseInt(params.get("f"), 10);
      return openMedia(decodeURIComponent(path.slice(3)), isNaN(f) ? 0 : f);
    }
    return showLibrary();
  }
  const matchesFilter = (i) => {
    const q = libQuery.trim().toLowerCase();
    return (libFilter === "all" || i.status === libFilter) && (!q || i.name.toLowerCase().includes(q) || i.folder.toLowerCase().includes(q));
  };

  // ------------------------------------------------------------ sorting
  const byName = (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: "base" })   // Shot 2 before Shot 10
    || a.folder.localeCompare(b.folder, undefined, { numeric: true });
  const SORT_CMP = {
    name: byName,
    timeline: (a, b) => (a.timeline ?? Infinity) - (b.timeline ?? Infinity) || byName(a, b),   // clips with no known place go last
    newest: (a, b) => b.modified - a.modified,
  };
  const sortLibrary = () => { if (library) library.items.sort(SORT_CMP[libSort] || byName); };
  const fetchLibrary = async () => { library = await api("/api/library"); sortLibrary(); return library; };
  function tlLabel(f) {          // timeline frame -> where it sits in the edit, as time from the timeline start
    const fps = (library && library.fps) || 29.97, s = Math.floor(f / fps);
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = String(s % 60).padStart(2, "0");
    return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
  }

  // ------------------------------------------------------------ library
  const picked = new Set();     // ids (latest version of each card) chosen for a batch change
  let selMode = false, lastPick = null, shownIds = [];
  async function showLibrary() {
    cur = null;
    $("#player").hidden = true; $("#library").hidden = false; $("#statusGroup").hidden = true;
    $("#crumbs").innerHTML = "";
    video.pause(); video.removeAttribute("src"); video.load();
    try { await fetchLibrary(); } catch (e) { $("#grid").innerHTML = `<p class="empty">${esc(e.message)}</p>`; return; }
    renderLibrary();
    pollTimer = setInterval(async () => { try { await fetchLibrary(); renderLibrary(); } catch {} }, 8000);
  }
  function renderLibrary() {
    const items = library.items;
    const n = { all: items.length, needs_review: 0, changes: 0, approved: 0 };
    items.forEach((i) => (n[i.status] = (n[i.status] || 0) + 1));
    $$("#libTabs button").forEach((b) => { b.querySelector("span").textContent = n[b.dataset.f] || 0; b.classList.toggle("on", b.dataset.f === libFilter); });
    const shown = items.filter(matchesFilter);
    shownIds = shown.map((i) => i.id);
    const live = new Set(items.map((i) => i.id));
    [...picked].forEach((id) => { if (!live.has(id)) picked.delete(id); });
    $("#libEmpty").hidden = items.length > 0;
    $("#grid").innerHTML = shown.map((i) => {
      const open = i.versions.reduce((a, v) => a + v.counts.open, 0);
      return `<a class="card ${picked.has(i.id) ? "picked" : ""}" data-id="${esc(i.id)}" href="${mediaHash(i.id)}">
        <div class="thumb" style="background-image:url('/thumb/${encodeURIComponent(i.id)}')">
          <span class="pick" title="Select (Cmd-click or Shift-click a card)"></span>
          <span class="badge ${i.status}">${STATUS_LABEL[i.status]}</span>
          ${i.versions.length > 1 ? `<span class="ver">${i.versions.length} versions</span>` : ""}
          <span class="kind">${i.kind === "image" ? "Picture" : "Video"}</span>
        </div>
        <div class="meta"><div class="title" title="${esc(i.name)}">${esc(i.name)}</div>
          <div class="sub">${i.folder ? `<span>${esc(i.folder)}</span>` : ""}${i.timeline != null ? `<span class="tl" title="Where it sits on the edit timeline (frame ${Math.round(i.timeline)})">⏱ ${tlLabel(i.timeline)}</span>` : ""}<span>${new Date(i.modified * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</span>
          ${open ? `<span class="open">${open} open note${open > 1 ? "s" : ""}</span>` : ""}</div></div></a>`;
    }).join("");
    renderSelBar();
  }
  function renderSelBar() {
    const on = selMode || picked.size > 0;
    $("#grid").classList.toggle("selecting", on);
    $("#selBtn").classList.toggle("on", on);
    $("#selBtn").textContent = on ? "Done selecting" : "Select";
    $("#selBar").hidden = !on;
    $("#selCount").textContent = `${picked.size} selected`;
    $$("#selBar [data-set]").forEach((b) => (b.disabled = !picked.size));
    $$("#grid .card").forEach((c) => c.classList.toggle("picked", picked.has(c.dataset.id)));
  }
  $("#libTabs").onclick = (e) => { const b = e.target.closest("button"); if (b) { libFilter = b.dataset.f; setHashQuiet(libHash()); $(".brand").href = libHash(); renderLibrary(); } };
  $("#libSort").onchange = () => {
    libSort = $("#libSort").value; localStorage.setItem("review.sort", libSort);
    setHashQuiet(libHash()); $(".brand").href = libHash(); sortLibrary(); library && renderLibrary();
  };
  $("#libSearch").oninput = () => { libQuery = $("#libSearch").value; setHashQuiet(libHash()); $(".brand").href = libHash(); library && renderLibrary(); };
  $("#selBtn").onclick = () => { if (selMode || picked.size) { selMode = false; picked.clear(); } else selMode = true; renderSelBar(); };
  $("#grid").addEventListener("click", (e) => {
    const card = e.target.closest(".card"); if (!card) return;
    const toggle = e.target.closest(".pick") || selMode || picked.size || e.metaKey || e.ctrlKey || e.shiftKey;
    if (!toggle) return;                       // plain click: open the clip
    e.preventDefault();
    const id = card.dataset.id;
    if (e.shiftKey && lastPick && shownIds.includes(lastPick)) {
      const [a, b] = [shownIds.indexOf(lastPick), shownIds.indexOf(id)].sort((x, y) => x - y);
      shownIds.slice(a, b + 1).forEach((x) => picked.add(x));
    } else if (picked.has(id)) picked.delete(id);
    else picked.add(id);
    lastPick = id;
    renderSelBar();
  });
  $("#selBar").addEventListener("click", async (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.act === "all") { shownIds.forEach((x) => picked.add(x)); renderSelBar(); return; }
    if (b.dataset.act === "none") { picked.clear(); renderSelBar(); return; }
    if (!b.dataset.set || !picked.size) return;
    if (!me) await askName();
    const ids = [...picked], st = b.dataset.set;
    try { await api("/api/status", { ids, status: st, author: me }); }
    catch (err) { alert("Could not change the status: " + err.message); return; }
    picked.clear(); selMode = false;
    toast(`${ids.length} marked “${STATUS_LABEL[st]}”`);
    await fetchLibrary(); renderLibrary();
  });
  let toastT = null;
  function toast(t) { const el = $("#toast"); el.textContent = t; el.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => (el.hidden = true), 2600); }

  // ------------------------------------------------------------ player state
  const video = $("#video"), image = $("#image"), stage = $("#stage"), viewer = $("#viewer"), ink = $("#ink");
  const ctx = ink.getContext("2d");
  let cur = null;            // {id, name, info, review}
  let fps = 30, frames = 1, isStill = false;
  let frameNow = 0, selected = null, range = null, loop = false;
  let drawing = false, tool = "arrow", color = "#ff3b30", pending = [], live = null;
  let pollTimer = null;
  const stopPolling = () => { if (pollTimer) clearInterval(pollTimer); pollTimer = null; };

  async function openMedia(id, startFrame = 0) {
    $("#library").hidden = true; $("#player").hidden = false; $("#statusGroup").hidden = false;
    selected = null; range = null; loop = false; pending = []; setDrawing(false); clearAttFiles();
    $("#busy").hidden = true;
    let m;
    try { m = await api("/api/media?id=" + encodeURIComponent(id)); }
    catch (e) { $("#crumbs").innerHTML = `<span class="dim">${esc(e.message)}</span>`; return; }
    cur = m;
    isStill = m.info.kind === "image";
    fps = m.info.fps || 30;
    frames = Math.max(1, m.info.frames || Math.round((m.info.duration || 0) * fps));
    $("#player").classList.toggle("still", isStill);
    renderCrumbs();
    renderStatus();
    if (isStill) {
      video.hidden = true; image.hidden = false;
      video.removeAttribute("src"); video.load();
      image.onload = layout;
      image.src = "/media/" + encodeURIComponent(id);
    } else {
      image.hidden = true; video.hidden = false;
      if (m.preview && m.preview.state !== "ready") await waitPreview(id, m.preview);
      if (cur !== m) return;
      video.src = "/media/" + encodeURIComponent(id);
      video.muted = localStorage.getItem("review.muted") === "1";
      updateMute();
      video.playbackRate = +$("#speed").value;
      video.onloadedmetadata = () => { layout(); seekFrame(startFrame); };
    }
    renderComments();
    renderMarkers();
    updateComposerAt();
    pollTimer = setInterval(refreshReview, 4000);
  }

  async function waitPreview(id, job) {
    const busy = $("#busy"); busy.hidden = false;
    while (job.state === "working") {
      $("#busyText").textContent = "Preparing a preview this browser can play…";
      $("#busyBar").style.width = Math.round((job.progress || 0) * 100) + "%";
      await new Promise((r) => setTimeout(r, 800));
      if (!location.hash.includes(encodeURIComponent(id))) return;
      job = await api("/api/preview?id=" + encodeURIComponent(id));
    }
    if (job.state === "failed") { $("#busyText").textContent = job.error || "Could not make a preview."; $("#busyBar").style.width = "0"; throw new Error("preview failed"); }
    busy.hidden = true;
  }

  async function renderCrumbs() {
    if (!library) { try { await fetchLibrary(); } catch { library = { items: [] }; } }
    if (!cur) return;
    const stack = library.items.find((i) => i.versions.some((v) => v.id === cur.id));
    const versions = stack ? stack.versions : [];
    let sel = "";
    if (versions.length > 1) {
      sel = `<select id="verSel">${versions.slice().reverse().map((v) => `<option value="${esc(v.id)}" ${v.id === cur.id ? "selected" : ""}>${esc(v.version ? (/_v\d/i.test(v.name) ? "v" : "r") + v.version : v.name)}${v.counts.open ? ` · ${v.counts.open} open` : ""}</option>`).join("")}</select>`;
    }
    const dims = cur.info.width ? `${cur.info.width}×${cur.info.height}${isStill ? "" : ` · ${+fps.toFixed(3)} fps · ${frames} frames`}` : "";
    const nb = neighbours();
    const tabName = libFilter === "all" ? "All" : STATUS_LABEL[libFilter];
    const nav = `<span class="clipnav" title="Clips in “${esc(tabName)}”${libQuery ? ` matching “${esc(libQuery)}”` : ""}">
      <button id="prevClip" ${nb.prev ? "" : "disabled"} title="Previous clip ([)">‹ Prev</button>
      <span class="dim">${nb.pos >= 0 ? nb.pos + 1 : "–"} / ${nb.total}</span>
      <button id="nextClip" ${nb.next ? "" : "disabled"} title="Next clip (])">Next ›</button></span>`;
    $("#crumbs").innerHTML = `<a href="${libHash()}" class="dim">${esc(tabName === "All" ? "Library" : tabName)}</a><span class="dim">/</span><span class="name" title="${esc(cur.path)}">${esc(cur.name)}</span>${sel}${nav}<span class="dim dims">${dims}</span>`;
    const vs = $("#verSel");
    if (vs) vs.onchange = () => (location.hash = mediaHash(vs.value, { f: isStill ? null : frameNow }));
    $("#prevClip").onclick = () => goClip(-1);
    $("#nextClip").onclick = () => goClip(1);
  }
  // the clips of the tab/search the player was opened from, in library order; works even when the
  // current clip has just left that tab (e.g. approved while looking at "Needs review")
  function neighbours() {
    const items = library ? library.items : [];
    const idx = cur ? items.findIndex((i) => i.versions.some((v) => v.id === cur.id)) : -1;
    const shown = items.filter(matchesFilter);
    let prev = null, next = null;
    for (let k = idx + 1; k < items.length; k++) if (matchesFilter(items[k])) { next = items[k]; break; }
    for (let k = idx - 1; k >= 0; k--) if (matchesFilter(items[k])) { prev = items[k]; break; }
    return { prev, next, pos: idx >= 0 ? shown.indexOf(items[idx]) : -1, total: shown.length };
  }
  async function goClip(dir) {
    try { await fetchLibrary(); } catch {}
    const nb = neighbours(), it = dir > 0 ? nb.next : nb.prev;
    if (it) location.hash = mediaHash(it.id);
    else { toast(dir > 0 ? "That was the last clip in this list." : "This is the first clip in this list."); renderCrumbs(); }
  }

  function renderStatus() {
    $$("#statusGroup button").forEach((b) => b.classList.toggle("on", b.dataset.status === cur.review.status));
  }
  $("#statusGroup").onclick = async (e) => {
    const b = e.target.closest("button"); if (!b || !cur) return;
    if (!me) await askName();
    const r = await api("/api/status", { id: cur.id, status: b.dataset.status, author: me });
    cur.review = r.review; renderStatus(); library = null; renderCrumbs();
  };

  async function refreshReview() {
    if (!cur) return;
    try {
      const m = await api("/api/media?id=" + encodeURIComponent(cur.id));
      if (m.review.updated !== cur.review.updated) {
        const typing = document.activeElement && document.activeElement.closest(".reply-box");
        cur.review = m.review; renderStatus();
        if (!typing) { renderComments(); renderMarkers(); paint(); }
      }
    } catch {}
  }

  // ------------------------------------------------------------ layout + frames
  function layout() {
    const w0 = isStill ? image.naturalWidth : video.videoWidth || cur?.info.width || 16;
    const h0 = isStill ? image.naturalHeight : video.videoHeight || cur?.info.height || 9;
    if (!w0 || !h0) return;
    const vw = viewer.clientWidth, vh = viewer.clientHeight;
    const s = Math.min(vw / w0, vh / h0);
    const w = Math.floor(w0 * s), h = Math.floor(h0 * s);
    stage.style.width = w + "px"; stage.style.height = h + "px";
    const dpr = window.devicePixelRatio || 1;
    ink.width = Math.round(w * dpr); ink.height = Math.round(h * dpr);
    paint();
  }
  new ResizeObserver(layout).observe(viewer);

  const clampF = (f) => Math.max(0, Math.min(frames - 1, Math.round(f)));
  const tc = (f) => {
    const r = Math.round(fps), s = Math.floor(f / fps);
    const ff = Math.round(f - s * fps) % r;
    return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}:${String(ff).padStart(2, "0")}`;
  };
  const flabel = (c) => (c.frame == null ? "Whole picture" : c.frame_end != null && c.frame_end !== c.frame ? `f ${c.frame}–${c.frame_end}` : `f ${c.frame}`);

  function seekFrame(f) {
    if (isStill) return;
    f = clampF(f);
    frameNow = f;
    video.currentTime = (f + 0.5) / fps;
    showFrame();
  }
  function showFrame() {
    $("#frameNow").textContent = "f " + frameNow;
    $("#tcNow").textContent = tc(frameNow);
    $("#frameTotal").textContent = "/ " + (frames - 1);
    const pct = frames > 1 ? (frameNow / (frames - 1)) * 100 : 0;
    $("#head").style.left = pct + "%";
    $("#fill").style.width = pct + "%";
    updateComposerAt();
    paint();
    if (video.paused) saveFrameSoon();
  }
  let frameT = null;
  function saveFrameSoon() {      // keep the paused frame in the URL, so a refresh comes back to it
    clearTimeout(frameT);
    frameT = setTimeout(() => { if (cur && !isStill && parseHash().path.startsWith("/m/")) setHashQuiet(mediaHash(cur.id, { f: frameNow || null })); }, 300);
  }
  function tick(_, meta) {
    // Only while playing does the video drive the frame number; when paused, the frame the
    // reviewer stepped/scrubbed to is the truth (late callbacks from earlier seeks are stale).
    if (!isStill && cur && !video.paused && !scrubbing) {
      const t = meta ? meta.mediaTime : video.currentTime;
      const f = clampF(Math.floor(t * fps + 1e-3));
      if (loop && range && !video.paused && (f > range[1] || f < range[0])) { seekFrame(range[0]); }
      else if (f !== frameNow) { frameNow = f; showFrame(); }
    }
    if ("requestVideoFrameCallback" in video) video.requestVideoFrameCallback(tick);
  }
  if ("requestVideoFrameCallback" in video) video.requestVideoFrameCallback(tick);
  else video.addEventListener("timeupdate", () => tick());
  video.addEventListener("seeked", () => { if (video.paused) showFrame(); });
  video.addEventListener("play", () => ($("#playBtn").textContent = "❚❚"));
  video.addEventListener("pause", () => ($("#playBtn").textContent = "▶"));
  video.addEventListener("ended", () => { if (loop) seekFrame(range ? range[0] : 0), video.play(); });

  function togglePlay() {
    if (isStill) return;
    if (video.paused) {
      if (drawing) setDrawing(false);
      selected = null; renderComments(); renderMarkers();
      if (loop && range && (frameNow >= range[1] || frameNow < range[0])) seekFrame(range[0]);
      else if (frameNow >= frames - 1) seekFrame(0);
      video.play();
    } else { video.pause(); seekFrame(frameNow); }
  }
  $("#playBtn").onclick = togglePlay;
  $("#prevF").onclick = () => { video.pause(); seekFrame(frameNow - 1); };
  $("#nextF").onclick = () => { video.pause(); seekFrame(frameNow + 1); };
  $("#speed").onchange = (e) => (video.playbackRate = +e.target.value);
  const updateMute = () => ($("#muteBtn").textContent = video.muted ? "🔇" : "🔊");
  $("#muteBtn").onclick = () => { video.muted = !video.muted; localStorage.setItem("review.muted", video.muted ? "1" : "0"); updateMute(); };
  $("#loopBtn").onclick = () => { loop = !loop; $("#loopBtn").classList.toggle("on", loop); video.loop = loop && !range; };

  // timeline scrub
  const track = $("#track");
  const fAt = (x) => { const r = track.getBoundingClientRect(); return clampF(((x - r.left) / r.width) * (frames - 1)); };
  let scrubbing = false;
  track.addEventListener("pointerdown", (e) => {
    if (e.target.classList.contains("mk")) return;
    scrubbing = true; track.setPointerCapture(e.pointerId); video.pause(); seekFrame(fAt(e.clientX));
  });
  track.addEventListener("pointermove", (e) => {
    const f = fAt(e.clientX), tip = $("#hoverTip"), r = track.getBoundingClientRect();
    tip.hidden = false; tip.style.left = (e.clientX - r.left) + "px"; tip.textContent = `f ${f} · ${tc(f)}`;
    if (scrubbing) seekFrame(f);
  });
  track.addEventListener("pointerleave", () => ($("#hoverTip").hidden = true));
  track.addEventListener("pointerup", () => (scrubbing = false));

  function setRange(which) {
    if (isStill) return;
    if (!range) range = [frameNow, frameNow];
    if (which === "in") range = [frameNow, Math.max(frameNow, range[1])];
    else range = [Math.min(range[0], frameNow), frameNow];
    renderRange();
  }
  function renderRange() {
    const bar = $("#rangeBar"), tag = $("#rangeTag");
    if (!range) { bar.hidden = true; tag.hidden = true; video.loop = loop; updateComposerAt(); return; }
    const d = Math.max(1, frames - 1);
    bar.hidden = false; bar.style.left = (range[0] / d) * 100 + "%"; bar.style.width = ((range[1] - range[0]) / d) * 100 + "%";
    tag.hidden = false; tag.textContent = `range f ${range[0]}–${range[1]} (${range[1] - range[0] + 1} f)`;
    video.loop = false;
    updateComposerAt();
  }

  // ------------------------------------------------------------ comments
  const visibleComments = () => {
    const all = cur?.review.comments || [];
    return $("#showResolved").checked ? all : all.filter((c) => !c.resolved || c.id === selected);
  };
  $("#showResolved").onchange = () => { renderComments(); renderMarkers(); };

  function renderComments() {
    const all = cur.review.comments || [];
    const list = visibleComments().slice().sort((a, b) => (a.frame ?? -1) - (b.frame ?? -1) || a.created.localeCompare(b.created));
    const open = all.filter((c) => !c.resolved).length;
    $("#cCount").textContent = all.length ? `${open} open · ${all.length - open} done` : "";
    if (!list.length) {
      $("#clist").innerHTML = `<div class="no-comments">${all.length ? "All notes are done." : isStill ? "No notes yet. Draw on the picture or type a note below." : "No notes yet. Pause on a frame, draw on it or type a note below."}</div>`;
      return;
    }
    $("#clist").innerHTML = list.map((c) => `
      <div class="cmt ${c.resolved ? "done" : ""} ${c.id === selected ? "sel" : ""}" data-id="${c.id}">
        <div class="hd"><span class="tc">${esc(flabel(c))}</span><span class="au">${esc(c.author)}</span><span class="when">${esc(when(c.created))}</span></div>
        ${c.text ? `<p class="tx">${esc(c.text)}</p>` : ""}
        ${c.drawing && c.drawing.length ? `<span class="inkchip">✎ drawing</span>` : ""}
        ${(c.attachments || []).length ? `<div class="atts">${c.attachments.map((a, i) => attChip(a.kind, a.name, attURL(a), `data-att="${i}"`)).join("")}</div>` : ""}
        ${(c.replies || []).length ? `<div class="replies">${c.replies.map((r) => `<div class="reply"><b>${esc(r.author)}</b>${esc(r.text)}</div>`).join("")}</div>` : ""}
        ${c.id === selected ? `<div class="reply-box"><input placeholder="Reply…" data-reply="${c.id}"><button data-act="reply">Send</button></div>` : ""}
        <div class="acts">
          <button data-act="resolve">${c.resolved ? "Reopen" : "Done ✓"}</button>
          ${c.author === me ? `<button data-act="delete">Delete</button>` : ""}
        </div>
      </div>`).join("");
    loadChipFonts($("#clist"));
  }
  const when = (s) => { const d = new Date(s); return isNaN(d) ? s : d.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }); };

  $("#clist").addEventListener("click", async (e) => {
    const el = e.target.closest(".cmt"); if (!el) return;
    const id = el.dataset.id, c = cur.review.comments.find((x) => x.id === id);
    const chip = e.target.closest(".att");
    if (chip) { e.preventDefault(); const a = c.attachments[+chip.dataset.att]; return openLightbox(a.kind, a.name, attURL(a), attURL(a) + "&dl=1"); }
    const act = e.target.closest("button")?.dataset.act;
    if (act === "resolve") { await update({ cid: id, resolved: !c.resolved }); return; }
    if (act === "delete") { if (confirm("Delete this note?")) { const r = await api("/api/delete", { id: cur.id, cid: id }); cur.review = r.review; selected = null; renderComments(); renderMarkers(); paint(); } return; }
    if (act === "reply") { return sendReply(id); }
    if (e.target.tagName === "INPUT") return;
    selectComment(id);
  });
  $("#clist").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.dataset.reply) sendReply(e.target.dataset.reply); });
  async function sendReply(id) {
    const inp = $(`[data-reply="${id}"]`); const t = inp?.value.trim(); if (!t) return;
    if (!me) await askName();
    await update({ cid: id, reply: t, author: me });
  }
  async function update(body) {
    const r = await api("/api/update", { id: cur.id, ...body });
    cur.review = r.review; renderComments(); renderMarkers(); paint();
  }
  function selectComment(id) {
    selected = selected === id ? null : id;
    const c = cur.review.comments.find((x) => x.id === id);
    if (selected && c && c.frame != null && !isStill) {
      video.pause(); seekFrame(c.frame);
      if (c.frame_end != null && c.frame_end !== c.frame) { range = [c.frame, c.frame_end]; renderRange(); }
    }
    renderComments(); renderMarkers(); paint();
    const el = $(`.cmt[data-id="${id}"]`); if (el) el.scrollIntoView({ block: "nearest" });
  }

  function renderMarkers() {
    if (isStill) { $("#markers").innerHTML = ""; return; }
    const d = Math.max(1, frames - 1);
    $("#markers").innerHTML = visibleComments().filter((c) => c.frame != null).map((c) => {
      const l = (c.frame / d) * 100;
      const rg = c.frame_end != null && c.frame_end > c.frame ? `<div class="mk-range ${c.resolved ? "done" : ""}" style="left:${l}%;width:${((c.frame_end - c.frame) / d) * 100}%"></div>` : "";
      return `${rg}<div class="mk ${c.resolved ? "done" : ""} ${c.id === selected ? "sel" : ""}" data-id="${c.id}" style="left:${l}%" title="${esc(flabel(c))} · ${esc(c.author)}: ${esc((c.text || "drawing").slice(0, 80))}"></div>`;
    }).join("");
  }
  $("#markers").addEventListener("click", (e) => { const m = e.target.closest(".mk"); if (m) selectComment(m.dataset.id); });

  function updateComposerAt() {
    if (!cur) return;
    let t = isStill ? "On the whole picture" : range ? `At f ${range[0]}–${range[1]}  (${tc(range[0])} – ${tc(range[1])})` : `At f ${frameNow}  (${tc(frameNow)})`;
    $("#composerAt").textContent = t;
    $("#ctext").placeholder = isStill ? "Leave a note on this picture…" : "Leave a note at this frame…";
    $("#inkNote").textContent = pending.length ? `✎ ${pending.length} mark${pending.length > 1 ? "s" : ""} will be attached` : "";
  }

  $("#ctext").addEventListener("focus", () => { if (!video.paused) { video.pause(); seekFrame(frameNow); } });
  $("#ctext").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); $("#composer").requestSubmit(); } });
  $("#composer").onsubmit = async (e) => {
    e.preventDefault();
    const text = $("#ctext").value.trim();
    if (!text && !pending.length && !attFiles.length) return;
    if (!me) await askName();
    const comment = {
      author: me, text,
      frame: isStill ? null : range ? range[0] : frameNow,
      frame_end: isStill ? null : range ? range[1] : null,
      time: isStill ? null : +((range ? range[0] : frameNow) / fps).toFixed(3),
      drawing: pending,
    };
    $("#sendBtn").disabled = true; $("#attachBtn").disabled = true;
    try {
      const snapshot = await snapshotPNG(pending);
      comment.attachments = await uploadAttFiles();
      const r = await api("/api/comment", { id: cur.id, comment, snapshot });
      cur.review = r.review;
      $("#ctext").value = ""; pending = []; range = null; renderRange(); setDrawing(false); clearAttFiles();
      renderStatus(); renderComments(); renderMarkers(); paint(); library = null;
    } catch (err) { alert("Could not save the note: " + err.message); }
    finally { $("#sendBtn").disabled = false; $("#attachBtn").disabled = false; $("#sendBtn").textContent = "Comment"; renderAttPending(); }
  };

  // ------------------------------------------------------------ attachments
  // Files the reviewer adds to a note (a logo, icons, a character, a font, a photo, a clip to copy).
  // They stay in the browser until the note is sent, then go up one by one and the note carries them.
  const MAX_ATT = 2 * 1024 ** 3;
  const KIND_ICON = { video: "🎬", audio: "♪", file: "📄", image: "🖼", font: "Aa" };
  let attFiles = [];              // [{file, url, kind}]
  const kindOf = (name) => {
    const ext = (name.match(/\.[^.]+$/) || [""])[0].toLowerCase();
    if ([".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif", ".bmp", ".tif", ".tiff", ".heic"].includes(ext)) return "image";
    if ([".mp4", ".mov", ".m4v", ".webm", ".mkv"].includes(ext)) return "video";
    if ([".ttf", ".otf", ".woff", ".woff2"].includes(ext)) return "font";
    if ([".wav", ".mp3", ".m4a", ".aif", ".aiff", ".flac"].includes(ext)) return "audio";
    return "file";
  };
  const attURL = (a) => `/att/${encodeURIComponent(a.file.split("/").pop())}?id=${encodeURIComponent(cur.id)}`;
  const fmtSize = (n) => n > 1e9 ? (n / 1e9).toFixed(1) + " GB" : n > 1e6 ? (n / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1e3)) + " KB";
  function attChip(kind, name, url, attrs = "") {
    const browserImg = kind === "image" && !/\.(tiff?|heic)$/i.test(name);
    const pv = browserImg ? `<div class="pv" style="background-image:url('${esc(url)}')"></div>`
      : `<div class="pv ${kind}" ${kind === "font" ? `data-font="${esc(url)}"` : ""}>${KIND_ICON[kind] || "📄"}</div>`;
    return `<a class="att" href="${esc(url)}" title="${esc(name)}" ${attrs}>${pv}<span class="nm">${esc(name)}</span></a>`;
  }
  const fontCache = new Map();    // url -> family name, so each attached font is loaded once
  function loadChipFonts(root) {
    root.querySelectorAll("[data-font]").forEach(async (el) => {
      const fam = await fontFamily(el.dataset.font);
      if (fam) el.style.fontFamily = `"${fam}"`;
    });
  }
  async function fontFamily(url) {
    if (!fontCache.has(url)) {
      const fam = "att" + fontCache.size;
      fontCache.set(url, new FontFace(fam, `url("${url}")`).load().then((f) => (document.fonts.add(f), fam)).catch(() => null));
    }
    return fontCache.get(url);
  }

  function addFiles(list) {
    if (!cur) return;
    let skipped = 0;
    for (let f of list) {
      if (f.size > MAX_ATT) { skipped++; continue; }
      if (/^image\.(png|jpe?g|gif|webp)$/i.test(f.name)) {   // a pasted screenshot: give it a useful name
        const d = new Date(), pad = (n) => String(n).padStart(2, "0");
        f = new File([f], `pasted ${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}.${pad(d.getMinutes())}.${pad(d.getSeconds())}${f.name.slice(5)}`, { type: f.type });
      }
      const kind = kindOf(f.name);
      attFiles.push({ file: f, kind, url: URL.createObjectURL(f) });
    }
    if (skipped) toast(`${skipped} file${skipped > 1 ? "s are" : " is"} over 2 GB and can't be attached.`);
    renderAttPending();
    if (!video.paused) { video.pause(); seekFrame(frameNow); }
  }
  function clearAttFiles() { attFiles.forEach((a) => URL.revokeObjectURL(a.url)); attFiles = []; renderAttPending(); }
  function renderAttPending() {
    const box = $("#attPending");
    box.hidden = !attFiles.length;
    box.innerHTML = attFiles.map((a, i) => attChip(a.kind, a.file.name, a.url, `data-i="${i}"`)
      .replace("</a>", `<button type="button" class="x" data-rm="${i}" title="Remove">✕</button></a>`)).join("");
    loadChipFonts(box);
  }
  $("#attPending").addEventListener("click", (e) => {
    e.preventDefault();
    const rm = e.target.closest("[data-rm]");
    if (rm) { const [a] = attFiles.splice(+rm.dataset.rm, 1); URL.revokeObjectURL(a.url); renderAttPending(); return; }
    const chip = e.target.closest(".att");
    if (chip) { const a = attFiles[+chip.dataset.i]; openLightbox(a.kind, a.file.name, a.url, null); }
  });
  async function uploadAttFiles() {
    const out = [];
    for (let i = 0; i < attFiles.length; i++) {
      const a = attFiles[i];
      $("#sendBtn").textContent = attFiles.length > 1 ? `Uploading ${i + 1} of ${attFiles.length}…` : "Uploading…";
      $$("#attPending .att")[i]?.classList.add("uploading");
      const r = await fetch(`/api/attach?id=${encodeURIComponent(cur.id)}&name=${encodeURIComponent(a.file.name)}`, { method: "POST", body: a.file });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(`${a.file.name}: ${j.error || r.statusText}`);
      out.push(j);
    }
    return out;
  }
  $("#attachBtn").onclick = () => $("#attachInput").click();
  $("#attachInput").onchange = (e) => { addFiles([...e.target.files]); e.target.value = ""; };

  // drop files anywhere on the player; the comments panel shows where they go
  let dragDepth = 0;
  const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
  $("#player").addEventListener("dragenter", (e) => { if (!hasFiles(e)) return; e.preventDefault(); dragDepth++; $("#dropzone").hidden = false; });
  $("#player").addEventListener("dragover", (e) => { if (hasFiles(e)) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; } });
  $("#player").addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; $("#dropzone").hidden = true; } });
  $("#player").addEventListener("drop", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault(); dragDepth = 0; $("#dropzone").hidden = true;
    addFiles([...e.dataTransfer.files]);
    $("#ctext").focus({ preventScroll: true });
  });
  // a file dropped outside the player must not make the browser leave the page
  window.addEventListener("dragover", (e) => { if (hasFiles(e)) e.preventDefault(); });
  window.addEventListener("drop", (e) => { if (hasFiles(e)) e.preventDefault(); });
  // paste a screenshot or copied files straight into a note
  document.addEventListener("paste", (e) => {
    if ($("#player").hidden || !cur) return;
    const files = [...(e.clipboardData?.files || [])];
    if (!files.length) return;
    if (document.activeElement?.closest(".reply-box")) return;
    e.preventDefault();
    addFiles(files);
    $("#ctext").focus({ preventScroll: true });
  });

  // full-size look at an attachment
  async function openLightbox(kind, name, url, dl) {
    const body = $("#lbBody");
    $("#lbName").textContent = name;
    $("#lbDl").hidden = !dl; if (dl) $("#lbDl").href = dl;
    const cant = `<p class="lb-msg">This browser can't show this file, but it is saved with the note for Claude to use.</p>`;
    if (kind === "image") body.innerHTML = `<img alt="" src="${esc(url)}">`;
    else if (kind === "video") body.innerHTML = `<video src="${esc(url)}" controls autoplay loop playsinline></video>`;
    else if (kind === "audio") body.innerHTML = `<audio src="${esc(url)}" controls autoplay></audio>`;
    else if (kind === "font") {
      body.innerHTML = `<div class="font-sample">The quick brown fox jumps<br>over the lazy dog<small>ABCDEFGHIJKLMNOPQRSTUVWXYZ · 0123456789</small></div>`;
      const fam = await fontFamily(url);
      if (fam) body.firstChild.style.fontFamily = `"${fam}"`; else body.innerHTML = cant;
    } else body.innerHTML = `<p class="lb-msg">${esc(name)}<br><br>Saved with the note for Claude to use.</p>`;
    const media = body.querySelector("img, video, audio");
    if (media) media.onerror = () => (body.innerHTML = cant);
    if (!video.paused) video.pause();
    $("#lightbox").hidden = false;
  }
  function closeLightbox() { $("#lightbox").hidden = true; $("#lbBody").innerHTML = ""; }
  $("#lbClose").onclick = closeLightbox;
  $("#lightbox").addEventListener("click", (e) => { if (e.target.id === "lightbox" || e.target.id === "lbBody") closeLightbox(); });

  // ------------------------------------------------------------ drawing
  function setDrawing(on) {
    drawing = on;
    viewer.classList.toggle("drawing", on);
    $("#drawBtn").classList.toggle("on", on);
    if (on && !video.paused) { video.pause(); seekFrame(frameNow); }
    if (on) { selected = null; renderComments && cur && (renderComments(), renderMarkers()); }
    paint();
  }
  $("#drawBtn").onclick = () => setDrawing(!drawing);
  const setTool = (t) => { tool = t; $$("#drawbar [data-tool]").forEach((b) => b.classList.toggle("on", b.dataset.tool === t)); };
  const setColor = (c) => { color = c; $$("#drawbar [data-color]").forEach((b) => b.classList.toggle("on", b.dataset.color === c)); };
  setTool(tool); setColor(color);
  $("#drawbar").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.tool) setTool(b.dataset.tool);
    if (b.dataset.color) setColor(b.dataset.color);
  });
  $("#undoInk").onclick = () => { pending.pop(); paint(); updateComposerAt(); };
  $("#clearInk").onclick = () => { pending = []; paint(); updateComposerAt(); };

  const norm = (e) => {
    const r = ink.getBoundingClientRect(), c = (v) => Math.max(-0.05, Math.min(1.05, v));
    return [+c((e.clientX - r.left) / r.width).toFixed(4), +c((e.clientY - r.top) / r.height).toFixed(4)];
  };
  // drawing starts anywhere in the viewer (not only on the picture), except on the toolbar
  viewer.addEventListener("pointerdown", (e) => {
    if (!drawing || e.button !== 0 || e.target.closest(".drawbar")) return;
    e.preventDefault();
    viewer.setPointerCapture(e.pointerId);
    const p = norm(e);
    live = { tool, color, w: 0.005, pts: tool === "pen" ? [p] : [p, p] };
  });
  viewer.addEventListener("pointermove", (e) => {
    if (!live) return;
    const p = norm(e);
    if (live.tool === "pen") live.pts.push(p); else live.pts[1] = p;
    paint();
  });
  const endStroke = () => {
    if (!live) return;
    const [a, b] = [live.pts[0], live.pts[live.pts.length - 1]];
    if (live.tool === "pen" ? live.pts.length > 1 : Math.hypot(a[0] - b[0], a[1] - b[1]) > 0.004) pending.push(live);
    live = null; paint(); updateComposerAt();
    $("#ctext").focus({ preventScroll: true });
  };
  viewer.addEventListener("pointerup", endStroke);
  viewer.addEventListener("pointercancel", endStroke);

  function shapesNow() {
    if (drawing) return [...pending, ...(live ? [live] : [])];
    if (!cur) return [];
    const cs = cur.review.comments || [];
    if (selected) { const c = cs.find((x) => x.id === selected); return c ? c.drawing || [] : []; }
    if (isStill) return cs.filter((c) => !c.resolved).flatMap((c) => c.drawing || []);   // a picture: show every open note's drawing
    if (!video.paused) return [];
    // paused on a frame: show the drawings pinned to it
    return cs.filter((c) => !c.resolved && c.frame != null && (c.frame_end != null && c.frame_end > c.frame ? frameNow >= c.frame && frameNow <= c.frame_end : c.frame === frameNow))
      .flatMap((c) => c.drawing || []);
  }
  function paint() { drawShapes(ctx, ink.width, ink.height, shapesNow(), true); }

  function drawShapes(g, W, H, shapes, clear) {
    if (clear) g.clearRect(0, 0, W, H);
    for (const s of shapes) {
      const lw = Math.max(2, s.w * H);
      g.save();
      g.strokeStyle = s.color; g.fillStyle = s.color; g.lineWidth = lw; g.lineCap = "round"; g.lineJoin = "round";
      g.shadowColor = "rgba(0,0,0,.55)"; g.shadowBlur = lw * 1.2;
      const P = s.pts.map(([x, y]) => [x * W, y * H]);
      const [a, b] = [P[0], P[P.length - 1]];
      g.beginPath();
      if (s.tool === "pen") { P.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke(); }
      else if (s.tool === "rect") { g.strokeRect(Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1])); }
      else if (s.tool === "ellipse") { g.ellipse((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, Math.abs(b[0] - a[0]) / 2 || 1, Math.abs(b[1] - a[1]) / 2 || 1, 0, 0, Math.PI * 2); g.stroke(); }
      else if (s.tool === "arrow") {
        g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke();
        const ang = Math.atan2(b[1] - a[1], b[0] - a[0]), hl = Math.max(lw * 4, 14);
        g.beginPath(); g.moveTo(b[0], b[1]);
        g.lineTo(b[0] - hl * Math.cos(ang - 0.45), b[1] - hl * Math.sin(ang - 0.45));
        g.lineTo(b[0] - hl * Math.cos(ang + 0.45), b[1] - hl * Math.sin(ang + 0.45));
        g.closePath(); g.fill();
      }
      g.restore();
    }
  }

  // the frame as the reviewer saw it, with the drawing on top (agents look at this)
  async function snapshotPNG(shapes) {
    const src = isStill ? image : video;
    const w0 = isStill ? image.naturalWidth : video.videoWidth, h0 = isStill ? image.naturalHeight : video.videoHeight;
    if (!w0) return null;
    const s = Math.min(1, 1920 / w0), W = Math.round(w0 * s), H = Math.round(h0 * s);
    const c = document.createElement("canvas"); c.width = W; c.height = H;
    const g = c.getContext("2d");
    try { g.drawImage(src, 0, 0, W, H); } catch { return null; }
    drawShapes(g, W, H, shapes, false);
    if (!isStill) {
      const label = range ? `f ${range[0]}-${range[1]}` : `f ${frameNow}`;
      g.font = `600 ${Math.round(H * 0.028)}px -apple-system, sans-serif`;
      const tw = g.measureText(label).width, pad = H * 0.012;
      g.fillStyle = "rgba(0,0,0,.65)"; g.fillRect(pad, pad, tw + pad * 2, H * 0.028 + pad * 2);
      g.fillStyle = "#fff"; g.textBaseline = "top"; g.fillText(label, pad * 2, pad * 2);
    }
    try { return c.toDataURL("image/png"); } catch { return null; }
  }

  // ------------------------------------------------------------ keys
  document.addEventListener("keydown", (e) => {
    if (!$("#lightbox").hidden) { if (e.key === "Escape") closeLightbox(); return; }
    if ($("#player").hidden) {
      if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName) || $("#library").hidden) return;
      if (e.key === "Escape" && (selMode || picked.size)) { selMode = false; picked.clear(); renderSelBar(); }
      else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "a" && (selMode || picked.size)) { e.preventDefault(); shownIds.forEach((x) => picked.add(x)); renderSelBar(); }
      return;
    }
    const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName);
    if (typing) { if (e.key === "Escape") document.activeElement.blur(); return; }
    const k = e.key.toLowerCase();
    if ((e.metaKey || e.ctrlKey) && k === "z") { if (drawing) { e.preventDefault(); $("#undoInk").click(); } return; }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (k === " ") { e.preventDefault(); togglePlay(); }
    else if (k === "arrowleft") { e.preventDefault(); video.pause(); seekFrame(frameNow - (e.shiftKey ? 10 : 1)); }
    else if (k === "arrowright") { e.preventDefault(); video.pause(); seekFrame(frameNow + (e.shiftKey ? 10 : 1)); }
    else if (k === "home") seekFrame(0);
    else if (k === "end") seekFrame(frames - 1);
    else if (k === "i") setRange("in");
    else if (k === "o") setRange("out");
    else if (k === "x") { range = null; renderRange(); }
    else if (k === "l") $("#loopBtn").click();
    else if (k === "m") $("#muteBtn").click();
    else if (k === "d") setDrawing(!drawing);
    else if (k === "c") { e.preventDefault(); $("#ctext").focus(); }
    else if (k === "]" || k === "pagedown") { e.preventDefault(); goClip(1); }
    else if (k === "[" || k === "pageup") { e.preventDefault(); goClip(-1); }
    else if (drawing && "paer".includes(k)) setTool({ p: "pen", a: "arrow", r: "rect", e: "ellipse" }[k]);
    else if (k === "escape") { if (drawing) setDrawing(false); else if (selected) { selected = null; renderComments(); renderMarkers(); paint(); } }
  });

  route();
})();
