const els = {
  runForm: document.getElementById("runForm"),
  runBtn: document.getElementById("runBtn"),
  stopBtn: document.getElementById("stopBtn"),
  refreshBtn: document.getElementById("refreshBtn"),
  statusPill: document.getElementById("statusPill"),
  sideStatus: document.getElementById("sideStatus"),
  sideUpdated: document.getElementById("sideUpdated"),
  rawCount: document.getElementById("rawCount"),
  filteredCount: document.getElementById("filteredCount"),
  leadCount: document.getElementById("leadCount"),
  progressPercent: document.getElementById("progressPercent"),
  progressText: document.getElementById("progressText"),
  progressFill: document.getElementById("progressFill"),
  progressRadial: document.getElementById("progressRadial"),
  stepLabel: document.getElementById("stepLabel"),
  messageLabel: document.getElementById("messageLabel"),
  hotCount: document.getElementById("hotCount"),
  warmCount: document.getElementById("warmCount"),
  coldCount: document.getElementById("coldCount"),
  hotBar: document.getElementById("hotBar"),
  warmBar: document.getElementById("warmBar"),
  coldBar: document.getElementById("coldBar"),
  startedAt: document.getElementById("startedAt"),
  finishedAt: document.getElementById("finishedAt"),
  errorText: document.getElementById("errorText"),
  searchInput: document.getElementById("searchInput"),
  tierFilter: document.getElementById("tierFilter"),
  leadsBody: document.getElementById("leadsBody"),
  logPanel: document.getElementById("logPanel"),
  menuLinks: document.getElementById("menuLinks"),
  mobileMenu: document.getElementById("mobileMenu"),
  themeToggle: document.getElementById("themeToggle"),
  networkCanvas: document.getElementById("networkCanvas"),
  csvExport: document.getElementById("csvExport"),
  jsonExport: document.getElementById("jsonExport"),
};

const API_BASE = window.location.port === "3000" ? "" : "http://localhost:3000";
let state = null;
let leads = [];
let logs = [];

els.csvExport.href = apiHref("/api/export/csv");
els.jsonExport.href = apiHref("/api/export/json");

function number(value) {
  return new Intl.NumberFormat().format(Number(value || 0));
}

function dateTime(value) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function text(value) {
  return value === null || value === undefined || value === "" ? "-" : String(value);
}

function escapeHtml(value) {
  return text(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function safeUrl(url) {
  if (!url) return "";
  const value = String(url).trim();
  if (/^https?:\/\//i.test(value) || /^mailto:/i.test(value)) return value;
  return `https://${value}`;
}

function link(url, label) {
  const href = safeUrl(url);
  if (!href) return "";
  return `<a class="chip" href="${escapeHtml(href)}" target="_blank" rel="noreferrer">${escapeHtml(label)}</a>`;
}

function apiHref(path) {
  return `${API_BASE}${path}`;
}

async function fetchJson(url, options = {}) {
  const response = await fetch(`${API_BASE}${url}`, {
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.message || payload.error || response.statusText);
  return payload;
}

function percentFromProgress(progress) {
  const completed = Number((progress && progress.completed) || 0);
  const total = Number((progress && progress.total) || 0);
  return total > 0 ? Math.min(100, Math.round((completed / total) * 100)) : 0;
}

function setPipeline(step = "") {
  const value = String(step).toLowerCase();
  const map = [
    ["search", ["search", "discover", "channel"]],
    ["stats", ["stats", "statistics", "metrics"]],
    ["filter", ["filter", "filtered"]],
    ["scrape", ["scrape", "about", "email", "social"]],
    ["export", ["export", "done", "complete", "csv", "sheet"]],
  ];
  document.querySelectorAll("#pipelineSteps article").forEach((item) => item.classList.remove("active"));
  const found = map.find(([, keys]) => keys.some((key) => value.includes(key)));
  if (found) {
    const activeStep = document.querySelector(`[data-step="${found[0]}"]`);
    if (activeStep) activeStep.classList.add("active");
  }
}

function applyState(nextState) {
  state = nextState || {};
  leads = Array.isArray(state.leads) ? state.leads : leads;

  const counts = state.counts || {};
  const progress = state.progress || {};
  const completed = Number(progress.completed || 0);
  const total = Number(progress.total || 0);
  const percent = percentFromProgress(progress);
  const status = state.status || "idle";

  els.rawCount.textContent = number(counts.raw_channels);
  els.filteredCount.textContent = number(counts.filtered_channels);
  els.leadCount.textContent = number(counts.leads || leads.length);
  els.progressPercent.textContent = `${percent}%`;
  els.progressText.textContent = `${number(completed)} / ${number(total)}`;
  els.progressFill.style.width = `${percent}%`;
  els.progressRadial.style.setProperty("--angle", `${Math.round(percent * 3.6)}deg`);
  els.stepLabel.textContent = text(state.step || "ready");
  els.messageLabel.textContent = text(state.message || "Waiting for a run to start.");
  els.statusPill.className = `status-pill ${status}`;
  els.statusPill.textContent = status;
  els.sideStatus.textContent = status.charAt(0).toUpperCase() + status.slice(1);
  els.sideUpdated.textContent = state.updated_at ? `Updated ${dateTime(state.updated_at)}` : "No updates yet";
  els.startedAt.textContent = dateTime(state.started_at);
  els.finishedAt.textContent = dateTime(state.finished_at);
  els.errorText.textContent = text(state.error);
  els.runBtn.disabled = status === "running";
  els.stopBtn.disabled = status !== "running";

  setPipeline(state.step || status);
  renderTierCounts();
  renderLeads();
}

function renderTierCounts() {
  const totals = { Hot: 0, Warm: 0, Cold: 0 };
  leads.forEach((lead) => {
    const tier = lead.lead_tier || "Cold";
    totals[tier] = (totals[tier] || 0) + 1;
  });
  const total = Math.max(1, leads.length);
  els.hotCount.textContent = number(totals.Hot);
  els.warmCount.textContent = number(totals.Warm);
  els.coldCount.textContent = number(totals.Cold);
  els.hotBar.style.width = `${Math.round((totals.Hot / total) * 100)}%`;
  els.warmBar.style.width = `${Math.round((totals.Warm / total) * 100)}%`;
  els.coldBar.style.width = `${Math.round((totals.Cold / total) * 100)}%`;
}

function filteredLeads() {
  const q = els.searchInput.value.trim().toLowerCase();
  const tier = els.tierFilter.value;
  return [...leads]
    .filter((lead) => {
      const matchesTier = tier === "all" || String(lead.lead_tier || "Cold") === tier;
      const haystack = JSON.stringify(lead).toLowerCase();
      return matchesTier && (!q || haystack.includes(q));
    })
    .sort((a, b) => Number(b.lead_score || 0) - Number(a.lead_score || 0));
}

function renderLeads() {
  const rows = filteredLeads();
  if (!rows.length) {
    els.leadsBody.innerHTML = `<tr><td colspan="6" class="hint">No leads match the current filters.</td></tr>`;
    return;
  }

  els.leadsBody.innerHTML = rows.map((lead) => {
    const tier = String(lead.lead_tier || "Cold");
    const tierClass = tier.toLowerCase();
    const contact = [
      lead.email ? link(`mailto:${lead.email}`, lead.email) : "",
      lead.website ? link(lead.website, "Website") : "",
    ].filter(Boolean).join("");
    const links = [
      link(lead.channel_url, "Channel"),
      link(lead.about_url, "About"),
      link(lead.instagram, "Instagram"),
      link(lead.twitter, "X"),
      link(lead.linkedin, "LinkedIn"),
      link(lead.tiktok, "TikTok"),
      link(lead.facebook, "Facebook"),
    ].filter(Boolean).join("");

    return `
      <tr>
        <td><strong>${number(lead.lead_score)}</strong></td>
        <td><span class="chip tier-${tierClass}">${escapeHtml(tier)}</span></td>
        <td>
          <strong>${escapeHtml(lead.channel_name || "Unknown")}</strong><br>
          <span class="hint">${escapeHtml(lead.niche || lead.country || "")}</span>
        </td>
        <td>${number(lead.subscriber_count)}</td>
        <td>${contact || `<span class="hint">-</span>`}</td>
        <td>${links || `<span class="hint">-</span>`}</td>
      </tr>
    `;
  }).join("");
}

function renderLogs(nextLogs) {
  logs = Array.isArray(nextLogs) ? nextLogs : logs;
  els.logPanel.textContent = logs.length ? logs.slice(-250).join("\n") : "No log data yet.";
  els.logPanel.scrollTop = els.logPanel.scrollHeight;
}

async function refresh() {
  const [statePayload, leadsPayload, logsPayload] = await Promise.all([
    fetchJson("/api/state"),
    fetchJson("/api/leads"),
    fetchJson("/api/logs"),
  ]);
  leads = leadsPayload.leads || [];
  applyState(statePayload.state);
  renderLogs(logsPayload.logs);
}

async function startRun() {
  const form = new FormData(els.runForm);
  const keywords = String(form.get("keywords") || "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
  if (!keywords.length) {
    throw new Error("Enter at least one keyword before starting.");
  }
  const payload = {
    keywords,
    min_subs: Number(form.get("min_subs") || 0),
    max_subs: Number(form.get("max_subs") || 0),
    min_videos: Number(form.get("min_videos") || 0),
    concurrency: Number(form.get("concurrency") || 3),
    skip_scrape: form.get("skip_scrape") === "on",
  };
  els.runBtn.disabled = true;
  const result = await fetchJson("/api/run", { method: "POST", body: JSON.stringify(payload) });
  if (result && result.ok === false) throw new Error(result.message || "Unable to start scraper.");
  await refresh();
}

async function stopRun() {
  const result = await fetchJson("/api/stop", { method: "POST", body: JSON.stringify({}) });
  if (result && result.ok === false) throw new Error(result.message || "Unable to stop scraper.");
  await refresh();
}

function connectEvents() {
  const source = new EventSource(`${API_BASE}/api/events`);
  source.onmessage = (event) => {
    try {
      const payload = JSON.parse(event.data);
      if (payload.state) applyState(payload.state);
      if (payload.logs) renderLogs(payload.logs);
    } catch {
      refresh().catch(() => {});
    }
  };
  source.onerror = () => {
    source.close();
    window.setTimeout(connectEvents, 2500);
  };
}

function setupNavigation() {
  els.mobileMenu.addEventListener("click", () => els.menuLinks.classList.toggle("open"));
  els.menuLinks.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => els.menuLinks.classList.remove("open"));
  });

  if (!("IntersectionObserver" in window)) return;
  const sections = [...document.querySelectorAll("main .section[id]")];
  const menuItems = [...els.menuLinks.querySelectorAll("a")];
  const observer = new IntersectionObserver((entries) => {
    const active = entries
      .filter((entry) => entry.isIntersecting)
      .sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
    if (!active) return;
    menuItems.forEach((item) => {
      item.classList.toggle("active", item.getAttribute("href") === `#${active.target.id}`);
    });
  }, { rootMargin: "-20% 0px -70% 0px", threshold: [0.1, 0.25, 0.5] });
  sections.forEach((section) => observer.observe(section));
}

function setupReveal() {
  if (!("IntersectionObserver" in window)) {
    document.querySelectorAll(".reveal").forEach((item) => item.classList.add("visible"));
    return;
  }
  document.documentElement.classList.add("js-ready");
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) entry.target.classList.add("visible");
    });
  }, { threshold: 0.12 });
  document.querySelectorAll(".reveal").forEach((item) => observer.observe(item));
}

function setupTheme() {
  const stored = localStorage.getItem("lead-os-theme");
  if (stored) document.documentElement.dataset.theme = stored;
  els.themeToggle.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("lead-os-theme", next);
  });
}

function setupNetworkCanvas() {
  const canvas = els.networkCanvas;
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const points = [];
  let width = 0;
  let height = 0;
  let raf = 0;

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth;
    height = window.innerHeight;
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    points.length = 0;
    const count = Math.max(34, Math.floor((width * height) / 34000));
    for (let i = 0; i < count; i += 1) {
      points.push({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.35,
        vy: (Math.random() - 0.5) * 0.35,
      });
    }
  }

  function frame() {
    ctx.clearRect(0, 0, width, height);
    const styles = getComputedStyle(document.documentElement);
    const isLight = document.documentElement.dataset.theme === "light";
    const dot = styles.getPropertyValue("--cyan").trim() || "#2dd4bf";
    ctx.fillStyle = dot;
    ctx.strokeStyle = isLight ? "rgba(21, 31, 48, 0.16)" : "rgba(148, 163, 184, 0.16)";

    points.forEach((point, index) => {
      point.x += point.vx;
      point.y += point.vy;
      if (point.x < 0 || point.x > width) point.vx *= -1;
      if (point.y < 0 || point.y > height) point.vy *= -1;

      for (let j = index + 1; j < points.length; j += 1) {
        const other = points[j];
        const dx = point.x - other.x;
        const dy = point.y - other.y;
        const distance = Math.hypot(dx, dy);
        if (distance < 145) {
          ctx.globalAlpha = (145 - distance) / 500;
          ctx.beginPath();
          ctx.moveTo(point.x, point.y);
          ctx.lineTo(other.x, other.y);
          ctx.stroke();
        }
      }

      ctx.globalAlpha = 0.38;
      ctx.beginPath();
      ctx.arc(point.x, point.y, 1.6, 0, Math.PI * 2);
      ctx.fill();
      ctx.globalAlpha = 1;
    });
    raf = requestAnimationFrame(frame);
  }

  resize();
  frame();
  window.addEventListener("resize", resize);
  window.addEventListener("beforeunload", () => cancelAnimationFrame(raf));
}

els.runBtn.addEventListener("click", () => startRun().catch((error) => alert(error.message)));
els.stopBtn.addEventListener("click", () => stopRun().catch((error) => alert(error.message)));
els.refreshBtn.addEventListener("click", () => refresh().catch((error) => alert(error.message)));
els.searchInput.addEventListener("input", renderLeads);
els.tierFilter.addEventListener("change", renderLeads);
els.runForm.addEventListener("submit", (event) => {
  event.preventDefault();
  startRun().catch((error) => alert(error.message));
});

setupNavigation();
setupReveal();
setupTheme();
setupNetworkCanvas();
refresh().catch(() => {
  applyState({
    status: "idle",
    step: "offline",
    message: "Dashboard server is reachable, but no automation state exists yet.",
    counts: { raw_channels: 0, filtered_channels: 0, leads: 0 },
    progress: { completed: 0, total: 0 },
    leads: [],
  });
});
connectEvents();
window.setInterval(() => refresh().catch(() => {}), 5000);
