const http = require("http");
const fs = require("fs");
const path = require("path");
const { spawn } = require("child_process");

const ROOT_DIR = path.resolve(__dirname, "..");
const DATA_DIR = path.join(ROOT_DIR, "data");
const PUBLIC_DIR = path.join(__dirname, "public");
const STATE_FILE = path.join(DATA_DIR, "dashboard_state.json");
const LEADS_FILE = path.join(DATA_DIR, "leads.csv");
const LOG_FILE = path.join(DATA_DIR, "scraper.log");
const ENV_FILE = path.join(ROOT_DIR, ".env");

const LEAD_COLUMNS = [
  "channel_name",
  "channel_url",
  "subscriber_count",
  "total_views",
  "video_count",
  "country",
  "niche",
  "email",
  "website",
  "instagram",
  "twitter",
  "linkedin",
  "tiktok",
  "facebook",
  "lead_score",
  "lead_tier",
  "about_url",
  "channel_id",
];

const defaultState = () => ({
  status: "idle",
  step: "idle",
  message: "Waiting for a run to start.",
  started_at: "",
  updated_at: "",
  finished_at: "",
  keywords: [],
  options: {},
  counts: {
    raw_channels: 0,
    filtered_channels: 0,
    leads: 0,
  },
  progress: {
    completed: 0,
    total: 0,
  },
  leads: [],
  error: "",
});

let scraperProcess = null;
let cachedState = loadState();
let cachedLogs = loadLogs();
const sseClients = new Set();

function loadDotEnv() {
  if (!fs.existsSync(ENV_FILE)) return;
  const lines = fs.readFileSync(ENV_FILE, "utf8").split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#") || !trimmed.includes("=")) continue;
    const index = trimmed.indexOf("=");
    const key = trimmed.slice(0, index).trim();
    let value = trimmed.slice(index + 1).trim();
    value = value.replace(/^['"]|['"]$/g, "");
    if (key && process.env[key] === undefined) {
      process.env[key] = value;
    }
  }
}

function ensureDataDir() {
  fs.mkdirSync(DATA_DIR, { recursive: true });
}

function loadState() {
  ensureDataDir();
  try {
    if (!fs.existsSync(STATE_FILE)) {
      return defaultState();
    }
    const parsed = JSON.parse(fs.readFileSync(STATE_FILE, "utf8"));
    return {
      ...defaultState(),
      ...parsed,
      counts: { ...defaultState().counts, ...(parsed.counts || {}) },
      progress: { ...defaultState().progress, ...(parsed.progress || {}) },
      leads: Array.isArray(parsed.leads) ? parsed.leads : [],
    };
  } catch {
    return defaultState();
  }
}

function loadLogs() {
  try {
    if (!fs.existsSync(LOG_FILE)) {
      return [];
    }
    return fs.readFileSync(LOG_FILE, "utf8").split(/\r?\n/).filter(Boolean).slice(-250);
  } catch {
    return [];
  }
}

function writeState(state) {
  ensureDataDir();
  const merged = {
    ...defaultState(),
    ...state,
    counts: { ...defaultState().counts, ...(state.counts || {}) },
    progress: { ...defaultState().progress, ...(state.progress || {}) },
    updated_at: new Date().toISOString(),
  };
  fs.writeFileSync(STATE_FILE, JSON.stringify(merged, null, 2), "utf8");
  cachedState = merged;
  broadcast({ state: cachedState, logs: cachedLogs });
}

function sendJson(res, statusCode, payload) {
  res.writeHead(statusCode, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "Access-Control-Allow-Origin": "*",
  });
  res.end(JSON.stringify(payload));
}

function sendFile(res, filePath, contentType) {
  res.writeHead(200, {
    "Content-Type": contentType,
    "Cache-Control": "no-store",
    "Access-Control-Allow-Origin": "*",
  });
  fs.createReadStream(filePath).pipe(res);
}

function csvEscape(value) {
  const text = value === null || value === undefined ? "" : String(value);
  if (/[",\n\r]/.test(text)) {
    return `"${text.replace(/"/g, '""')}"`;
  }
  return text;
}

function leadsToCsv(leads) {
  return [
    LEAD_COLUMNS.join(","),
    ...leads.map((lead) => LEAD_COLUMNS.map((column) => csvEscape(lead?.[column] ?? "")).join(",")),
  ].join("\n");
}

function normalizeKeywords(input) {
  if (Array.isArray(input)) {
    return input.map((value) => String(value).trim()).filter(Boolean);
  }
  if (typeof input === "string") {
    return input.split(",").map((value) => value.trim()).filter(Boolean);
  }
  return [];
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let body = "";
    req.on("data", (chunk) => {
      body += chunk;
      if (body.length > 1_000_000) {
        reject(new Error("Request body too large"));
        req.destroy();
      }
    });
    req.on("end", () => {
      if (!body) {
        resolve({});
        return;
      }
      try {
        resolve(JSON.parse(body));
      } catch (error) {
        reject(error);
      }
    });
    req.on("error", reject);
  });
}

function broadcast(payload) {
  const data = `data: ${JSON.stringify(payload)}\n\n`;
  for (const client of sseClients) {
    client.write(data);
  }
}

function refreshCache() {
  cachedState = loadState();
  cachedLogs = loadLogs();
  broadcast({ state: cachedState, logs: cachedLogs });
}

function updateProcessLogs(stream, prefix) {
  let buffer = "";
  stream.on("data", (chunk) => {
    buffer += chunk.toString();
    const parts = buffer.split(/\r?\n/);
    buffer = parts.pop() || "";
    for (const line of parts) {
      if (!line.trim()) {
        continue;
      }
      cachedLogs.push(`${prefix}${line}`);
      cachedLogs = cachedLogs.slice(-250);
      broadcast({ logs: cachedLogs });
    }
  });
}

function startScraper(options) {
  if (scraperProcess) {
    return { ok: false, message: "The scraper is already running." };
  }

  const pythonBin = process.env.PYTHON_BIN || "python";
  const youtubeKey = String(process.env.YOUTUBE_API_KEY || "").trim();
  if (!youtubeKey) {
    writeState({
      status: "error",
      step: "configuration",
      message: "YOUTUBE_API_KEY is missing in the root .env file.",
      error: "YOUTUBE_API_KEY is missing in the root .env file.",
    });
    return { ok: false, message: "YOUTUBE_API_KEY is missing in the root .env file." };
  }

  const args = ["main.py"];
  const keywords = normalizeKeywords(options.keywords);
  if (!keywords.length) {
    return { ok: false, message: "Enter at least one keyword before starting." };
  }

  if (keywords.length) {
    args.push("--keywords", ...keywords);
  }
  if (Number.isFinite(Number(options.min_subs))) {
    args.push("--min", String(Number(options.min_subs)));
  }
  if (Number.isFinite(Number(options.max_subs))) {
    args.push("--max", String(Number(options.max_subs)));
  }
  if (Number.isFinite(Number(options.min_videos))) {
    args.push("--min-videos", String(Number(options.min_videos)));
  }
  if (Number.isFinite(Number(options.concurrency))) {
    args.push("--concurrency", String(Number(options.concurrency)));
  }
  if (options.skip_scrape) {
    args.push("--skip-scrape");
  }

  scraperProcess = spawn(pythonBin, args, {
    cwd: ROOT_DIR,
    env: { ...process.env, YOUTUBE_API_KEY: youtubeKey },
    windowsHide: true,
    shell: process.platform === "win32",
  });

  updateProcessLogs(scraperProcess.stdout, "");
  updateProcessLogs(scraperProcess.stderr, "[err] ");

  scraperProcess.on("exit", (code, signal) => {
    cachedState = loadState();
    cachedState.status = code === 0 ? (cachedState.status || "done") : "error";
    cachedState.message = signal
      ? `Scraper stopped by ${signal}.`
      : `Scraper exited with code ${code}.`;
    cachedState.updated_at = new Date().toISOString();
    if (code !== 0 && !cachedState.error) {
      cachedState.error = `Process exited with code ${code}.`;
    }
    scraperProcess = null;
    writeState(cachedState);
  });

  scraperProcess.on("error", (error) => {
    cachedState = loadState();
    cachedState.status = "error";
    cachedState.message = "Failed to start scraper.";
    cachedState.error = error.message;
    cachedState.updated_at = new Date().toISOString();
    cachedLogs.push(`[err] ${error.message}`);
    cachedLogs = cachedLogs.slice(-250);
    scraperProcess = null;
    writeState(cachedState);
  });

  writeState({
    status: "running",
    step: "starting",
    message: "Starting scraper process.",
    started_at: new Date().toISOString(),
    keywords,
    options,
    counts: { raw_channels: 0, filtered_channels: 0, leads: 0 },
    progress: { completed: 0, total: 0 },
    leads: [],
    error: "",
  });
  return { ok: true, message: "Scraper started." };
}

function stopScraper() {
  if (!scraperProcess) {
    return { ok: false, message: "No running scraper process." };
  }
  scraperProcess.kill();
  return { ok: true, message: "Stop signal sent." };
}

function serveStatic(pathname, res) {
  const rawPath = pathname === "/" ? "index.html" : pathname.replace(/^\//, "");
  const filePath = path.resolve(PUBLIC_DIR, rawPath);
  if (!filePath.startsWith(path.resolve(PUBLIC_DIR))) {
    sendJson(res, 403, { error: "Forbidden" });
    return true;
  }
  if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
    return false;
  }
  const ext = path.extname(filePath).toLowerCase();
  const contentType = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
  }[ext] || "application/octet-stream";
  sendFile(res, filePath, contentType);
  return true;
}

function createServer() {
  loadDotEnv();
  ensureDataDir();

  const server = http.createServer(async (req, res) => {
    const requestUrl = new URL(req.url, "http://localhost");

    if (req.method === "OPTIONS") {
      res.writeHead(204, {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
      });
      res.end();
      return;
    }

    if (requestUrl.pathname === "/api/state" && req.method === "GET") {
      sendJson(res, 200, { state: loadState(), running: Boolean(scraperProcess) });
      return;
    }

    if (requestUrl.pathname === "/api/leads" && req.method === "GET") {
      const state = loadState();
      const query = (requestUrl.searchParams.get("q") || "").trim().toLowerCase();
      const tier = (requestUrl.searchParams.get("tier") || "all").toLowerCase();
      let leads = Array.isArray(state.leads) ? state.leads : [];
      if (tier !== "all") {
        leads = leads.filter((lead) => String(lead.lead_tier || "").toLowerCase() === tier);
      }
      if (query) {
        leads = leads.filter((lead) => JSON.stringify(lead).toLowerCase().includes(query));
      }
      leads = [...leads].sort((left, right) => Number(right.lead_score || 0) - Number(left.lead_score || 0));
      sendJson(res, 200, { leads, total: leads.length });
      return;
    }

    if (requestUrl.pathname === "/api/logs" && req.method === "GET") {
      sendJson(res, 200, { logs: loadLogs() });
      return;
    }

    if (requestUrl.pathname === "/api/summary" && req.method === "GET") {
      const state = loadState();
      sendJson(res, 200, {
        status: state.status,
        step: state.step,
        message: state.message,
        counts: state.counts,
        progress: state.progress,
        updated_at: state.updated_at,
        running: Boolean(scraperProcess),
      });
      return;
    }

    if (requestUrl.pathname === "/api/export/csv" && req.method === "GET") {
      if (fs.existsSync(LEADS_FILE)) {
        res.writeHead(200, {
          "Content-Type": "text/csv; charset=utf-8",
          "Content-Disposition": 'attachment; filename="leads.csv"',
          "Cache-Control": "no-store",
          "Access-Control-Allow-Origin": "*",
        });
        fs.createReadStream(LEADS_FILE).pipe(res);
        return;
      }
      const state = loadState();
      const csv = leadsToCsv(Array.isArray(state.leads) ? state.leads : []);
      res.writeHead(200, {
        "Content-Type": "text/csv; charset=utf-8",
        "Content-Disposition": 'attachment; filename="leads.csv"',
        "Cache-Control": "no-store",
        "Access-Control-Allow-Origin": "*",
      });
      res.end(csv);
      return;
    }

    if (requestUrl.pathname === "/api/export/json" && req.method === "GET") {
      const state = loadState();
      res.writeHead(200, {
        "Content-Type": "application/json; charset=utf-8",
        "Content-Disposition": 'attachment; filename="leads.json"',
        "Cache-Control": "no-store",
        "Access-Control-Allow-Origin": "*",
      });
      res.end(JSON.stringify({ leads: state.leads || [], exported_at: new Date().toISOString() }, null, 2));
      return;
    }

    if (requestUrl.pathname === "/api/run" && req.method === "POST") {
      try {
        const body = await readBody(req);
        sendJson(res, 200, startScraper(body || {}));
      } catch (error) {
        sendJson(res, 400, { ok: false, message: error.message });
      }
      return;
    }

    if (requestUrl.pathname === "/api/stop" && req.method === "POST") {
      sendJson(res, 200, stopScraper());
      return;
    }

    if (requestUrl.pathname === "/api/events" && req.method === "GET") {
      res.writeHead(200, {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-store",
        "Access-Control-Allow-Origin": "*",
        Connection: "keep-alive",
      });
      res.write("retry: 2000\n\n");
      const client = res;
      sseClients.add(client);
      client.write(`data: ${JSON.stringify({ state: loadState(), logs: loadLogs() })}\n\n`);
      req.on("close", () => {
        sseClients.delete(client);
      });
      return;
    }

    if (serveStatic(requestUrl.pathname, res)) {
      return;
    }

    sendJson(res, 404, { error: "Not found" });
  });

  fs.watchFile(STATE_FILE, { interval: 1000 }, refreshCache);
  fs.watchFile(LOG_FILE, { interval: 1000 }, () => {
    cachedLogs = loadLogs();
    broadcast({ logs: cachedLogs });
  });

  const port = Number(process.env.PORT || 3000);
  server.listen(port, () => {
    console.log(`Dashboard running at http://localhost:${port}`);
  });
}

createServer();
