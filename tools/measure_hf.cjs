// Measure a HyperFrames scene frame by frame in headless Chrome (the same Chrome HyperFrames renders with).
// usage: node tools/measure_hf.cjs <scene_dir> <out.json> <plan.json> <checks.json>
// Output: per-frame camera rects for every plan camera target, per-frame "anything changed" amount, title-safe
// violations, every entrance tween (targets, start, length, mode). check_scene.py turns this into PASS/FAIL.
const path = require("path"), fs = require("fs"), os = require("os");
const { pathToFileURL } = require("node:url");
const [sceneDir, outPath, planPath, checksPath] = process.argv.slice(2);
const ROOT = path.resolve(__dirname, "..");

function req(name) {
  const tries = [path.join(ROOT, "project", "node_modules", name), ...(process.env.NODE_PATH || "").split(":").filter(Boolean).map((d) => path.join(d, name)), name];
  for (const t of tries) { try { return require(t); } catch (e) {} }
  throw new Error(`cannot load ${name}: follow docs/SETUP.md`);
}
function chromePath() {
  if (process.env.CHROME_PATH) return process.env.CHROME_PATH;
  const cli = path.join(ROOT, "project", "node_modules", ".bin", "hyperframes");
  const browser = require("node:child_process").spawnSync(cli, ["browser", "path"], { encoding: "utf8" });
  if (browser.status === 0 && fs.existsSync(browser.stdout.trim())) return browser.stdout.trim();
  const base = path.join(os.homedir(), ".cache", "hyperframes", "chrome");
  const found = [];
  (function walk(d, depth) {
    if (depth > 5 || !fs.existsSync(d)) return;
    for (const f of fs.readdirSync(d)) {
      const p = path.join(d, f);
      if (/^(chrome-headless-shell|chrome|Google Chrome for Testing)$/.test(f) && fs.statSync(p).isFile()) found.push(p);
      else if (fs.statSync(p).isDirectory()) walk(p, depth + 1);
    }
  })(base, 0);
  found.sort();
  if (!found.length) throw new Error("no Chrome in ~/.cache/hyperframes (render any scene once with HyperFrames first)");
  return found[found.length - 1];
}

(async () => {
  const puppeteer = req("puppeteer-core");
  const plan = JSON.parse(fs.readFileSync(planPath, "utf8"));
  const checks = fs.existsSync(checksPath) ? JSON.parse(fs.readFileSync(checksPath, "utf8")) : {};
  const browser = await puppeteer.launch({ executablePath: chromePath(), headless: true, args: ["--allow-file-access-from-files"] });
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  const html = path.resolve(sceneDir, "index.html");
  const m = fs.readFileSync(html, "utf8").match(/<div id="root"[^>]*data-width="(\d+)"[^>]*data-height="(\d+)"/);
  const W = m ? +m[1] : 2560, H = m ? +m[2] : 1440;
  await page.setViewport({ width: W, height: H });
  await page.goto(pathToFileURL(html).href, { waitUntil: "networkidle0", timeout: 60000 });
  await page.waitForFunction(() => window.__timelines && Object.keys(window.__timelines).length > 0, { timeout: 20000 });

  const res = await page.evaluate((plan, checks, W, H) => {
    const tl = window.__timelines.main || Object.values(window.__timelines)[0];
    const FPS = window.K ? window.K.FPS : 30000 / 1001;
    const root = document.getElementById("root");
    const durS = parseFloat(root.dataset.duration || tl.duration());
    // Measure the authored span independently so a cut change cannot validate itself.
    const L = Math.round(durS * FPS);
    if (!Number.isFinite(L) || L < 1) throw new Error("Invalid scene duration or frame rate");
    if (L !== plan.length) return { L, FPS };
    const camSel = [].concat(...(plan.camera || []).map((c) => c.targets || [c.target]));
    const safeSel = (checks.safe_selectors || [".txt", ".quote", ".w", ".icon", ".sil", "[data-safe]"]).join(",");
    const margin = checks.safe ?? 0.1;
    const effOpacity = (el) => { let o = 1; for (let e = el; e && e !== document.body; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity); return o; };
    const label = (el) => el.id ? "#" + el.id : (el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).join(".") : el.tagName.toLowerCase()) + (el.parentElement && el.parentElement.id ? " in #" + el.parentElement.id : "");
    const all = Array.from(root.querySelectorAll("*")).filter((e) => !["SCRIPT", "STYLE", "VIDEO", "SOURCE"].includes(e.tagName));
    const cam = {}; camSel.forEach((s) => (cam[s] = []));
    const change = []; let prev = null; const unsafe = [];
    for (let f = 0; f < L; f++) {
      tl.seek(f / FPS, false);
      camSel.forEach((s) => { const e = document.querySelector(s); if (!e) { cam[s].push(null); return; } const r = e.getBoundingClientRect(); cam[s].push([r.left, r.top, r.right, r.bottom]); });
      const sig = all.map((e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height, parseFloat(getComputedStyle(e).opacity), e.getAttribute("d") ? e.getAttribute("d").length + e.getAttribute("d").slice(-12) : 0]; });
      if (prev) {
        let mx = 0;
        for (let i = 0; i < sig.length; i++) for (let j = 0; j < 5; j++) mx = Math.max(mx, Math.abs(sig[i][j] - prev[i][j]) * (j === 4 ? 100 : 1));
        for (let i = 0; i < sig.length; i++) if (sig[i][5] !== prev[i][5]) mx = Math.max(mx, 1);
        change.push(mx);
      }
      prev = sig;
      if (f % 2 === 0 || f === L - 1) {
        root.querySelectorAll(safeSel).forEach((e) => {
          const r = e.getBoundingClientRect();
          if (r.width < 1 || r.height < 1 || effOpacity(e) < 0.05) return;
          if (r.left < margin * W || r.right > (1 - margin) * W || r.top < margin * H || r.bottom > (1 - margin) * H)
            unsafe.push({ el: label(e), frame: f, rect: [r.left, r.top, r.right, r.bottom].map(Math.round) });
        });
      }
    }
    // entrance tweens: anything that starts at opacity 0
    const ent = [];
    tl.getChildren(true, true, false).forEach((t) => {
      const st = t.vars && (t.vars.startAt || {});
      if (st.opacity !== 0) return;
      const targets = t.targets();
      const words = targets.length > 1 && targets.every((e) => e.classList && e.classList.contains("w"));
      const owners = words ? Array.from(new Set(targets.map((e) => e.parentElement))) : targets;
      owners.forEach((o) => ent.push({ el: label(o), classes: o.className && typeof o.className === "string" ? o.className.trim().split(/\s+/) : [],
        start: Math.round(t.startTime() * FPS), frames: Math.round((t.vars.duration || t.duration()) * FPS), mode: words ? "words" : "block" }));
    });
    tl.seek(0, false);
    return { L, FPS, W, H, cam, change, unsafe, entrances: ent };
  }, plan, checks, W, H);
  res.page_errors = errors;
  fs.writeFileSync(outPath, JSON.stringify(res));
  await browser.close();
})().catch((e) => { console.error("MEASURE_FAIL", e.message); process.exit(2); });
