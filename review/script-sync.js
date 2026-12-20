"use strict";
// Word times are relative to the media. The player's clock adds the Resolve origin.
const scriptSync = (() => {
  let items = [],
    gaps = [],
    repeats = [],
    selected,
    previous,
    activePara;
  let generation = 0,
    follow = true,
    listenEnd = null,
    signature = "";
  const active = () => !$("scriptPanel").hidden;
  const tabs = () => document.querySelector(".sideTabs");
  const firstFrame = (t) => Math.min(data.frames - 1, Math.floor(t * fps + 1e-6));
  const endFrame = (t) => Math.min(data.frames - 1, Math.ceil(t * fps - 1e-6) - 1);
  const clean = (s) => s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
  function stopListen() {
    listenEnd = null;
  }
  function limit() {
    if (listenEnd === null || video.seeking) return false;
    // A selection can continue across a marker boundary or an unmarked gap.
    if (preferRegion) {
      const f = Math.min(frame(), listenEnd);
      if (!contains(region, f)) setRegion(find(f), true);
    }
    if (frame() < listenEnd) return true;
    const end = listenEnd;
    stopListen();
    pausePlayback();
    if (frame() !== end) video.currentTime = (end + 0.22) / fps;
    return true;
  }
  const compact = matchMedia("(max-width:1199.98px)");
  const notesOpen = () => compact.matches && $("notesTab").getAttribute("aria-pressed") === "true";
  function choose(on, save = true, notes = false) {
    notes = notes && compact.matches;
    $("notesTab").setAttribute("aria-pressed", notes);
    $("notes").hidden = compact.matches && !notes;
    $("browsePanel").hidden = on || notes;
    $("scriptPanel").hidden = !on;
    $("browseTab").setAttribute("aria-pressed", !on && !notes);
    $("scriptTab").setAttribute("aria-pressed", on);
    if (on) {
      previous = null;
      if (data) track(frame());
    } else clear();
    if (save && video.readyState) remember();
  }
  function setFollow(on) {
    follow = on;
    $("follow").setAttribute("aria-pressed", on);
    if (on) {
      previous = null;
      if (data) track(frame());
    }
  }
  function reveal(el) {
    const box = $("transcript"),
      r = el.getBoundingClientRect(),
      outer = box.getBoundingClientRect();
    if (r.top < outer.top || r.bottom > outer.bottom) box.scrollTop += r.top - outer.top - outer.height * 0.32;
  }
  function track(f) {
    if (!active() || !items.length) return;
    let lo = 0,
      hi = items.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (items[mid].frame <= f) lo = mid + 1;
      else hi = mid;
    }
    const row = items[lo - 1],
      item = row && row.last >= f ? row : null;
    if (item === previous && item) return;
    previous?.el.classList.remove("spoken");
    const para = row?.para && row.para.end >= f ? row.para : null;
    if (para !== activePara) {
      activePara?.el.classList.remove("speaking");
      para?.el.classList.add("speaking");
      activePara = para;
    }
    previous = item;
    if (item) {
      item.el.classList.add("spoken");
      if (follow && !selected) reveal(item.el);
    }
  }
  let revision = -1;
  let selectionTimer,
    flags = [],
    dragging = false;
  // Keep the actions outside normal layout. Anchor to the visible portion of
  // the selection, including when the transcript and page scroll separately.
  function placeMenu() {
    if (!selected || !active()) return;
    const menu = $("scriptSelection"),
      box = $("transcript").getBoundingClientRect();
    const view = window.visualViewport;
    const left = view?.offsetLeft || 0,
      top = view?.offsetTop || 0;
    const right = left + (view?.width || document.documentElement.clientWidth);
    const bottom = top + (view?.height || window.innerHeight);
    const first = selected.items[0].el.getBoundingClientRect();
    const last = selected.items.at(-1).el.getBoundingClientRect();
    const start = Math.max(box.top, first.top, top),
      end = Math.min(box.bottom, last.bottom, bottom);
    menu.hidden = end <= start || box.right < left || box.left > right;
    if (menu.hidden) return;
    if (matchMedia("(max-width:767.98px) and (orientation:portrait)").matches) {
      menu.classList.toggle("above", end > bottom - menu.offsetHeight - 10);
      return;
    }
    const pad = 10;
    menu.style.maxWidth = Math.max(0, right - left - 2 * pad) + "px";
    const width = menu.offsetWidth,
      height = menu.offsetHeight;
    const center = last.top < first.bottom ? (first.left + last.right) / 2 : (box.left + box.right) / 2;
    const above = start - top,
      below = bottom - end;
    const y = above >= height + 2 * pad || above > below ? start - height - pad : end + pad;
    menu.style.left = Math.round(Math.max(left + pad, Math.min(center - width / 2, right - width - pad))) + "px";
    menu.style.top = Math.round(Math.max(top + pad, Math.min(y, bottom - height - pad))) + "px";
  }
  function releaseSelection() {
    clearTimeout(selectionTimer);
    const selection = window.getSelection();
    if (selection.anchorNode && $("transcript").contains(selection.anchorNode)) selection.removeAllRanges();
  }
  function clear(native = true) {
    if (native) releaseSelection();
    if (selected) for (const item of selected.items) item.el.classList.remove("picked");
    selected = null;
    $("scriptSelection").hidden = true;
  }
  function pick(list, native = true) {
    if (!list.length || busy) return;
    stopListen();
    pausePlayback();
    clear(native);
    const from = list[0].frame,
      to = Math.max(from, list.at(-1).last);
    const text = list.map((i) => i.text).join(" ");
    selected = { items: list, from, to, text };
    for (const item of list) item.el.classList.add("picked");
    $("selectionInfo").textContent = tc(from) + " – " + tc(to) + " · " + ((to - from + 1) / fps).toFixed(2) + " s";
    $("scriptSelection").hidden = false;
    showActions();
  }
  function go(item) {
    if (!canMove()) return;
    clear();
    jump(item.frame);
    if (item.gap || item.flags?.length) pick([item]);
  }
  function next(list) {
    if (!list.length || !canMove()) return;
    const item = list.find((w) => w.frame > frame()) || list[0];
    go(item);
    if (item.repeat) pick(item.repeat);
    reveal(item.el);
    placeMenu();
  }
  function readSelection() {
    const selection = window.getSelection();
    if (dragging || !active() || !selection.rangeCount || selection.isCollapsed) return;
    const range = selection.getRangeAt(0),
      box = $("transcript");
    if (!box.contains(range.startContainer) || !box.contains(range.endContainer)) return;
    const start = range.startContainer.parentElement?.closest(".word");
    const end = range.endContainer.parentElement?.closest(".word");
    const candidates = start && end ? items.slice(+start.dataset.index, +end.dataset.index + 1) : items;
    const list = candidates.filter(
      (i) =>
        !i.gap &&
        range.intersectsNode(i.el) &&
        !(range.endContainer.parentElement === i.el && range.endOffset === 0) &&
        !(range.startContainer.parentElement === i.el && range.startOffset === i.el.textContent.length),
    );
    if (list.length) {
      pick(items.slice(list[0].index, list.at(-1).index + 1), false);
      if (canMove() && frame() !== list[0].frame) jump(list[0].frame);
    }
  }
  function showActions() {
    const attached = selected ? Array.from(new Set(selected.items.flatMap((i) => i.flags || []))) : [];
    $("flag").hidden = !!attached.length;
    $("unflag").hidden = !attached.length;
    $("unflag").textContent = attached.length > 1 ? "Unflag " + attached.length + " ranges" : "Unflag";
    $("unflag").onclick = () => unflag(attached, false);
    $("clearFlags").disabled = !flags.length;
    setButtonCount($("clearFlags"), compact.matches ? "Clear" : "Clear flags", flags.length);
    $("clearFlags").setAttribute("aria-label", "Clear " + flags.length + " removal flags");
    placeMenu();
  }
  function applyFlags(state) {
    if (!state.flags || state.revision < revision) return;
    revision = state.revision;
    flags = state.flags;
    markFlags();
  }
  async function poll() {
    if (!data || data.image || busy || (!active() && revision >= 0)) return;
    const id = data.id,
      seq = generation;
    const state = await api("/api/script-flags?id=" + encodeURIComponent(id) + "&revision=" + revision);
    if (seq === generation && id === data.id) applyFlags(state);
  }
  async function save(change, message) {
    if (busy) return;
    const id = data.id;
    busy = true;
    $("flag").disabled = true;
    releaseSelection();
    try {
      const state = await api("/api/script-flags", { id, revision, ...change });
      if (id !== data.id) return;
      if (change.action === "remove") clear();
      applyFlags(state);
      $("guide").textContent = message;
    } catch (err) {
      error(err);
    } finally {
      busy = false;
      $("flag").disabled = false;
    }
  }
  function unflag(list, all) {
    if (!list.length || busy) return;
    if ((all || list.length > 1) && !confirm("Clear " + list.length + " removal flag(s) on this version?")) return;
    return save({ action: "remove", ids: list.map((f) => f.id) }, "Removal flags cleared.");
  }
  function flag() {
    if (!selected || busy) return;
    const { from, to, text, items: tokens } = selected;
    if (tokens.some((i) => i.flags?.length)) return;
    return save(
      {
        action: "add",
        text,
        frame: from,
        frame_end: to,
        author: localStorage.getItem("review.name") || "Reviewer",
        script_range: [tokens[0].index, tokens.at(-1).index],
      },
      "Flagged for removal.",
    );
  }
  function markFlags() {
    for (const item of items) item.flags = [];
    for (const c of flags) {
      const text = c.text;
      const [start, end] = c.script_range || [];
      let match = items.slice(start, end + 1);
      // Old notes used inclusive frame overlap. Match the saved phrase instead,
      // including pauses whose original endpoints rounded out by one frame.
      if (
        !match.length ||
        match[0].frame !== c.frame ||
        match.at(-1).last !== c.frame_end ||
        match.map((i) => i.text).join(" ") !== text
      ) {
        match = [];
        for (const item of items) {
          if (Math.abs(item.frame - c.frame) > 1) continue;
          let phrase = "";
          for (let j = item.index; j < items.length; j++) {
            phrase += (phrase ? " " : "") + items[j].text;
            if (!text.startsWith(phrase)) break;
            if (phrase === text && Math.abs(items[j].last - c.frame_end) <= 1) {
              match = items.slice(item.index, j + 1);
              break;
            }
          }
          if (match.length) break;
        }
      }
      for (const item of match) item.flags.push(c);
    }
    for (const item of items) item.el.classList.toggle("flagged", !!item.flags.length);
    showActions();
  }
  function build(words) {
    const box = $("transcript");
    const fragment = document.createDocumentFragment();
    let para,
      prev,
      run = [],
      priorEnd = 0,
      markerIndex = 0,
      overlap = [];
    function gap(start, end) {
      if (end - start < 1) return;
      const text = "Pause · " + (end - start).toFixed(1) + " s";
      const el = button(text, () => go(item));
      el.className = "gap";
      // A pause contains only whole frames between its adjacent words.
      const item = {
        index: items.length,
        frame: Math.ceil(start * fps - 1e-6),
        last: Math.floor(end * fps + 1e-6) - 1,
        el,
        text,
        gap: true,
      };
      if (item.last < item.frame) return;
      el.dataset.index = item.index;
      gaps.push(item);
      items.push(item);
      fragment.append(el);
      para = null;
      run = [];
    }
    for (const w of words) {
      gap(priorEnd, w.start);
      const f = firstFrame(w.start),
        last = Math.max(f, endFrame(w.end));
      if (!para || w.paragraph || para.count >= 45 || (para.count >= 12 && /[.!?]$/.test(prev.w))) {
        const el = document.createElement("div");
        el.className = "passage";
        para = { el, count: 0, end: last };
        fragment.append(el);
        const stamp = button(tc(f), () => {
          if (canMove()) {
            clear();
            jump(f);
          }
        });
        stamp.className = "stamp";
        el.append(stamp);
      }
      const el = document.createElement("span");
      el.className = "word";
      el.textContent = w.w;
      const item = { index: items.length, text: w.w, frame: f, last, para, el, norm: clean(w.w) };
      el.dataset.index = items.length;
      while (markerIndex < data.markers.length && data.markers[markerIndex].frame <= last)
        overlap.push(data.markers[markerIndex++]);
      overlap = overlap.filter((m) => m.frame + m.duration > f);
      const cues = overlap.filter((m) => m.frame <= last);
      if (cues.length) {
        const cue = cues.at(-1);
        el.style.setProperty("--cue", dot(cue.color).style.backgroundColor);
        el.classList.add("covered");
        el.title = cues.map((m) => m.color + " · " + m.name).join(" / ");
      }
      el.onclick = (e) => {
        if (e.detail === 2) {
          pick([item]);
          if (canMove()) jump(item.frame);
          return;
        }
        if (window.getSelection().isCollapsed) go(item);
      };
      el.ondblclick = (e) => {
        e.preventDefault();
        pick([item]);
      };
      para.el.append(el, " ");
      para.count++;
      para.end = last;
      items.push(item);
      run.push(item);
      if (run.length > 6) run.shift();
      for (let n = 1; n <= 3 && run.length >= 2 * n; n++) {
        const a = run.slice(-2 * n, -n),
          b = run.slice(-n);
        const duplicate = a.every((v, i) => v.norm && v.norm === b[i].norm);
        const fragment = n === 1 && /[-–—]$/.test(a[0].text) && a[0].norm && b[0].norm.startsWith(a[0].norm);
        if (!duplicate && !fragment) continue;
        const span = a.concat(b);
        if (span.some((i) => i.repeat)) break;
        for (const token of span) {
          token.el.classList.add("repeat");
          token.repeat = span;
          token.el.title = "Possible repetition · " + (token.el.title || "Listen to verify");
        }
        repeats.push(span[0]);
        break;
      }
      prev = w;
      priorEnd = Math.max(priorEnd, w.end);
    }
    if (words.length) gap(priorEnd, data.frames / fps);
    box.replaceChildren(fragment);
    for (const [id, label, list] of [
      ["gaps", "Pauses", gaps],
      ["repeats", "Repeats", repeats],
    ]) {
      setButtonCount($(id), label, list.length);
      $(id).disabled = !list.length;
    }
    markFlags();
  }
  async function load(refresh) {
    const seq = ++generation,
      id = data.id;
    const requested = params.get("tab") === "script";
    if (!refresh) {
      revision = -1;
      flags = [];
      $("scriptTab").hidden = data.image;
      tabs().hidden = data.image && !compact.matches;
      choose(false, false);
      signature = "";
      stopListen();
      $("browseTab").textContent = data.clip ? "Clips" : "Markers";
      $("transcript").replaceChildren();
      items = [];
      previous = activePara = null;
      $("guide").textContent = "";
    }
    if (data.image) return;
    try {
      const [result] = await Promise.all([api("/api/script?id=" + encodeURIComponent(id)), poll()]);
      if (seq !== generation || id !== data.id) return;
      const key = JSON.stringify(result.words);
      if (refresh && signature === key) return;
      clear();
      signature = key;
      items = [];
      gaps = [];
      repeats = [];
      previous = activePara = null;
      build(result.words);
      if (!result.words.length)
        $("transcript").textContent = "No timed transcript for this version. Ask your agent to transcribe this render.";
      if (!notesOpen()) choose(active() || (!refresh && requested), false);
      if (active() && video.readyState) remember();
    } catch (err) {
      if (seq === generation) {
        clear();
        items = [];
        gaps = [];
        repeats = [];
        build([]);
        $("transcript").textContent = err.message;
        signature = "";
      }
    }
  }
  function arrange() {
    const small = compact.matches,
      notes = $("notes"),
      more = $("more");
    const panel = document.querySelector("aside");
    const wasOpen = $("notesTab").getAttribute("aria-pressed") === "true";
    (small ? panel : document.querySelector(".layout")).append(notes);
    $("notesTab").hidden = more.hidden = !small;
    tabs().hidden = !!data?.image && !small;
    if (small) {
      $("extras").append($("download"), $("import"), $("latest"));
    } else {
      $("extras").hidePopover?.();
      document.querySelector(".noteFiles").prepend($("download"), $("import"));
      $("more").before($("latest"));
    }
    const editing = small && !!(draftQuote || $("note").value || pending.length || attachments.length);
    choose(active() && !editing, false, wasOpen || editing);
    showActions();
  }
  function init() {
    arrange();
    compact.addEventListener("change", arrange);
    $("extras").onclick = (e) => {
      if (e.target.closest("button")) $("extras").hidePopover();
    };
    $("notesTab").onclick = () => choose(false, true, true);
    $("browseTab").onclick = () => choose(false);
    $("scriptTab").onclick = () => choose(true);
    $("follow").onclick = () => setFollow(!follow);
    $("gaps").onclick = () => next(gaps);
    $("repeats").onclick = () => next(repeats);
    $("flag").onclick = flag;
    $("dismiss").onclick = () => clear();
    $("clearFlags").onclick = () => unflag(flags, true);
    document.addEventListener("keydown", (e) => {
      if (active() && e.key === "Escape") clear();
    });
    $("quote").onclick = () => {
      if (!selected || loading || !canMove()) return;
      const { from, to, items: tokens, text } = selected;
      const words = tokens
        .filter((t) => !t.gap)
        .map((t) => t.text)
        .join(" ");
      if (
        draftFrame !== null &&
        draftFrame !== from &&
        !confirm("Move the current draft to " + tc(from) + " and use this quote?")
      )
        return;
      clear();
      jump(from);
      if (compact.matches) choose(false, true, true);
      quoteSelection(from, to, words || text);
    };
    $("listen").onclick = () => {
      if (!selected || !canMove()) return;
      jump(selected.from);
      listenEnd = selected.to;
      video.play().catch(error);
    };
    const box = $("transcript"),
      menu = $("scriptSelection");
    document.addEventListener("pointerdown", (e) => {
      if (!active() || menu.contains(e.target)) return;
      const token = e.target.closest(".word,.gap");
      if (e.button === 2 && token?.classList.contains("picked")) return;
      if (selected) clear();
      if (token?.classList.contains("word")) {
        pausePlayback();
        dragging = e.button === 0 && e.pointerType === "mouse";
      }
    });
    document.addEventListener("pointerup", () => {
      if (!dragging) return;
      dragging = false;
      setTimeout(readSelection, 0);
    });
    document.addEventListener("pointercancel", () => {
      dragging = false;
    });
    window.addEventListener("blur", () => {
      dragging = false;
    });
    box.addEventListener("contextmenu", (e) => {
      const token = e.target.closest(".word,.gap");
      if (!token) return;
      e.preventDefault();
      if (token.classList.contains("picked")) {
        placeMenu();
        return;
      }
      const item = items[+token.dataset.index];
      pick([item]);
      if (canMove()) jump(item.frame);
    });
    document.addEventListener("scroll", placeMenu, true);
    window.addEventListener("resize", placeMenu);
    window.visualViewport?.addEventListener("resize", placeMenu);
    window.visualViewport?.addEventListener("scroll", placeMenu);
    new ResizeObserver(placeMenu).observe(box);
    $("transcript").onwheel = () => setFollow(false);
    $("transcript").ontouchmove = () => setFollow(false);
    document.addEventListener("selectionchange", () => {
      clearTimeout(selectionTimer);
      if (active() && !window.getSelection().isCollapsed) selectionTimer = setTimeout(readSelection, 50);
    });
  }
  return { init, active, load, track, poll, stopListen, limit };
})();
