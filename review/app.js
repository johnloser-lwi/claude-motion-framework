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
  let library = null, libFilter = "all";
  window.addEventListener("hashchange", route);
  async function route() {
    const h = location.hash.replace(/^#/, "");
    stopPolling();
    if (h.startsWith("/m/")) return openMedia(decodeURIComponent(h.slice(3)));
    return showLibrary();
  }

  // ------------------------------------------------------------ library
  async function showLibrary() {
    $("#player").hidden = true; $("#library").hidden = false; $("#statusGroup").hidden = true;
    $("#crumbs").innerHTML = "";
    video.pause(); video.removeAttribute("src"); video.load();
    try { library = await api("/api/library"); } catch (e) { $("#grid").innerHTML = `<p class="empty">${esc(e.message)}</p>`; return; }
    renderLibrary();
    pollTimer = setInterval(async () => { try { library = await api("/api/library"); renderLibrary(); } catch {} }, 8000);
  }
  function renderLibrary() {
    const q = $("#libSearch").value.trim().toLowerCase();
    const items = library.items;
    const n = { all: items.length, needs_review: 0, changes: 0, approved: 0 };
    items.forEach((i) => (n[i.status] = (n[i.status] || 0) + 1));
    $$("#libTabs button").forEach((b) => { b.querySelector("span").textContent = n[b.dataset.f] || 0; b.classList.toggle("on", b.dataset.f === libFilter); });
    const shown = items.filter((i) => (libFilter === "all" || i.status === libFilter) && (!q || i.name.toLowerCase().includes(q) || i.folder.toLowerCase().includes(q)));
    $("#libEmpty").hidden = items.length > 0;
    $("#grid").innerHTML = shown.map((i) => {
      const open = i.versions.reduce((a, v) => a + v.counts.open, 0);
      const lbl = { needs_review: "Needs review", changes: "Changes needed", approved: "Approved" }[i.status];
      return `<a class="card" href="#/m/${encodeURIComponent(i.id)}">
        <div class="thumb" style="background-image:url('/thumb/${encodeURIComponent(i.id)}')">
          <span class="badge ${i.status}">${lbl}</span>
          ${i.versions.length > 1 ? `<span class="ver">${i.versions.length} versions</span>` : ""}
          <span class="kind">${i.kind === "image" ? "Picture" : "Video"}</span>
        </div>
        <div class="meta"><div class="title" title="${esc(i.name)}">${esc(i.name)}</div>
          <div class="sub">${i.folder ? `<span>${esc(i.folder)}</span>` : ""}<span>${new Date(i.modified * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</span>
          ${open ? `<span class="open">${open} open note${open > 1 ? "s" : ""}</span>` : ""}</div></div></a>`;
    }).join("");
  }
  $("#libTabs").onclick = (e) => { const b = e.target.closest("button"); if (b) { libFilter = b.dataset.f; renderLibrary(); } };
  $("#libSearch").oninput = () => library && renderLibrary();

  // ------------------------------------------------------------ player state
  const video = $("#video"), image = $("#image"), stage = $("#stage"), viewer = $("#viewer"), ink = $("#ink");
  const ctx = ink.getContext("2d");
  let cur = null;            // {id, name, info, review}
  let fps = 30, frames = 1, isStill = false;
  let frameNow = 0, selected = null, range = null, loop = false;
  let drawing = false, tool = "arrow", color = "#ff3b30", pending = [], live = null;
  let pollTimer = null;
  const stopPolling = () => { if (pollTimer) clearInterval(pollTimer); pollTimer = null; };

  async function openMedia(id) {
    $("#library").hidden = true; $("#player").hidden = false; $("#statusGroup").hidden = false;
    selected = null; range = null; loop = false; pending = []; setDrawing(false);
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
      video.onloadedmetadata = () => { layout(); seekFrame(0); };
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
    if (!library) { try { library = await api("/api/library"); } catch { library = { items: [] }; } }
    const stack = library.items.find((i) => i.versions.some((v) => v.id === cur.id));
    const versions = stack ? stack.versions : [];
    let sel = "";
    if (versions.length > 1) {
      sel = `<select id="verSel">${versions.slice().reverse().map((v) => `<option value="${esc(v.id)}" ${v.id === cur.id ? "selected" : ""}>${esc(v.version ? (/_v\d/i.test(v.name) ? "v" : "r") + v.version : v.name)}${v.counts.open ? ` · ${v.counts.open} open` : ""}</option>`).join("")}</select>`;
    }
    const dims = cur.info.width ? `${cur.info.width}×${cur.info.height}${isStill ? "" : ` · ${+fps.toFixed(3)} fps · ${frames} frames`}` : "";
    $("#crumbs").innerHTML = `<a href="#/" class="dim">Library</a><span class="dim">/</span><span class="name" title="${esc(cur.path)}">${esc(cur.name)}</span>${sel}<span class="dim">${dims}</span>`;
    const vs = $("#verSel");
    if (vs) vs.onchange = () => (location.hash = "#/m/" + encodeURIComponent(vs.value));
  }

  function renderStatus() {
    $$("#statusGroup button").forEach((b) => b.classList.toggle("on", b.dataset.status === cur.review.status));
  }
  $("#statusGroup").onclick = async (e) => {
    const b = e.target.closest("button"); if (!b || !cur) return;
    if (!me) await askName();
    const r = await api("/api/status", { id: cur.id, status: b.dataset.status, author: me });
    cur.review = r.review; renderStatus(); library = null;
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
        ${(c.replies || []).length ? `<div class="replies">${c.replies.map((r) => `<div class="reply"><b>${esc(r.author)}</b>${esc(r.text)}</div>`).join("")}</div>` : ""}
        ${c.id === selected ? `<div class="reply-box"><input placeholder="Reply…" data-reply="${c.id}"><button data-act="reply">Send</button></div>` : ""}
        <div class="acts">
          <button data-act="resolve">${c.resolved ? "Reopen" : "Done ✓"}</button>
          ${c.author === me ? `<button data-act="delete">Delete</button>` : ""}
        </div>
      </div>`).join("");
  }
  const when = (s) => { const d = new Date(s); return isNaN(d) ? s : d.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }); };

  $("#clist").addEventListener("click", async (e) => {
    const el = e.target.closest(".cmt"); if (!el) return;
    const id = el.dataset.id, c = cur.review.comments.find((x) => x.id === id);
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
    if (!text && !pending.length) return;
    if (!me) await askName();
    const comment = {
      author: me, text,
      frame: isStill ? null : range ? range[0] : frameNow,
      frame_end: isStill ? null : range ? range[1] : null,
      time: isStill ? null : +((range ? range[0] : frameNow) / fps).toFixed(3),
      drawing: pending,
    };
    $("#sendBtn").disabled = true;
    try {
      const snapshot = await snapshotPNG(pending);
      const r = await api("/api/comment", { id: cur.id, comment, snapshot });
      cur.review = r.review;
      $("#ctext").value = ""; pending = []; range = null; renderRange(); setDrawing(false);
      renderStatus(); renderComments(); renderMarkers(); paint(); library = null;
    } catch (err) { alert("Could not save the note: " + err.message); }
    finally { $("#sendBtn").disabled = false; }
  };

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
    if (isStill) return [];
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
    if ($("#player").hidden) return;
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
    else if (drawing && "paer".includes(k)) setTool({ p: "pen", a: "arrow", r: "rect", e: "ellipse" }[k]);
    else if (k === "escape") { if (drawing) setDrawing(false); else if (selected) { selected = null; renderComments(); renderMarkers(); paint(); } }
  });

  route();
})();
