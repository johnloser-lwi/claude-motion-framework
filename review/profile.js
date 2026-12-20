/* Who is reviewing. Each browser keeps its own name, so every person and device signs
   comments, replies and flags as themselves. Shared by the player and the projects page:
   profile.mount(parent) adds the header button and its small name form. */
const profile = (() => {
  const KEY = "review.name",
    FALLBACK = "Reviewer";
  const PERSON =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>';
  let button, panel, field;

  function stored() {
    try {
      return (localStorage.getItem(KEY) || "").trim();
    } catch {
      return ""; // private browsing can refuse storage
    }
  }
  const name = () => stored() || FALLBACK;
  function initials(who) {
    return String(who || FALLBACK)
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => Array.from(part)[0])
      .join("")
      .toUpperCase();
  }
  // One steady colour per name, so people are told apart at a glance. No name, no colour.
  function color(who) {
    const text = String(who || "")
      .trim()
      .toLowerCase();
    if (!text || text === FALLBACK.toLowerCase()) return "";
    let hash = 0;
    for (const char of text) hash = (hash * 31 + char.codePointAt(0)) % 360;
    return "hsl(" + hash + " 42% 36%)";
  }
  function paint(el, who) {
    el.textContent = initials(who);
    el.style.setProperty("--avatar", color(who) || "var(--selected)");
  }

  function show() {
    const mine = stored();
    button.classList.toggle("unset", !mine);
    button.title = mine ? "Reviewing as " + mine : "Add your name";
    button.setAttribute("aria-label", mine ? "Reviewing as " + mine + ". Change name" : "Add your name");
    if (!mine) return (button.innerHTML = PERSON + "<span>Add your name</span>");
    const avatar = document.createElement("b"),
      label = document.createElement("span");
    paint(avatar, mine);
    label.textContent = mine;
    button.replaceChildren(avatar, label);
  }
  function save() {
    const next = field.value.trim().replace(/\s+/g, " ");
    try {
      next ? localStorage.setItem(KEY, next) : localStorage.removeItem(KEY);
    } catch {}
    show();
    panel.hidePopover();
  }
  function place() {
    const box = button.getBoundingClientRect();
    panel.style.top = box.bottom + 8 + "px";
    panel.style.right = Math.max(8, innerWidth - box.right) + "px";
  }

  function mount(parent) {
    button = document.createElement("button");
    button.id = "me";
    panel = document.createElement("form");
    panel.id = "profile";
    panel.popover = "auto";
    panel.innerHTML =
      '<label for="myName">Your name</label>' +
      '<div><input id="myName" maxlength="60" autocomplete="name" placeholder="' +
      FALLBACK +
      '"><button>Save</button></div>' +
      "<small>Shown on your comments and replies. Each browser and device keeps its own.</small>";
    field = panel.querySelector("input");
    button.type = "button";
    button.popoverTargetElement = panel;
    panel.onsubmit = (event) => {
      event.preventDefault();
      save();
    };
    panel.addEventListener("toggle", (event) => {
      if (event.newState !== "open") return;
      place();
      field.value = stored();
      field.select();
    });
    addEventListener("resize", () => panel.matches(":popover-open") && place());
    addEventListener("storage", (event) => event.key === KEY && show()); // changed in another tab
    parent.append(button, panel);
    show();
  }

  return { name, initials, color, paint, mount };
})();
