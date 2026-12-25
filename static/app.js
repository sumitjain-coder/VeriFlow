// VeriFlow front-end behaviour. Plain JavaScript, no libraries, served from our own server (strict CSP).
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const csrfToken = ($('meta[name="csrf-token"]') || {}).content || "";
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// ---------- Menus: one open at a time; close on outside click or Escape ----------
const menus = $$("details.menu");
document.addEventListener("click", (event) => menus.forEach((m) => { if (!m.contains(event.target)) m.open = false; }));
menus.forEach((m) => m.addEventListener("toggle", () => { if (m.open) menus.forEach((o) => { if (o !== m) o.open = false; }); }));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") { menus.forEach((m) => (m.open = false)); closeNav(true); }
});

// ---------- Mobile navigation drawer ----------
const navToggle = $("#nav-toggle"), drawer = $("#side");
function openNav() {
  document.body.classList.add("nav-open"); navToggle.setAttribute("aria-expanded", "true");
  const first = drawer && $("a, button", drawer); if (first) first.focus();      // keyboard users land inside the drawer
}
function closeNav(returnFocus) {
  if (!document.body.classList.contains("nav-open")) return;
  document.body.classList.remove("nav-open");
  if (navToggle) { navToggle.setAttribute("aria-expanded", "false"); if (returnFocus) navToggle.focus(); }
}
if (navToggle) {
  navToggle.addEventListener("click", () => (document.body.classList.contains("nav-open") ? closeNav(true) : openNav()));
  $$("[data-close-nav], .scrim").forEach((el) => el.addEventListener("click", () => closeNav(true)));
  const wide = window.matchMedia && window.matchMedia("(min-width: 861px)");
  if (wide && wide.addEventListener) wide.addEventListener("change", (event) => { if (event.matches) closeNav(false); });  // rotated to a wide screen
}

// ---------- Jump-to-repository palette ----------
const palette = $("#palette");
if (palette && palette.showModal) {
  const input = $("#palette-input"), items = $$("#palette-list li");
  const open = () => { closeNav(false); if (!palette.open) { palette.showModal(); input.value = ""; filter(); input.focus(); } };
  const filter = () => { const q = input.value.trim().toLowerCase(); items.forEach((li) => (li.hidden = !li.textContent.toLowerCase().includes(q))); };
  const openers = $$("[data-open-palette]"); openers.forEach((b) => b.addEventListener("click", open));
  document.addEventListener("keydown", (event) => { if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") { event.preventDefault(); open(); } });
  input.addEventListener("input", filter);
  input.addEventListener("keydown", (event) => { if (event.key === "Enter") { const first = items.find((li) => !li.hidden); if (first) window.location.href = $("a", first).href; } });
  palette.addEventListener("click", (event) => { if (event.target === palette) palette.close(); });
}

// ---------- Simple client-side filters (repositories, pull requests) ----------
function wireFilter(inputId, rowSelector, emptyId) {
  const box = $(inputId); if (!box) return;
  const rows = $$(rowSelector), empty = emptyId ? $(emptyId) : null;
  box.addEventListener("input", () => {
    const q = box.value.trim().toLowerCase(); let shown = 0;
    rows.forEach((row) => { const match = row.dataset.name.includes(q); row.hidden = !match; shown += match; });
    if (empty) empty.hidden = shown > 0;
  });
}
wireFilter("#repo-filter", ".repo-card[data-name]", "#repo-filter-empty");
wireFilter("#pr-filter", "tr[data-name]", "#pr-filter-empty");

// ---------- Severity filter chips on long reviews ----------
const chipBar = $("#severity-filters");
if (chipBar) {
  const chips = $$("[data-filter]", chipBar), findings = $$(".finding[data-severity]");
  let active = null;
  chips.forEach((chip) => chip.addEventListener("click", () => {
    active = active === chip.dataset.filter ? null : chip.dataset.filter;
    chips.forEach((c) => c.classList.toggle("on", c.dataset.filter === active));
    findings.forEach((f) => { f.hidden = active !== null && f.dataset.severity !== active; });
  }));
}

// ---------- Re-run review: queue a job, show progress, load the result ----------
const rerunButton = $("#rerun-btn"), statusText = $("#rerun-status");
if (rerunButton && !rerunButton.disabled) {
  rerunButton.addEventListener("click", async () => {
    const prId = rerunButton.dataset.prId, giveUp = () => { rerunButton.disabled = false; };
    rerunButton.disabled = true; statusText.textContent = "Sending to the review queue…";
    try {
      const start = await fetch(`/api/pr/${prId}/rerun`, { method: "POST", headers: { "X-CSRF-Token": csrfToken } });
      if (start.status === 401) { window.location.href = "/login"; return; }
      let job = await start.json();
      if (!job.job_id) { statusText.textContent = `Couldn’t start: ${job.message || "unknown problem"}`; giveUp(); return; }
      const deadline = Date.now() + 5 * 60 * 1000;
      while (job.status === "queued" || job.status === "running") {
        if (Date.now() > deadline) { statusText.textContent = "Still working. Check back in a few minutes."; giveUp(); return; }
        statusText.textContent = job.status === "queued" ? (job.ahead > 0 ? `Waiting in line (${job.ahead} ahead)…` : "Starting…") : "Reviewing… this can take a minute.";
        await sleep(2000);
        const poll = await fetch(`/api/jobs/${job.job_id}`);
        if (poll.status === 401) { window.location.href = "/login"; return; }
        job = await poll.json();
      }
      if (job.status === "done") { statusText.textContent = "Done! Loading the new review…"; window.location.href = `/pr/${prId}`; }
      else { statusText.textContent = `Couldn’t finish: ${job.message || job.status}`; giveUp(); }
    } catch (error) { statusText.textContent = "Network problem. Is the server still running?"; giveUp(); }
  });
}