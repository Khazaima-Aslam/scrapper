import { createGlobe } from "./globe.js";

const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const state = { locations: [], leads: [], fit: "", text: "", job: null, globe: null };

// --- Header, reveal, toast ------------------------------------------------------
const header = $(".site-header");
addEventListener("scroll", () => header.classList.toggle("scrolled", scrollY > 8), { passive: true });
const navLinks = [...document.querySelectorAll(".nav a")];
const sectionIO = new IntersectionObserver(es => es.forEach(e => {
  if (e.isIntersecting) navLinks.forEach(a => a.classList.toggle("active", a.getAttribute("href") === "#" + e.target.id));
}), { rootMargin: "-45% 0px -50% 0px" });
document.querySelectorAll("main section").forEach(s => sectionIO.observe(s));

const revealIO = new IntersectionObserver(es => es.forEach(e => {
  if (!e.isIntersecting) return;
  const group = e.target.closest(".reveal-group");
  const idx = group ? [...group.querySelectorAll(".reveal")].indexOf(e.target) : 0;
  setTimeout(() => e.target.classList.add("in"), Math.min(520, idx * (innerWidth < 640 ? 45 : 70)));
  revealIO.unobserve(e.target);
}), { threshold: 0.01, rootMargin: "0px 0px -6% 0px" });
document.querySelectorAll(".reveal").forEach(el => revealIO.observe(el));

let toastTimer;
function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), 3600);
}

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `Request failed (${r.status})`);
  return data;
}

// --- Globe ----------------------------------------------------------------------
createGlobe($("#globeStage"), $("#globe")).then(g => {
  state.globe = g;
  if (g) state.locations.filter(l => l.lat != null).forEach(l => g.addPin(l.q, l.lat, l.lon));
});
function caption() {
  const placed = state.locations.filter(l => l.lat != null).length;
  $("#globeCaption").textContent = state.leads.length
    ? `${state.leads.length} leads · drag to turn`
    : placed ? `${placed} ${placed === 1 ? "place" : "places"} · drag to turn` : "Drag to turn";
}

// --- Locations --------------------------------------------------------------------
function renderChips() {
  $("#locChips").innerHTML = state.locations.map((l, i) => `
    <span class="chip ${l.status === "pending" ? "is-pending" : l.status === "missing" ? "is-missing" : ""}" title="${esc(l.name || l.q)}">
      ${esc(l.q)}<button type="button" data-i="${i}" aria-label="Remove ${esc(l.q)}">×</button></span>`).join("");
  caption();
}
async function addLocation(q) {
  q = q.trim().replace(/\s+/g, " ");
  if (!q || state.locations.some(l => l.q.toLowerCase() === q.toLowerCase())) return;
  const loc = { q, status: "pending" };
  state.locations.push(loc);
  renderChips();
  try {
    const p = await api("/api/geocode", { q });
    Object.assign(loc, { lat: p.lat, lon: p.lon, name: p.name, status: "ok" });
    $("#locHint").textContent = p.name;
    state.globe?.addPin(q, p.lat, p.lon);
  } catch (e) {
    loc.status = "missing";
    $("#locHint").textContent = `Couldn't place "${q}" on the map. Try adding the country.`;
  }
  renderChips();
}
const locInput = $("#locInput");
locInput.addEventListener("keydown", e => {
  if (e.key === "Enter" || e.key === ",") { e.preventDefault(); addLocation(locInput.value); locInput.value = ""; }
  else if (e.key === "Backspace" && !locInput.value && state.locations.length) removeLocation(state.locations.length - 1);
});
locInput.addEventListener("blur", () => { if (locInput.value.trim()) { addLocation(locInput.value); locInput.value = ""; } });
$("#chipBox").addEventListener("click", e => {
  const b = e.target.closest("button[data-i]");
  if (b) removeLocation(+b.dataset.i); else locInput.focus();
});
function removeLocation(i) {
  const [l] = state.locations.splice(i, 1);
  state.globe?.removePin(l.q);
  renderChips();
}
$("#locSuggest").addEventListener("click", e => { const b = e.target.closest("[data-loc]"); if (b) addLocation(b.dataset.loc); });

// --- Config: categories and keys -------------------------------------------------
api("/api/config").then(cfg => {
  $("#catPills").innerHTML = cfg.categories.map(c =>
    `<button type="button" class="pill ${c.default ? "is-on" : ""}" data-cat="${c.key}" aria-pressed="${c.default}">${esc(c.label)}</button>`).join("");
  for (const [k, id] of [["google", "#kGoogle"], ["hunter", "#kHunter"], ["apollo", "#kApollo"]])
    $(id).textContent = cfg.keys[k] ? "set in .env" : "";
}).catch(() => toast("Couldn't reach the LeadFinder server. Is python app.py running?"));
$("#catPills").addEventListener("click", e => {
  const b = e.target.closest("[data-cat]"); if (!b) return;
  b.classList.toggle("is-on"); b.setAttribute("aria-pressed", b.classList.contains("is-on"));
});

// --- Search -------------------------------------------------------------------------
const fileToDataUrl = f => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(f); });

$("#searchForm").addEventListener("submit", async e => {
  e.preventDefault();
  if (locInput.value.trim()) { await addLocation(locInput.value); locInput.value = ""; }
  const locations = state.locations.filter(l => l.status !== "missing").map(l => l.q);
  const categories = [...document.querySelectorAll("#catPills .is-on")].map(b => b.dataset.cat);
  if (!locations.length) return toast("Add at least one place.");
  if (!categories.length) return toast("Pick at least one company type.");
  const btn = $("#findBtn");
  btn.setAttribute("aria-busy", "true"); btn.textContent = "Finding leads";
  setDownload(null);
  const body = {
    locations, categories,
    max_leads: +$("#optMax").value || 200, radius_km: +$("#optRadius").value || 0,
    pages_per_site: +$("#optPages").value || 4, min_score: +$("#optMinScore").value || 0,
    use_osm: $("#optOsm").checked, visit_websites: $("#optVisit").checked, only_with_contact: $("#optContact").checked,
    keys: { google: $("#keyGoogle").value.trim(), hunter: $("#keyHunter").value.trim(), apollo: $("#keyApollo").value.trim() },
    exclude_files: await Promise.all([...$("#optExclude").files].map(fileToDataUrl)),
  };
  $("#progress").hidden = false;
  progress(0.01, "Starting");
  try {
    const job = await api("/api/search", body);
    state.job = job.id;
    poll(job.id);
  } catch (err) {
    finish(); toast(err.message);
  }
});

function progress(frac, msg) {
  $("#progressBar").style.width = `${Math.round(frac * 100)}%`;
  $("#progressMsg").textContent = `${String(Math.round(frac * 100)).padStart(3, " ")}%  ${msg}`;
}
function finish() {
  const btn = $("#findBtn"); btn.removeAttribute("aria-busy"); btn.textContent = "Find leads";
}
async function poll(id) {
  try {
    const j = await api(`/api/jobs/${id}`);
    progress(j.progress, j.message);
    if (!j.done) return setTimeout(() => poll(id), 800);
    finish();
    $("#warnings").innerHTML = (j.warnings || []).map(w => `<p>${esc(w)}</p>`).join("");
    if (j.error) return toast(j.error);
    state.leads = j.leads || [];
    render();
    state.globe?.setLeads(state.leads);
    caption();
    if (j.has_excel) setDownload(`/api/jobs/${id}/excel`);
    toast(state.leads.length ? `${state.leads.length} leads found.` : "No leads found. Try a bigger area or more types.");
    if (state.leads.length) setTimeout(() => $("#results").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }), 600);
  } catch (err) {
    finish(); toast(err.message);
  }
}
function setDownload(href) {
  for (const a of [$("#download"), $("#headerDownload")]) {
    a.classList.toggle("is-disabled", !href);
    a.setAttribute("aria-disabled", String(!href));
    a.href = href || (a.id === "download" ? "#" : "#results");
    if (href) a.setAttribute("download", ""); else a.removeAttribute("download");
  }
}

// --- Results table -------------------------------------------------------------------
const ICON = {
  web: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg>',
  in: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="4"/><path d="M8 11v5M8 8v.01M12 16v-5m0 2a2 2 0 0 1 4 0v3"/></svg>',
  wa: '<svg viewBox="0 0 24 24"><path d="M4 20l1.3-3.9A8 8 0 1 1 8 19z"/><path d="M9.5 9.5c.5 2 2 3.5 4 4l1-1 2 1c-.3 1-1.2 1.6-2.2 1.4-3-.6-5.1-2.7-5.7-5.7C8.4 8.2 9 7.3 10 7l1 2z"/></svg>',
  map: '<svg viewBox="0 0 24 24"><path d="M12 21s-6-5.4-6-10a6 6 0 1 1 12 0c0 4.6-6 10-6 10z"/><circle cx="12" cy="11" r="2"/></svg>',
};
function render() {
  const s = state.leads;
  const count = (f) => s.filter(f).length;
  $("#sLeads").textContent = s.length;
  $("#sEmail").textContent = count(l => l.emails.length);
  $("#sPhone").textContent = count(l => l.phones.length);
  $("#sHot").textContent = count(l => l.fit === "Hot");
  const t = state.text.toLowerCase();
  const rows = s.filter(l => (!state.fit || l.fit === state.fit) &&
    (!t || [l.company, l.city, l.country, l.category, ...l.emails].join(" ").toLowerCase().includes(t)));
  const shown = rows.slice(0, 500);
  $("#leadsBody").innerHTML = shown.length ? shown.map(l => `
    <tr>
      <td><div class="score">${l.score}</div><span class="fit fit-${esc(l.fit)}">${esc(l.fit)}</span></td>
      <td><div class="co">${esc(l.company)}</div><div class="sub">${esc(l.category)}</div></td>
      <td>${esc(l.city)}<div class="sub">${esc(l.country)}</div></td>
      <td>${l.emails.slice(0, 2).map(e => `<div><a href="mailto:${esc(e)}">${esc(e)}</a></div>`).join("") || '<span class="sub">–</span>'}</td>
      <td class="mono" style="font-size:.82rem">${l.phones.map(p => `<div><a href="tel:${esc(p.replace(/\s/g, ""))}">${esc(p)}</a></div>`).join("") || '<span class="sub">–</span>'}</td>
      <td><div class="icons">
        ${l.website ? `<a class="icon" href="${esc(l.website)}" target="_blank" rel="noopener" title="Website">${ICON.web}</a>` : ""}
        ${l.linkedin ? `<a class="icon" href="${esc(l.linkedin)}" target="_blank" rel="noopener" title="LinkedIn company page">${ICON.in}</a>` : ""}
        ${l.whatsapp[0] ? `<a class="icon" href="https://wa.me/${esc(l.whatsapp[0].replace(/\D/g, ""))}" target="_blank" rel="noopener" title="WhatsApp">${ICON.wa}</a>` : ""}
        ${l.maps_url ? `<a class="icon" href="${esc(l.maps_url)}" target="_blank" rel="noopener" title="Map">${ICON.map}</a>` : ""}
      </div></td>
    </tr>`).join("") : `<tr class="empty"><td colspan="6">${s.length ? "No leads match this filter." : "Pick a place and press Find leads."}</td></tr>`;
  $("#tableNote").textContent = rows.length > 500 ? `Showing 500 of ${rows.length}. The Excel file has all of them.` : "";
}
$("#fitPills").addEventListener("click", e => {
  const b = e.target.closest("[data-fit]"); if (!b) return;
  document.querySelectorAll("#fitPills .pill").forEach(p => p.classList.toggle("is-on", p === b));
  state.fit = b.dataset.fit; render();
});
$("#filterText").addEventListener("input", e => { state.text = e.target.value; render(); });

renderChips();
