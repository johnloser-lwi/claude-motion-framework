"use strict";
// Motion Review player: plays a cut, a marker region, a clip or a still, and keeps the
// frame-pinned notes and drawings the server stores next to each file.
//
// Loaded after draw.js (drawShapes) and script-sync.js (scriptSync). The three files share the
// names declared here. Sections, in order: shared state, helpers, playback range and scrubber,
// transport, markers, frame clock, drawing, notes, draft and saving, catalog, opening media,
// phone layout, start-up and input.

// ------------------------------------------------------------- shared state
const projectPath = location.pathname.match(/^\/p\/[a-f0-9]+\//)?.[0] || "/";
const local = (path) => projectPath + path.slice(1); // "/api/x" inside this project
const $ = (id) => document.getElementById(id);
const video = $("cut"),
  ink = $("ink"); // the drawing canvas over the picture
const rail = $("scrub");

// Resolve marker colours, and the category each one stands for unless the cut names its own.
const colors = {
  Green: "#1c9362",
  Purple: "#9950bf",
  Yellow: "#e5a313",
  Pink: "#ec5897",
  Blue: "#308bea",
  Red: "#dc3939",
  Cyan: "#009ebb",
  Orange: "#ef8937",
};
const defaultGroups = {
  Green: "Chapters",
  Purple: "Layouts",
  Yellow: "Graphics",
  Pink: "Highlights",
  Blue: "B-roll",
  Red: "Review",
};
let groups;

// The address remembers what is open: #id=<media>&f=<frame>&color=<filter>&region=<marker>.
const legacyLink = location.hash.match(/^#\/m\/([^?]+)(?:\?(.*))?$/);
let params = new URLSearchParams(legacyLink ? legacyLink[2] : location.hash.slice(1));
if (legacyLink) params.set("id", decodeURIComponent(legacyLink[1]));

// What is open now.
let data, // the cut, clip or still: id, title, frames, fps, timebase, markers
  fps,
  current, // the marker under the playhead
  filter, // the marker colour shown in the list
  visible = [], // markers that pass the filter
  loop = null, // the marker being looped
  comments = [],
  lastFrame = -1,
  busy = false; // a save or upload is in flight

// Drawing on the frame.
let drawing = false,
  tool = "pen",
  pending = [], // finished strokes not saved yet
  stroke, // the stroke under the pointer
  pinned = null;

// A region changes the playback limits only. Frame notes always refer to the original cut.
let region = null,
  preferRegion = false;
const last = (m) => m.frame + m.duration - 1;
const contains = (m, f) => m && f >= m.frame && f <= last(m);

// --------------------------------------------------------------------- helpers
function error(e) {
  $("error").textContent = e.message || String(e);
  $("error").hidden = false;
}
async function api(url, body) {
  const res = await fetch(
    local(url),
    body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
  );
  const value = await res.json();
  if (!res.ok) throw Error(value.error || res.statusText);
  return value;
}
function tc(f) {
  const [n, d, origin] = data.timebase;
  let v = origin + f;
  if (d) {
    const block = n * 600 - 9 * d;
    v += d * (9 * Math.floor(v / block) + Math.floor(Math.max(0, (v % block) - d) / (60 * n - d)));
  }
  const sec = Math.floor(v / n);
  return (
    [Math.floor(sec / 3600) % 24, Math.floor(sec / 60) % 60, sec % 60].map(pad).join(":") + (d ? ";" : ":") + pad(v % n)
  );
}
function pad(n) {
  return String(n).padStart(2, "0");
}
function elapsed(f) {
  const sec = Math.floor(f / fps);
  return (sec >= 3600 ? Math.floor(sec / 3600) + ":" : "") + pad(Math.floor(sec / 60) % 60) + ":" + pad(sec % 60);
}
function frame() {
  return Math.max(0, Math.min(data.frames - 1, Math.floor(video.currentTime * fps + 0.001)));
}
function find(f) {
  return data.markers.findLast((m) => m.frame <= f && f < m.frame + m.duration);
}
function button(text, action) {
  const el = document.createElement("button");
  el.type = "button";
  el.textContent = text;
  el.onclick = action;
  return el;
}
function dot(color) {
  const el = document.createElement("i");
  el.style.backgroundColor = colors[color] || (CSS.supports("color", color) ? color : "#74808a");
  return el;
}
function remember() {
  const hash = new URLSearchParams({ id: data.id, f: frame(), color: filter || "All" });
  if (scriptSync.active()) hash.set("tab", "script");
  if (region) hash.set("region", data.markers.indexOf(region));
  positions.set(data.id, hash);
  if (location.hash !== "#" + hash) history.replaceState(null, "", "#" + hash);
}
function stopLoop() {
  scriptSync.stopListen();
  loop = null;
  $("loop").setAttribute("aria-pressed", "false");
}
function canMove() {
  if (busy || video.readyState < 1 || stroke) return false;
  if (pending.length) error(Error("Save or clear the drawing before leaving this frame."));
  return !pending.length;
}

// ------------------------------------------------- playback range and scrubber
// The scrubber is relative to its visible range. Media, notes and edits
// always use absolute frames in the published video.
function playbackRange() {
  return region || { frame: 0, duration: data.frames };
}
function setRegion(m, keepPreference = false) {
  if (!keepPreference) preferRegion = !!m;
  region = m || null;
  $("full").setAttribute("aria-pressed", !region);
  $("region").setAttribute("aria-pressed", !!region);
  $("regionBar").classList.toggle("stillMode", !!data.image);
  $("regionBar").classList.toggle("regionMode", !!region);
  showRegionTag();
  $("scope").hidden = !!data.clip;
  const range = playbackRange();
  rail.max = range.duration - 1;
  rail.disabled = range.duration === 1;
  rail.setAttribute("aria-label", region ? "Frame in marker" : data.clip ? "Frame in clip" : "Frame in entire cut");
  showPins();
}
// Names the marker being played, beside the bracketed scrubber.
function showRegionTag() {
  const tag = $("regionTag");
  tag.hidden = !region;
  if (!region) return;
  const name = document.createElement("b"),
    length = document.createElement("time");
  name.textContent = region.name;
  length.textContent = elapsed(region.duration);
  tag.title = "Playing only this marker";
  tag.replaceChildren(dot(region.color), name, length);
}
function showPins() {
  $("pins").replaceChildren();
  if (data.image) return;
  const range = playbackRange();
  const pins = document.createDocumentFragment();
  for (const c of comments) {
    if (c.resolved || !contains(range, c.frame)) continue;
    const pin = document.createElement("span");
    pin.style.left = (100 * (c.frame - range.frame)) / Math.max(1, range.duration - 1) + "%";
    pins.append(pin);
  }
  $("pins").append(pins);
}
function syncRange(f) {
  if (data.image) return;
  $("region").disabled = !data.markers.length || !video.readyState;
  $("region").title = current ? "Use the full slider for this marker" : "Jump to the next available marker";
  const range = playbackRange();
  const pos = Math.max(0, Math.min(range.duration - 1, f - range.frame));
  rail.value = pos;
  rail.style.setProperty("--progress", (100 * pos) / Math.max(1, range.duration - 1) + "%");
  rail.setAttribute("aria-valuetext", "Frame " + (pos + 1) + " of " + range.duration + ", " + tc(range.frame + pos));
  const action = reverse || !video.paused ? "Pause" : pos === range.duration - 1 ? "Replay" : "Play";
  if ($("play").title !== action) {
    $("play").title = action;
    $("play").setAttribute("aria-label", action);
    $("startIcon").toggleAttribute("hidden", action !== "Play");
    $("pauseIcon").toggleAttribute("hidden", action !== "Pause");
    $("replayIcon").toggleAttribute("hidden", action !== "Replay");
  }
}
function seek(f) {
  if (!canMove()) return;
  drawMode(false);
  stopLoop();
  pausePlayback();
  const target = Math.min(region ? last(region) : data.frames - 1, Math.max(region ? region.frame : 0, f));
  video.currentTime = (target + 0.22) / fps;
  update(true);
}
function jump(f, m = find(f)) {
  if (!canMove()) return;
  if (preferRegion) setRegion(m, true);
  seek(f);
}

// ------------------------------------------------------------------- transport
// Chrome has no negative playback rate. Seek by elapsed time, skipping
// intermediate frames when decoding takes longer than a frame.
let reverse = null;
function syncSpeed() {
  const rate = reverse ? -reverse.rate : video.playbackRate;
  const speed = $("speed");
  // Shuttling can produce rates outside the menu, e.g. 2.5× after 1.25×.
  speed.value = String(rate);
  if (speed.selectedIndex < 0) {
    const extra = $("shuttleSpeed");
    extra.textContent = rate + "×";
    extra.selected = true;
  }
}
function stopReverse() {
  if (!reverse) return;
  reverse = null;
  syncSpeed();
  syncRange(frame());
  if (!video.seeking) remember();
}
function pausePlayback() {
  stopReverse();
  video.pause();
}
function shuttle(key) {
  scriptSync.stopListen();
  if (key === "k") {
    pausePlayback();
    video.defaultPlaybackRate = video.playbackRate = 1;
    return;
  }
  if (busy || stroke || pending.length || !video.videoWidth) return;
  drawMode(false);
  if (key === "j") {
    const rate = Math.min(8, reverse ? reverse.rate * 2 : 1);
    video.pause();
    video.defaultPlaybackRate = video.playbackRate = 1;
    reverse = { from: frame(), start: performance.now(), rate };
    syncSpeed();
    syncRange(frame());
    return;
  }
  const rate = reverse || video.paused ? 1 : Math.min(8, video.playbackRate * 2);
  stopReverse();
  video.defaultPlaybackRate = video.playbackRate = rate;
  restartAtEnd();
  video.play().catch(error);
}
function reverseTick() {
  if (video.seeking) return;
  const range = loop || region,
    first = range?.frame ?? 0;
  let target = reverse.from - Math.floor(((performance.now() - reverse.start) * fps * reverse.rate) / 1000);
  if (loop && target < first) target = last(loop) - ((first - target - 1) % loop.duration);
  const end = target <= first && !loop;
  target = Math.max(first, target);
  if (target !== frame()) video.currentTime = (target + 0.22) / fps;
  if (end) stopReverse();
}

function restartAtEnd() {
  const range = loop || playbackRange();
  if (frame() >= last(range)) video.currentTime = (range.frame + 0.22) / fps;
}
function togglePlay() {
  if (!canMove()) return;
  if (reverse || !video.paused) return pausePlayback();
  restartAtEnd();
  video.play().catch(error);
}
function prepareRange() {
  $("region").onclick = () => {
    if (region || busy || !video.readyState) return;
    const f = frame(),
      active = find(f);
    const m = active || visible.find((c) => c.frame > f) || visible.at(-1);
    if (!m || (!active && !canMove())) return;
    if (loop && loop !== m) stopLoop();
    setRegion(m);
    if (!active) seek(m.frame);
    update(true);
    remember();
  };
  $("full").onclick = () => {
    preferRegion = false;
    if (!region) return;
    stopLoop();
    setRegion(null);
    update(true);
    remember();
  };
  rail.oninput = () => {
    seek(playbackRange().frame + rail.valueAsNumber);
    syncRange(frame());
  };
  rail.onpointerdown = () => {
    if (canMove()) pausePlayback();
  };
  $("play").onclick = togglePlay;
  video.onclick = togglePlay;
  $("sound").onclick = () => {
    if (video.volume === 0) {
      video.volume = 1;
      video.muted = false;
    } else video.muted = !video.muted;
  };
  function syncSound() {
    const silent = video.muted || video.volume === 0;
    $("waves").toggleAttribute("hidden", silent);
    $("silent").toggleAttribute("hidden", !silent);
    $("sound").title = silent ? "Unmute" : "Mute";
    $("sound").setAttribute("aria-label", $("sound").title);
  }
  video.onvolumechange = syncSound;
  syncSound();
  $("expand").hidden = !document.fullscreenEnabled;
  $("expand").onclick = () => {
    const task = document.fullscreenElement ? document.exitFullscreen() : $("player").requestFullscreen();
    task.catch(error);
  };
  document.addEventListener("fullscreenchange", () => {
    $("enterIcon").toggleAttribute("hidden", !!document.fullscreenElement);
    $("exitIcon").toggleAttribute("hidden", !document.fullscreenElement);
    $("expand").title = document.fullscreenElement ? "Exit full screen" : "Full screen";
    $("expand").setAttribute("aria-label", $("expand").title);
  });
}

// --------------------------------------------------------- markers and filters
function setButtonCount(b, name, count) {
  const number = document.createElement("span");
  number.className = "filterCount";
  number.textContent = count;
  b.replaceChildren(name + " ", number);
}
function filterButton(name, count, action) {
  const b = button(name, action);
  setButtonCount(b, name, count);
  return b;
}
function filters() {
  const keys = ["All", ...new Set(data.markers.map((m) => m.color))];
  for (const key of keys) {
    const count = data.markers.filter((m) => key === "All" || key === m.color).length;
    const b = filterButton(groups[key] || key, count, () => select(key));
    if (key !== "All") b.prepend(dot(key));
    b.dataset.key = key;
    document.querySelector("nav").append(b);
  }
  select(keys.includes(params.get("color")) ? params.get("color") : "All");
}
function select(key) {
  filter = key;
  for (const b of document.querySelectorAll("nav button")) b.setAttribute("aria-pressed", b.dataset.key === key);
  visible = data.markers.filter((m) => key === "All" || m.color === key);
  $("markers").replaceChildren();
  for (const m of visible) {
    const stamp = document.createElement("time"),
      label = document.createElement("span");
    stamp.textContent = elapsed(m.frame);
    label.className = "clipName";
    label.textContent = m.name;
    m.button = button("", () => jump(m.frame, m));
    m.button.append(dot(m.color), label, stamp);
    m.button.title = [(groups[m.color] || m.color) + " · " + tc(m.frame) + " – " + tc(m.frame + m.duration), m.note]
      .filter(Boolean)
      .join("\n");
    $("markers").append(m.button);
  }
  if (!visible.length) $("markers").textContent = "No markers on this cut.";
  update(true);
  if (video.readyState) remember();
}
function step(direction) {
  if (data.clip) {
    const list = filteredClips(),
      i = list.indexOf(stackFor(data.id));
    const next = i < 0 ? (direction > 0 ? list[0] : list.at(-1)) : list[i + direction];
    if (next) openItem(next.versions[0].id);
    return;
  }
  const t = frame();
  const i = visible.indexOf(current);
  const m =
    i !== -1
      ? visible[i + direction]
      : direction > 0
        ? visible.find((c) => c.frame > t)
        : visible.findLast((c) => c.frame < t);
  if (m) jump(m.frame, m);
}

// ----------------------------------------------------------------- frame clock
function update(force = false) {
  const f = frame(),
    cue = region || find(f);
  if (lastFrame === f && !force) return;
  lastFrame = f;
  if (draftFrame === null) $("draftTime").textContent = tc(f);
  scriptSync.track(f);
  $("clock").textContent = data.image ? "Still" : tc(f);
  if (data.clip) {
    syncRange(f);
    if (video.paused) paint();
    return;
  }
  $("loop").disabled = !cue;
  if (cue !== current || force) {
    current = cue;
    for (const m of visible) m.button.setAttribute("aria-current", m === cue);
    if (visible.includes(cue)) {
      const box = $("markers"),
        row = cue.button.getBoundingClientRect(),
        area = box.getBoundingClientRect();
      if (row.top < area.top || row.bottom > area.bottom)
        box.scrollTop += row.top - area.top - (area.height - row.height) / 2;
    }
  }
  syncRange(f);
  if (video.paused) paint();
}
function enforceRange() {
  if (scriptSync.limit()) return;
  if (reverse || video.seeking) return;
  const f = frame();
  if (loop && f > last(loop)) video.currentTime = (loop.frame + 0.22) / fps;
  else if (region && (f > last(region) || (!loop && f === last(region)))) {
    pausePlayback();
    if (f > last(region)) video.currentTime = (last(region) + 0.22) / fps;
  } else if (region && f < region.frame) video.currentTime = (region.frame + 0.22) / fps;
}
function tick() {
  if (reverse) reverseTick();
  else if (data && !loading && !video.paused && !video.seeking) {
    enforceRange();
    update();
  }
  requestAnimationFrame(tick);
}
function paint() {
  const saved = comments
    .filter((c) => !c.resolved && c.frame <= frame() && (c.frame_end ?? c.frame) >= frame())
    .flatMap((c) => c.drawing || []);
  const marks = drawing ? [...pending, ...(stroke ? [stroke] : [])] : video.paused ? saved : [];
  drawShapes(ink.getContext("2d"), ink.width, ink.height, marks, true);
}

// --------------------------------------------------------------------- drawing
const undone = [];
function syncDrawing() {
  $("undo").disabled = $("clear").disabled = !pending.length;
  $("redo").disabled = !undone.length;
  syncDraft();
  paint();
}
function drawMode(on) {
  if (!on && pending.length) return;
  if (on) {
    pausePlayback();
    stopLoop();
  }
  if (!on) {
    undone.length = 0;
    $("undo").disabled = $("redo").disabled = $("clear").disabled = true;
  }
  drawing = on;
  $("stage").classList.toggle("drawing", on);
  $("toolbar").hidden = !on;
  $("draw").setAttribute("aria-pressed", on);
  paint();
}
function prepareDrawing() {
  $("draw").onclick = () => {
    if (!drawing && draftFrame !== null && draftFrame !== frame()) {
      if (!canMove()) return;
      jump(draftFrame);
    }
    drawMode(!drawing);
  };
  for (const b of document.querySelectorAll("[data-tool]"))
    b.onclick = () => {
      tool = b.dataset.tool;
      for (const x of document.querySelectorAll("[data-tool]")) x.setAttribute("aria-pressed", x === b);
    };
  const picker = $("color"),
    presets = $("toolbar").querySelectorAll("[data-color]");
  picker.oninput = () => {
    let custom = true;
    for (const b of presets) {
      const selected = b.dataset.color === picker.value;
      b.setAttribute("aria-pressed", selected);
      if (selected) custom = false;
    }
    picker.parentElement.classList.toggle("selected", custom);
    picker.parentElement.style.setProperty("--swatch", custom ? picker.value : "");
  };
  for (const b of presets) {
    b.style.setProperty("--swatch", b.dataset.color);
    b.onclick = () => {
      picker.value = b.dataset.color;
      picker.oninput();
    };
  }
  const pos = (e) => {
    const r = ink.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height].map(
      (t) => +Math.min(1, Math.max(0, t)).toFixed(5),
    );
  };
  ink.onpointerdown = (e) => {
    if (e.button !== 0 || !drawing || busy || video.seeking || stroke) return;
    ink.setPointerCapture(e.pointerId);
    pinned = frame();
    stroke = { tool, color: $("color").value, w: 0.005, pts: [pos(e)] };
  };
  ink.onpointermove = (e) => {
    if (!stroke) return;
    if (tool === "pen") stroke.pts.push(pos(e));
    else stroke.pts[1] = pos(e);
    paint();
  };
  ink.onpointerup = ink.onpointercancel = () => {
    if (stroke?.pts.length > 1) {
      pending.push(stroke);
      undone.length = 0;
    }
    stroke = null;
    syncDrawing();
  };
  $("undo").onclick = () => {
    if (!pending.length || busy || stroke) return;
    undone.push(pending.pop());
    syncDrawing();
  };
  $("redo").onclick = () => {
    if (!undone.length || busy || stroke || pinned !== frame()) return;
    pending.push(undone.pop());
    syncDrawing();
  };
  $("clear").onclick = () => {
    if (busy || stroke) return;
    pending = [];
    undone.length = 0;
    syncDrawing();
    $("error").hidden = true;
  };
}

// ----------------------------------------------------------------------- notes
const attachments = [];
function addFiles(list) {
  if (!data || loading || busy || !list?.length) return;
  pausePlayback();
  for (const file of list) {
    if (file.size > 2 * 1024 ** 3 || attachments.length >= 50) {
      error(Error("Maximum 50 files per note and 2 GB per file."));
      break;
    }
    const item = { file };
    attachments.push(item);
    const remove = button(file.name + " ×", () => {
      if (busy) return;
      attachments.splice(attachments.indexOf(item), 1);
      remove.remove();
      syncDraft();
    });
    $("uploads").append(remove);
  }
  syncDraft();
}
async function upload() {
  for (const item of attachments) {
    if (item.uploaded) continue;
    const res = await fetch(local("/api/attach?") + new URLSearchParams({ id: data.id, name: item.file.name }), {
      method: "POST",
      body: item.file,
    });
    if (!res.ok) throw Error("Could not attach " + item.file.name);
    item.uploaded = await res.json();
  }
  return attachments.map((a) => a.uploaded);
}
async function changeNote(c, update) {
  const id = data.id;
  try {
    const response = await api("/api/update", {
      id: data.id,
      cid: c.id,
      author: localStorage.getItem("review.name") || "Reviewer",
      ...update,
    });
    if (data.id === id) renderNotes(response.review);
  } catch (err) {
    error(err);
  }
}
function replyTo(c, row) {
  if (row.querySelector("form")) return;
  pausePlayback();
  const form = document.createElement("form"),
    input = document.createElement("input");
  form.className = "replyForm";
  input.required = true;
  input.placeholder = "Reply to this note";
  const send = button("Reply", null);
  send.type = "submit";
  input.setAttribute("aria-label", "Reply to this note");
  form.append(
    input,
    send,
    button("Cancel", () => form.remove()),
  );
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!input.value.trim()) return;
    send.disabled = true;
    await changeNote(c, { reply: input.value.trim() });
    send.disabled = false;
  };
  row.append(form);
  input.focus();
}
function deleteControl(c, replyIndex) {
  const single = replyIndex !== undefined;
  const el = button(single ? "Delete reply" : "Delete", async () => {
    if (busy) return;
    if ($("saved").querySelector("form")) return error(Error("Finish your reply first."));
    pausePlayback();
    const prompt = single
      ? "Permanently delete this reply?"
      : "Permanently delete this note and its replies, snapshot and attached copies?";
    if (!confirm(prompt)) return;
    busy = true;
    el.disabled = true;
    try {
      const result = await api("/api/delete", { id: data.id, cid: c.id, expected: c, replyIndex });
      renderNotes(result.review);
    } catch (err) {
      error(err);
    } finally {
      busy = false;
      el.disabled = false;
    }
  });
  el.className = "deleteNote";
  return el;
}
function noteIcon(el, path) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const shape = document.createElementNS(svg.namespaceURI, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  shape.setAttribute("d", path);
  svg.append(shape);
  el.title = el.textContent;
  el.setAttribute("aria-label", el.title);
  el.replaceChildren(svg);
  el.classList.add("noteIcon");
  return el;
}
function commentHeader(c, number) {
  const meta = document.createElement("div");
  meta.className = "commentMeta";
  const author = c.author || "Reviewer";
  const avatar = document.createElement("b"),
    name = document.createElement("strong");
  avatar.textContent = author
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((s) => Array.from(s)[0])
    .join("")
    .toUpperCase();
  avatar.setAttribute("aria-hidden", "true");
  name.textContent = author;
  name.title = author;
  meta.append(avatar, name);
  const date = new Date(c.created);
  if (Number.isFinite(date.getTime())) {
    const age = document.createElement("time");
    const minutes = Math.max(0, Math.floor((Date.now() - date) / 60000));
    age.dateTime = date.toISOString();
    age.title = date.toLocaleString();
    age.textContent =
      minutes < 1
        ? "now"
        : minutes < 60
          ? minutes + "m"
          : minutes < 1440
            ? Math.floor(minutes / 60) + "h"
            : Math.floor(minutes / 1440) + "d";
    meta.append(age);
  }
  if (c.resolved) {
    const done = document.createElement("span");
    done.className = "done";
    done.textContent = "Resolved";
    meta.append(done);
  }
  const index = document.createElement("small");
  index.textContent = "#" + number;
  meta.append(index);
  return meta;
}
function renderNotes(rev) {
  comments = rev.comments || [];
  $("saved").replaceChildren();
  $("badge").textContent = comments.length || "";
  $("count").textContent = comments.length + " saved";
  const ordered = comments.map((c, i) => ({ c, number: i + 1 })).sort((a, b) => a.c.frame - b.c.frame);
  for (const { c, number } of ordered) {
    const row = document.createElement("article"),
      actions = document.createElement("div");
    actions.className = "control commentActions";
    row.classList.toggle("resolved", !!c.resolved);
    row.append(commentHeader(c, number));
    const b = button(c.text || (c.drawing?.length ? "Drawing" : "Attachment"), () => jump(c.frame));
    const stamp = document.createElement("time");
    stamp.textContent = tc(c.frame) + (c.frame_end != null ? " – " + tc(c.frame_end) : "");
    // Earlier Script Sync comments used a single newline after the quoted passage.
    const quote = c.frame_end != null && c.text?.match(/^(“[^\r\n]*”)(?:\r?\n|$)/);
    if (quote) {
      const passage = document.createElement("span");
      passage.className = "postedQuote";
      passage.textContent = quote[1];
      const message = c.text.slice(quote[0].length).replace(/^\r?\n/, "");
      b.replaceChildren(passage);
      if (message) {
        const body = document.createElement("span");
        body.className = "noteText";
        body.textContent = message;
        b.append(body);
      }
    }
    b.prepend(stamp, " ");
    row.append(b, actions);
    actions.append(
      noteIcon(
        button("Reply", () => replyTo(c, row)),
        "M10 5 3 12l7 7v-5c6 0 9 1 11 5 0-8-4-10-11-10Z",
      ),
      noteIcon(
        button(c.resolved ? "Reopen" : "Resolve", () => changeNote(c, { resolved: !c.resolved })),
        "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6",
      ),
    );
    if (location.protocol === "http:")
      actions.append(noteIcon(deleteControl(c), "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"));
    for (const att of c.attachments || []) {
      const a = document.createElement("a");
      a.href =
        local("/att/") +
        encodeURIComponent(att.file.split("/").pop()) +
        "?" +
        new URLSearchParams({ id: data.id, dl: "1" });
      a.textContent = att.name;
      a.download = att.name;
      row.insertBefore(a, actions);
    }
    for (const [index, reply] of (c.replies || []).entries()) {
      const r = document.createElement("div"),
        who = document.createElement("strong");
      r.className = "reply";
      who.textContent = reply.author;
      r.append(who, " ", reply.text);
      row.append(r);
      if (location.protocol === "http:") r.append(deleteControl(c, index));
    }
    if (c.snapshot) {
      const snap = document.createElement("a");
      snap.href =
        local("/snap/") + encodeURIComponent(c.snapshot.split("/").pop()) + "?id=" + encodeURIComponent(data.id);
      snap.target = "_blank";
      snap.rel = "noopener";
      snap.textContent = "Snapshot";
      actions.append(noteIcon(snap, "M3 5h18v14H3ZM3 17l6-6 4 4 3-3 5 5M16 9h.01"));
    }
    $("saved").append(row);
  }
  showPins();
  paint();
}

// ------------------------------------------------------------ draft and saving
// Follow playback until the reviewer starts a draft, then keep its original frame.
let draftFrame = null,
  draftQuote = null;
function quoteSelection(from, to, text) {
  draftFrame = from;
  draftQuote = { to, text: "“" + text + "”" };
  $("quoteTime").textContent = tc(from) + " – " + tc(to);
  $("quoteText").textContent = draftQuote.text;
  $("quoteText").scrollTop = 0;
  syncDraft();
  $("note").focus({ preventScroll: true });
}
function syncDraft() {
  $("draftQuote").hidden = !draftQuote;
  const hasDraft = draftQuote || $("note").value.trim() || attachments.length || pending.length;
  draftFrame = hasDraft ? (draftFrame ?? frame()) : null;
  $("draftTime").textContent = tc(draftFrame ?? frame());
  $("save").disabled = busy || !hasDraft;
}
async function save(e) {
  e.preventDefault();
  const message = $("note").value.trim();
  const text = draftQuote ? [draftQuote.text, message].filter(Boolean).join("\n\n") : message;
  if (busy || (!text && !pending.length && !attachments.length)) return;
  if (!data.image && (video.seeking || video.readyState < 2))
    return error(Error("Wait for the selected frame to load."));
  pausePlayback();
  const f = frame();
  if (draftFrame !== null && draftFrame !== f) {
    if (canMove()) jump(draftFrame);
    return error(Error("Check the original note frame at " + tc(draftFrame) + " and save again."));
  }
  if (pending.length && pinned !== f)
    return error(Error("The drawing belongs to " + tc(pinned) + ". Return to that frame first."));
  busy = true;
  $("save").disabled = true;
  $("note").disabled = true;
  try {
    const snap = document.createElement("canvas");
    snap.width = ink.width;
    snap.height = ink.height;
    const ctx = snap.getContext("2d");
    ctx.drawImage(data.image ? $("still") : video, 0, 0, snap.width, snap.height);
    drawShapes(ctx, snap.width, snap.height, pending, false);
    const comment = {
      text,
      frame: f,
      time: f / fps,
      author: localStorage.getItem("review.name") || "Reviewer",
      drawing: pending,
    };
    if (draftQuote) comment.frame_end = draftQuote.to;
    comment.attachments = await upload();
    const result = await api("/api/comment", { id: data.id, comment, snapshot: snap.toDataURL("image/png") });
    pending = [];
    attachments.length = 0;
    $("uploads").replaceChildren();
    $("note").value = "";
    $("error").hidden = true;
    draftQuote = null;
    draftFrame = null;
    drawMode(false);
    renderNotes(result.review);
  } catch (err) {
    error(err);
  } finally {
    busy = false;
    $("note").disabled = false;
    syncDraft();
  }
}
// One-time transfer from a browser-only player. No other tab or origin is queried.
async function importNotes(file) {
  if (!file || busy) return;
  pausePlayback();
  busy = true;
  $("save").disabled = $("import").disabled = true;
  $("error").hidden = true;
  try {
    const source = JSON.parse(await file.text());
    if (!Array.isArray(source.notes)) throw Error("Select the JSON text notes from the browser-only player.");
    if (Number(source.frames) !== data.frames || !Number.isFinite(+source.fps) || Math.abs(+source.fps - fps) > 0.001)
      throw Error("These notes have a different cut length or frame rate.");
    const notes = source.notes.map(({ frame, tc: stamp, note }) => {
      if (
        !Number.isInteger(frame) ||
        frame < 0 ||
        frame >= data.frames ||
        (stamp && stamp !== tc(frame)) ||
        typeof note !== "string" ||
        !note.trim()
      )
        throw Error("Check the original note text, frames and starting timecode before importing.");
      return { frame, text: note.trim(), time: frame / fps, author: localStorage.getItem("review.name") || "Reviewer" };
    });
    const media = await api("/api/media?id=" + encodeURIComponent(data.id));
    let review = media.review,
      added = 0;
    for (const note of notes) {
      if ((review.comments || []).some((c) => c.frame === note.frame && c.text === note.text)) continue;
      review = (await api("/api/comment", { id: data.id, comment: note })).review;
      added++;
      renderNotes(review);
    }
    renderNotes(review);
    $("count").textContent += " · " + added + " imported";
  } catch (err) {
    error(err);
  } finally {
    busy = false;
    $("import").disabled = false;
    syncDraft();
  }
}
function download() {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob(
      [JSON.stringify({ id: data.id, cut: data.title, fps: data.fps, frames: data.frames, comments }, null, 2)],
      { type: "application/json" },
    ),
  );
  link.download = data.id.split("/").pop().split(":").pop() + "-notes.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
}

// ------------------------------------------- catalog: cuts, clips and versions
let catalog,
  loading = false,
  syncing = false;
const positions = new Map(),
  modes = new Map();
const stackFor = (id) => catalog.clips.find((s) => s.versions.some((v) => v.id === id));
const isCut = (id) => catalog.cuts.some((c) => c.id === id);
const dirty = () =>
  busy ||
  !!draftQuote ||
  stroke ||
  pending.length ||
  attachments.length ||
  $("note").value.trim() ||
  $("saved").querySelector("form");
let clipFilter = "All";
function clipFilters() {
  const nav = document.querySelector("nav");
  const keys = ["All", "Updated", ...new Set(catalog.clips.map((s) => s.color || "Uncategorized"))];
  if (!keys.includes(clipFilter)) clipFilter = "All";
  nav.replaceChildren();
  for (const key of keys) {
    const count = catalog.clips.filter((s) => matchesClip(s, key)).length;
    const name = key === "All" || key === "Updated" ? key : catalog.groups?.[key] || defaultGroups[key] || key;
    const b = filterButton(name, count, () => {
      clipFilter = key;
      for (const item of nav.children) item.setAttribute("aria-pressed", item === b);
      clipRows();
    });
    if (key !== "All") b.prepend(dot(key === "Updated" ? "#ffbf66" : key));
    b.setAttribute("aria-pressed", key === clipFilter);
    nav.append(b);
  }
  clipRows();
}
function matchesClip(s, key) {
  return key === "All" || (key === "Updated" ? s.updated : (s.color || "Uncategorized") === key);
}
const filteredClips = () =>
  catalog.clips.filter(
    (s) =>
      matchesClip(s, clipFilter) &&
      (s.folder + "/" + s.name).toLowerCase().includes($("search").value.trim().toLowerCase()),
  );
function clipRows() {
  const box = $("markers");
  box.replaceChildren();
  const active = stackFor(data.id);
  for (const s of filteredClips()) {
    const chosen = s === active;
    const row = button((s.folder ? s.folder + " / " : "") + s.name, () =>
      openItem(chosen ? data.id : s.versions[0].id),
    );
    const label = document.createElement("span");
    label.className = "clipName";
    label.textContent = row.textContent;
    row.replaceChildren(dot(s.color || "Uncategorized"), label);
    row.title = catalog.groups?.[s.color] || defaultGroups[s.color] || s.color || "Uncategorized";
    if (s.updated) {
      const badge = document.createElement("span");
      badge.className = "updated";
      badge.textContent = "Updated";
      row.append(badge);
    }
    const count = document.createElement("time");
    count.textContent = s.versions.length === 1 ? "1 version" : s.versions.length + " versions";
    row.append(count);
    row.setAttribute("aria-current", chosen);
    box.append(row);
  }
  if (!box.children.length) box.textContent = "No matching clips.";
}
function controls() {
  const clip = data?.clip,
    id = data?.id;
  $("timelineMode").disabled = !catalog.current || loading;
  $("clipMode").disabled = !catalog.clips.length || loading;
  $("timelineMode").setAttribute("aria-pressed", !!id && !clip);
  $("clipMode").setAttribute("aria-pressed", !!clip);
  const versions = clip ? stackFor(id)?.versions || [] : catalog.cuts;
  $("version").replaceChildren(
    ...versions.map(
      (v, i) =>
        new Option(v.name.replace(/^\d+:/, "") + (i === 0 ? " · Latest" : "") + (v.updated ? " · Updated" : ""), v.id),
    ),
  );
  $("version").value = id || "";
  $("version").disabled = loading || !versions.length;
  $("latest").hidden = !versions.length || versions[0].id === id;
  $("latest").disabled = loading;
  $("latest").onclick = () => openItem(versions[0].id);
  const filename = versions.find((v) => v.id === id)?.name.replace(/^\d+:/, "");
  $("title").textContent = filename || data?.title || "Timeline review";
  $("version").title = $("version").selectedOptions[0]?.textContent || "Version";
  if (clip) clipFilters();
}
async function syncCatalog() {
  if (syncing || loading) return;
  syncing = true;
  try {
    const next = await api("/api/review?revision=" + (catalog?.revision || ""));
    if (loading) return;
    if (!next.cuts) return await scriptSync.poll();
    const first = !catalog;
    if (
      data &&
      !next.cuts.some((c) => c.id === data.id) &&
      !next.clips.some((s) => s.versions.some((v) => v.id === data.id))
    ) {
      error(Error("The active file was removed. Restore the reviewed version before continuing."));
      return;
    }
    catalog = next;
    controls();
    if (data) {
      scriptSync.load(true);
      return;
    }
    const requested = first && params.get("id");
    if (requested && !isCut(requested) && !stackFor(requested)) {
      error(Error("The linked round is unavailable. Choose a mode to open another version."));
      return;
    }
    const id = requested || catalog.current || catalog.clips[0]?.versions[0].id;
    if (id) await openItem(id, true);
    else $("notice").textContent = "Waiting for a published cut or clip.";
  } finally {
    syncing = false;
  }
}

// ------------------------------------------------ opening a cut, clip or still
// A new render may still be converting for the browser. Shows progress until it is ready.
async function waitForPreview(preview, query) {
  const deadline = Date.now() + 300000;
  while (preview && preview.state !== "ready") {
    if (Date.now() > deadline) throw Error("Preview is still processing. Try this version again later.");
    if (preview.state === "failed") throw Error(preview.error || "Preview failed");
    $("notice").textContent = "Preparing preview · " + Math.round(100 * (preview.progress || 0)) + "%";
    await new Promise((resolve) => setTimeout(resolve, 700));
    preview = await api("/api/preview" + query);
  }
}
// A clip or still has no timeline of its own: describe it in the shape a cut has.
function clipTimeline(id, media, image) {
  return {
    client: catalog.client,
    id,
    title: media.name,
    clip: true,
    image,
    markers: [],
    groups: {},
    frames: image ? 1 : media.info.frames,
    fps: image ? "1" : media.info.fps_exact,
    timebase: [Math.round(media.info.fps || 1), 0, 0],
  };
}
function unloadMedia() {
  video.onpause = video.onseeked = video.onloadedmetadata = video.onloadeddata = video.onerror = null;
  video.removeAttribute("src");
  video.load();
  const still = $("still");
  still.onload = still.onerror = null;
  still.removeAttribute("src");
}
// Clears everything that belonged to the previous item and sets the page up for `next`.
function resetReview(next, targetParams, image) {
  data = next;
  params = targetParams;
  const [n, d = 1] = data.fps.split("/").map(Number);
  fps = n / d;
  groups = { ...defaultGroups, ...data.groups };
  draftFrame = null;
  current = pinned = null;
  lastFrame = -1;
  visible = [];
  comments = [];
  filter = "All";
  stopLoop();
  setRegion(null);
  drawMode(false);
  $("notice").textContent = "";
  document.title = data.title + " • Review";
  $("client").textContent = data.client || "Motion review";
  $("spec").textContent = image ? "Still" : Number(fps.toFixed(3)) + " fps";
  $("saved").replaceChildren();
  $("count").textContent = "";
  $("save").disabled = $("import").disabled = true;
  $("loop").hidden = $("import").hidden = !!data.clip;
  video.defaultPlaybackRate = video.playbackRate = 1;
  $("search").hidden = !data.clip;
  const nav = document.querySelector("nav");
  nav.replaceChildren();
  nav.hidden = false;
  nav.setAttribute("aria-label", data.clip ? "Filter clips by category or updates" : "Filter by marker");
  if (!data.clip) filters();
  scriptSync.load(false);
  $("still").hidden = !image;
  video.hidden = image;
  document.querySelector(".layout").hidden = false;
}
// Loads the picture, then sizes the stage, shows the notes and returns to the remembered frame.
function showMedia(id, image, review) {
  const still = $("still");
  const ready = (width, height) => {
    resetPhonePlayer();
    const aspect = width / height;
    video.style.aspectRatio = String(aspect);
    $("player").style.setProperty("--aspect", aspect);
    ink.width = Math.min(1920, width);
    ink.height = Math.round(ink.width / aspect);
    renderNotes(review);
    const target = Number(params.get("f"));
    const marker = data.markers[params.get("region")];
    if (contains(marker, target)) setRegion(marker);
    if (!image && Number.isInteger(target) && target > 0) seek(target);
    update(true);
    remember();
  };
  const enable = () => {
    $("import").disabled = busy;
    syncDraft();
    update(true);
  };
  const failed = () => error(Error("This version could not be played. Check the local media."));
  if (image) {
    still.onload = () => {
      ready(still.naturalWidth, still.naturalHeight);
      enable();
    };
    still.onerror = failed;
    still.src = local("/media/") + encodeURIComponent(id);
  } else {
    video.onloadedmetadata = () => ready(video.videoWidth, video.videoHeight);
    video.onloadeddata = enable;
    video.onerror = failed;
    video.onpause = video.onseeked = () => {
      enforceRange();
      update(true);
      if (!reverse && !video.seeking) remember();
    };
    video.src = local("/media/") + encodeURIComponent(id);
    video.preload = "auto";
  }
}
async function openItem(id, initial = false) {
  if (loading || !id) return;
  if (data?.id === id) {
    controls();
    return;
  }
  if (dirty()) {
    controls();
    error(Error("Save or clear your draft, drawing, files or reply before switching."));
    return;
  }
  if (!isCut(id) && !stackFor(id)) {
    error(Error("This version is unavailable. Select another cut or clip."));
    return;
  }
  loading = true;
  controls();
  $("error").hidden = true;
  if (data) {
    pausePlayback();
    remember();
  }
  const layout = document.querySelector(".layout");
  layout.inert = true;
  try {
    const query = "?id=" + encodeURIComponent(id);
    const media = await api("/api/media" + query);
    await waitForPreview(media.preview, query);
    const image = media.info.kind === "image";
    const next = isCut(id) ? await api("/api/timeline" + query) : clipTimeline(id, media, image);
    if (!next.id || !next.frames || !next.fps) throw Error("Check the selected media and refresh.");
    const targetParams = initial ? params : positions.get(id) || new URLSearchParams();
    unloadMedia();
    modes.set(!!next.clip, id);
    resetReview(next, targetParams, image);
    showMedia(id, image, media.review);
  } catch (err) {
    $("notice").textContent = "";
    error(err);
  } finally {
    loading = false;
    layout.inert = false;
    controls();
  }
}

// ---------------------------------------------------------------- phone layout
// Spend the first part of an upward phone swipe on the player. Once small,
// leave scrolling to the panel. Pull down at its top to recover the frame.
function preparePhonePlayer() {
  const phone = matchMedia("(max-width:767.98px) and (orientation:portrait)");
  const layout = document.querySelector(".layout"),
    screen = document.querySelector(".screen");
  const main = document.querySelector("main");
  let offset = 0,
    gesture = null;
  function reset() {
    offset = 0;
    gesture = null;
    screen.style.removeProperty("--phone-height");
  }
  function resizeByScroll(target, dy) {
    if (
      !phone.matches ||
      main.classList.contains("keyboard") ||
      document.fullscreenElement ||
      drawing ||
      !dy ||
      target.closest("textarea,input,select,#scriptSelection,#extras")
    )
      return false;
    const panel = target.closest("#transcript,#markers,#saved,#scriptPanel,#browsePanel,#notes");
    if (dy < 0 && panel?.scrollTop > 1) return false;
    const full = screen.getBoundingClientRect().height + offset;
    const next = Math.max(0, Math.min(full - 92, offset + dy));
    if (Math.abs(next - offset) < 0.1) return false;
    offset = next;
    if (offset) screen.style.setProperty("--phone-height", full - offset + "px");
    else screen.style.removeProperty("--phone-height");
    return true;
  }
  layout.addEventListener(
    "wheel",
    (e) => {
      if (!e.ctrlKey && Math.abs(e.deltaY) > Math.abs(e.deltaX) && resizeByScroll(e.target, e.deltaY))
        e.preventDefault();
    },
    { passive: false },
  );
  layout.addEventListener(
    "touchstart",
    (e) => {
      const p = e.touches[0];
      gesture = phone.matches && e.touches.length === 1 ? { x: p.clientX, y: p.clientY, claimed: false } : null;
    },
    { passive: true },
  );
  layout.addEventListener(
    "touchmove",
    (e) => {
      if (!gesture || e.touches.length !== 1 || !e.cancelable) return;
      const p = e.touches[0],
        dy = gesture.y - p.clientY;
      if (!gesture.claimed) {
        if (Math.abs(dy) < 5) return;
        if (Math.abs(gesture.x - p.clientX) > Math.abs(dy)) {
          gesture = null;
          return;
        }
      }
      gesture.y = p.clientY;
      const before = offset;
      if (resizeByScroll(e.target, dy)) gesture.claimed = true;
      if (!gesture.claimed) return;
      e.preventDefault();
      const panel = e.target.closest("#transcript,#markers,#saved");
      if (panel) panel.scrollTop += dy - (offset - before);
    },
    { passive: false },
  );
  phone.addEventListener("change", reset);
  let width = 0;
  new ResizeObserver(() => {
    if (width !== screen.clientWidth) {
      width = screen.clientWidth;
      reset();
    }
  }).observe(screen);
  function fitKeyboard() {
    const view = window.visualViewport;
    if (!view || view.scale !== 1) return;
    document.documentElement.style.setProperty("--available", view.height + "px");
    main.classList.toggle("keyboard", innerHeight - view.height > 100);
  }
  fitKeyboard();
  window.visualViewport?.addEventListener("resize", fitKeyboard);
  return reset;
}
const resetPhonePlayer = preparePhonePlayer();

// ---------------------------------------------------------- start-up and input
// Opening a link, switching between timeline and clips, choosing a version.
function bindNavigation() {
  window.addEventListener("hashchange", () => {
    const link = new URLSearchParams(location.hash.slice(1));
    if (!catalog || !link.has("id")) return;
    if (loading || dirty()) {
      if (data) remember();
      error(Error("Finish the current review action before opening a link."));
      return;
    }
    if (data?.id === link.get("id")) {
      setRegion(null);
      const target = Number(link.get("f") || 0);
      const marker = data.markers[link.get("region")];
      if (contains(marker, target)) setRegion(marker);
      if (Number.isInteger(target)) seek(target);
    } else {
      params = link;
      openItem(link.get("id"), true);
    }
  });
  for (const select of document.querySelectorAll("select")) select.addEventListener("change", () => select.blur());
  $("timelineMode").onclick = () => {
    if (!data?.clip) return;
    openItem(isCut(modes.get(false)) ? modes.get(false) : catalog.current);
  };
  $("clipMode").onclick = () =>
    openItem(stackFor(modes.get(true)) ? modes.get(true) : catalog.clips[0]?.versions[0].id);
  $("version").onchange = (e) => openItem(e.target.value);
  $("search").oninput = clipRows;
}
// Speed, marker stepping and the marker loop.
function bindPlayback() {
  video.onratechange = syncSpeed;
  $("speed").onchange = () => {
    const rate = Number($("speed").value);
    stopReverse();
    video.defaultPlaybackRate = video.playbackRate = rate;
    syncSpeed();
  };
  video.ontimeupdate = () => {
    if (!video.paused) enforceRange();
  };
  video.onplay = () => {
    if (video.paused) return;
    stopReverse();
    if (pending.length) pausePlayback();
    else drawMode(false);
    syncRange(frame());
  };
  video.onended = () => {
    if (loop) {
      video.currentTime = (loop.frame + 0.22) / fps;
      video.play().catch(error);
    }
  };
  $("prev").onclick = () => step(-1);
  $("next").onclick = () => step(1);
  $("loop").onclick = () => {
    stopReverse();
    if (loop) return stopLoop();
    if (!current || !canMove()) return;
    drawMode(false);
    loop = current;
    $("loop").setAttribute("aria-pressed", true);
    video.currentTime = (loop.frame + 0.22) / fps;
    video.play().catch(error);
  };
}
// The comment box: attachments (button, paste, drop), Shift+Enter to send, note files.
function bindComposer() {
  $("attach").onclick = () => {
    pausePlayback();
    $("files").click();
  };
  $("files").onchange = () => {
    addFiles($("files").files);
    $("files").value = "";
  };
  document.addEventListener("paste", (e) => {
    if (e.clipboardData.files.length) {
      e.preventDefault();
      addFiles(e.clipboardData.files);
    }
  });
  document.addEventListener("dragover", (e) => e.preventDefault());
  document.addEventListener("drop", (e) => {
    e.preventDefault();
    addFiles(e.dataTransfer.files);
  });
  $("note").oninput = syncDraft;
  $("note").onkeydown = (e) => {
    if (e.key !== "Enter" || !e.shiftKey || e.ctrlKey || e.altKey || e.metaKey || e.isComposing || e.defaultPrevented)
      return;
    e.preventDefault();
    if (!e.repeat) $("save").click();
  };
  $("note").onfocus = () => pausePlayback();
  $("import").onclick = () => {
    pausePlayback();
    $("legacy").click();
  };
  $("legacy").onchange = () => {
    importNotes($("legacy").files[0]);
    $("legacy").value = "";
  };
  $("removeQuote").onclick = () => {
    if (busy) return;
    draftQuote = null;
    syncDraft();
    $("note").focus({ preventScroll: true });
  };
  $("feedback").onsubmit = save;
  $("download").onclick = download;
}

// Keyboard shortcuts. Each returns true when the key was its own, so the next one is not tried.
const noModifiers = (e) => !e.metaKey && !e.ctrlKey && !e.altKey;
let holdingK = false;

// Cmd/Ctrl+Z and Shift+Cmd/Ctrl+Z while drawing.
function undoShortcut(e, key) {
  if (
    !drawing ||
    key !== "z" ||
    !(e.ctrlKey || e.metaKey) ||
    e.altKey ||
    e.isComposing ||
    e.defaultPrevented ||
    e.target.closest("textarea,input:not([type=range],[type=color]),select,[contenteditable]")
  )
    return false;
  e.preventDefault();
  if (!e.repeat) $(e.shiftKey ? "redo" : "undo").click();
  return true;
}
// J K L: reverse, pause, forward. Holding K with J or L moves five frames.
function shuttleShortcut(e, key) {
  if (
    data.image ||
    !["j", "k", "l"].includes(key) ||
    !noModifiers(e) ||
    e.isComposing ||
    e.target.closest("textarea,input:not([type=range]),[contenteditable],select")
  )
    return false;
  e.preventDefault();
  if (e.repeat) return true;
  if (key === "k") holdingK = true;
  if (!holdingK || key === "k") {
    shuttle(key);
    return true;
  }
  if (!busy && !stroke && !pending.length && video.videoWidth) {
    pausePlayback();
    drawMode(false);
    const bounds = loop || region;
    const target = Math.min(
      bounds ? last(bounds) : data.frames - 1,
      Math.max(bounds?.frame ?? 0, frame() + (key === "j" ? -5 : 5)),
    );
    video.currentTime = (target + 0.22) / fps;
    update(true);
  }
  return true;
}
// Space: play or pause.
function playShortcut(e) {
  if (
    data.image ||
    e.code !== "Space" ||
    e.target.closest("textarea,select,input:not([type=range]),form,article,[contenteditable],a,#toolbar,.barModes") ||
    !noModifiers(e)
  )
    return false;
  e.preventDefault();
  if (!e.repeat) togglePlay();
  return true;
}
// Comma and full stop: one frame back or forward.
function frameShortcut(e) {
  if (
    data.image ||
    !noModifiers(e) ||
    e.isComposing ||
    e.target.closest("textarea,input:not([type=range]),select,[contenteditable]") ||
    (e.key !== "," && e.key !== ".")
  )
    return false;
  e.preventDefault();
  seek(frame() + (e.key === "." ? 1 : -1));
  return true;
}
// Arrows: previous or next marker. D: draw.
function buttonShortcut(e) {
  if (e.target.closest("textarea,input,video,select") || !noModifiers(e)) return;
  const act = { ArrowLeft: "prev", ArrowRight: "next", d: "draw" }[e.key];
  if (act) {
    e.preventDefault();
    $(act).click();
  }
}
function bindKeyboard() {
  // Browsers can turn on :focus-visible for a clicked control after a playback shortcut.
  const root = document.documentElement;
  document.addEventListener("pointerdown", () => root.classList.remove("tabFocus"), true);
  document.addEventListener(
    "keydown",
    (e) => {
      if (e.key === "Tab") root.classList.add("tabFocus");
    },
    true,
  );
  document.addEventListener("keyup", (e) => {
    if (e.key.toLowerCase() === "k") holdingK = false;
  });
  window.addEventListener("blur", () => {
    holdingK = false;
  });
  document.addEventListener("keydown", (e) => {
    if (!data || loading) return;
    const key = e.key.toLowerCase();
    if (undoShortcut(e, key) || shuttleShortcut(e, key) || playShortcut(e) || frameShortcut(e)) return;
    buttonShortcut(e);
  });
}
// Coming back to the window refreshes the notes; leaving with unsaved work asks first.
function bindWindow() {
  window.addEventListener("focus", async () => {
    if (!data || loading || dirty()) return;
    const id = data.id;
    try {
      const m = await api("/api/media?id=" + encodeURIComponent(id));
      if (data.id === id && !loading && !dirty()) renderNotes(m.review);
    } catch (err) {
      error(err);
    }
  });
  window.addEventListener("beforeunload", (e) => {
    if (dirty()) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
}
async function init() {
  prepareDrawing();
  prepareRange();
  scriptSync.init();
  bindNavigation();
  bindPlayback();
  bindComposer();
  bindKeyboard();
  bindWindow();
  await syncCatalog();
  setInterval(() => syncCatalog().catch(error), 2000);
  requestAnimationFrame(tick);
}
init().catch(error);
