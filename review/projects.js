"use strict";
// Motion Review projects page: lists the registered projects and, on the Mac itself,
// restarts the server and pairs other devices.

const $ = id => document.getElementById(id);
const REFRESH_MS = 4000;
const DASHBOARD = {"X-Motion-Review": "dashboard"};   // marks requests made from this page

let projects = [];
let updatedOnly = false;
let loading = false;
let lastPayload = "";

const plural = (n, kind) => n + " " + kind + (n === 1 ? "" : "s");

// ---------------------------------------------------------------- project list

function visibleProjects() {
  const term = $("search").value.trim().toLowerCase();
  const byRecent = $("order").value === "recent";
  return projects
    .filter(p => (!updatedOnly || p.updated) &&
      [p.name, p.title, p.client].join(" ").toLowerCase().includes(term))
    .sort((a, b) => (byRecent && (b.modified || 0) - (a.modified || 0)) ||
      a.name.localeCompare(b.name, undefined, {numeric: true}));
}

function subtitle(p) {
  if (p.error) return p.error;
  const context = [p.client, p.title].filter(text => text && text !== p.name).join(" · ");
  return context || (p.clips ? "Individual renders" : "Waiting for media");
}

function counts(p) {
  if (p.error) return "Check the project folder";
  return [p.cuts && plural(p.cuts, "cut"), p.clips && plural(p.clips, "clip")]
    .filter(Boolean).join(" · ") || "No media yet";
}

function card(p) {
  const el = $("card").content.firstElementChild.cloneNode(true);
  const set = (selector, text) => el.querySelector(selector).textContent = text;
  if (!p.error) el.href = p.url;
  set("h2", p.name);
  set(".placeholder", p.name.substring(0, 2).toUpperCase());
  set(".badge", p.error ? "Offline" : p.updated ? "Updated" : "");
  set(".subtitle", subtitle(p));
  set(".counts", counts(p));
  if (p.cover) {
    const img = el.querySelector("img");
    img.onerror = () => img.remove();
    img.src = p.url + "thumb/" + encodeURIComponent(p.cover) + "?t=" + p.modified;
  }
  if (p.modified) {
    const date = new Date(p.modified * 1000), time = el.querySelector("time");
    time.dateTime = date.toISOString();
    time.title = date.toLocaleString();
    time.textContent = date.toLocaleDateString(undefined, {month: "short", day: "numeric"}) + " · " +
      date.toLocaleTimeString(undefined, {hour: "numeric", minute: "2-digit"});
  }
  return el;
}

function render() {
  const visible = visibleProjects();
  $("total").textContent = projects.length;
  $("updated").textContent = projects.filter(p => p.updated).length;
  $("grid").replaceChildren(...visible.map(card));
  $("empty").hidden = visible.length > 0;
  $("empty").querySelector("h2").textContent =
    projects.length ? "No matching projects" : "Your review workspace is ready";
  $("empty").querySelector("p").textContent = projects.length ? "Try a different name or filter."
    : "Ask your agent to open a review from a Motion Kit. Each connected project will appear here.";
}

function showState(text, live) {
  $("state").textContent = text;
  $("state").className = live ? "live" : "";
}

async function refresh() {
  if (loading || $("restart").disabled) return;
  loading = true;
  try {
    const response = await fetch("/api/projects");
    if (!response.ok) throw Error();
    const data = await response.json(), payload = JSON.stringify(data);
    if (payload !== lastPayload) { lastPayload = payload; projects = data.projects; render(); }
    showState("Local server", true);
  } catch {
    showState("Reconnecting", false);
  } finally {
    loading = false;
  }
}

function showUpdatedOnly(on) {
  updatedOnly = on;
  $("all").setAttribute("aria-pressed", !on);
  $("updates").setAttribute("aria-pressed", on);
  render();
}

$("all").onclick = () => showUpdatedOnly(false);
$("updates").onclick = () => showUpdatedOnly(true);
$("search").oninput = render;
$("order").onchange = render;
window.addEventListener("focus", refresh);
profile.mount(document.querySelector("header"));
refresh();
setInterval(refresh, REFRESH_MS);

// ------------------------------------------------- server controls (Mac only)
// A paired device reaches this page over https and cannot manage the server.

async function health() {
  const response = await fetch("/api/health", {cache: "no-store", signal: AbortSignal.timeout(2000)});
  return response.json();
}

// Waits until a new server instance of the expected build answers.
async function restarted(before, build) {
  for (let attempt = 0; attempt < 40; attempt++) {
    await new Promise(resolve => setTimeout(resolve, 400));
    try {
      const after = await health();
      if (after.service === before.service && after.instance !== before.instance && after.build === build) return true;
    } catch { /* The local listener is restarting. */ }
  }
  return false;
}

async function restart() {
  const button = $("restart");
  button.disabled = $("devices").disabled = true;
  try {
    const before = await health();
    const sharing = await (await fetch("/api/devices")).json();
    const warning = sharing.active
      ? " Sharing will turn off. " + plural(sharing.paired, "paired device") + " will need a new link." : "";
    if (!confirm("Restart Motion Review? Save drafts first. Projects and saved comments will stay in place." + warning)) return;
    button.textContent = "Restarting…";
    showState("Reconnecting", false);
    const response = await fetch("/api/restart", {
      method: "POST", headers: {"Content-Type": "application/json", ...DASHBOARD},
      body: JSON.stringify({instance: before.instance, sharing}),
    });
    const status = await response.json();
    if (!response.ok) throw Error(status.error);
    if (!await restarted(before, status.build)) throw Error("Could not reconnect. Open Motion Review from Spotlight.");
    location.reload();
  } catch (err) {
    alert(err.message);
  } finally {
    button.textContent = "Restart server";
    button.disabled = $("devices").disabled = false;
    refresh();
  }
}

// Reads the sharing status, or with an action ("/invite", "/stop") changes it.
async function sharing(action = "") {
  try {
    const response = await fetch("/api/devices" + action, action ? {method: "POST", headers: DASHBOARD} : {});
    const info = await response.json();
    if (!response.ok) throw Error(info.error);
    if (info.url) {
      $("invite").hidden = false;
      $("link").value = info.url;
      $("copy").textContent = "Copy link";
      document.querySelector("dialog code").textContent = info.fingerprint.toUpperCase().match(/../g).join(":");
      $("sharing").textContent = "Sharing is on. Creating another link replaces the unused one.";
      $("stop").hidden = false;
      return;
    }
    $("sharing").textContent = info.active ? "Sharing is on · " + info.paired + " connected" : "Sharing is off";
    $("stop").hidden = !info.active;
    if (!info.active) { $("invite").hidden = true; $("link").value = ""; }
  } catch (err) {
    $("sharing").textContent = err.message;
  }
}

async function copyLink() {
  $("link").select();
  try {
    await navigator.clipboard.writeText($("link").value);
    $("copy").textContent = "Copied";
  } catch {
    $("sharing").textContent = "Press Command-C to copy the selected link.";
  }
}

if (location.protocol === "http:") {
  const dialog = document.querySelector("dialog");
  $("devices").hidden = $("restart").hidden = false;
  $("restart").onclick = restart;
  $("devices").onclick = () => { dialog.showModal(); sharing(); };
  $("create").onclick = () => sharing("/invite");
  $("stop").onclick = () => sharing("/stop");
  $("close").onclick = () => dialog.close();
  $("copy").onclick = copyLink;
}
