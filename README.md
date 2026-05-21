# YouTube Creator Lead Scraper
> Automated lead-generation system for discovering, filtering, and enriching YouTube creator leads, with a browser-based dashboard for controlling runs and viewing live results.

## ✨ Features
- Searches YouTube channels by niche keywords using the YouTube Data API v3.
- Fetches channel statistics in batches and preserves the niche label assigned during search.
- Filters channels by subscriber range, minimum video count, and duplicate channel IDs.
- Scrapes public YouTube About pages with Playwright to extract emails, websites, and social links.
- Scores leads with a built-in heuristic scorer or optional OpenAI scoring.
- Exports raw channels, filtered channels, and final leads to local CSV files.
- Sends final leads to optional Google Sheets, Airtable, and n8n webhook integrations.
- Persists live run state to a shared JSON file for real-time dashboard updates.
- Provides a Node.js dashboard that lets users enter keywords, start or stop runs, monitor progress, inspect logs, and export results.

## 🛠 Tech Stack
| Layer | Technology |
|-------|-----------|
| Core language | Python 3.11+ |
| Search and data collection | `google-api-python-client`, YouTube Data API v3 |
| Browser automation | Playwright |
| HTML parsing and extraction | BeautifulSoup4, `lxml`, regex |
| Data processing | Pandas |
| HTTP and optional integrations | `requests` |
| Environment management | `python-dotenv` |
| Optional scoring | OpenAI API |
| Dashboard runtime | Node.js, built-in `http` module |
| Dashboard transport | Server-sent events, JSON state file |

## 📁 Project Structure
```
yt_lead_scraper/
├── .env.example               # Environment variable template
├── .gitignore                 # Local files excluded from git
├── README.md                  # Project documentation
├── config.py                  # Central configuration and defaults
├── dashboard/                 # Browser dashboard control surface
│   ├── package.json           # Dashboard start script
│   ├── server.js              # HTTP server, API routes, scraper launcher
│   └── public/
│       ├── app.js             # Front-end dashboard logic
│       ├── index.html         # Dashboard UI
│       └── styles.css         # Dashboard styling
├── dashboard_sync.py          # Shared dashboard state writer from Python
├── extract_emails.py          # Email and social-link extraction helpers
├── fetch_channel_stats.py      # Channel stats enrichment from YouTube API
├── filters.py                 # Deduplication and filtering rules
├── main.py                    # Python pipeline entry point
├── requirements.txt           # Python dependencies
├── save_csv.py                # CSV export and optional integrations
├── scrape_about.py            # Playwright About-page scraper
├── search_channels.py         # Keyword-based YouTube channel search
└── data/                      # Generated runtime artifacts
    ├── dashboard_state.json    # Live dashboard state
    ├── filtered_channels.csv   # Filtered channel records
    ├── leads.csv               # Final scored lead export
    ├── raw_channels.csv        # Raw channel export
    └── scraper.log             # Runtime log output
```

## ⚙️ Prerequisites
- Python 3.11 or newer.
- Node.js 18 or newer for the dashboard.
- A valid YouTube Data API v3 key.
- Playwright Chromium installed locally.
- Optional: Google Sheets service-account credentials, Airtable credentials, n8n webhook URL, and an OpenAI API key.
- Optional: Windows PowerShell execution policy allowing local virtual-environment activation.

## 🚀 Getting Started

### 1. Clone the repo
```bash
git clone https://github.com/vishnuvardhannayak108/YouTube-Creator-Lead-Scraper
cd YouTube-Creator-Lead-Scraper
```

### 2. Install dependencies
```bash
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
playwright install chromium
cd dashboard
npm install
cd ..
```

### 3. Environment Setup
```env
YOUTUBE_API_KEY=your_youtube_data_api_v3_key_here
GOOGLE_SHEETS_ENABLED=false
GOOGLE_SHEETS_CREDENTIALS_JSON=credentials.json
GOOGLE_SHEETS_SPREADSHEET_ID=
GOOGLE_SHEETS_WORKSHEET=Leads
AIRTABLE_ENABLED=false
AIRTABLE_API_KEY=
AIRTABLE_BASE_ID=
AIRTABLE_TABLE_NAME=Leads
N8N_WEBHOOK_ENABLED=false
N8N_WEBHOOK_URL=
OPENAI_ENABLED=false
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini
LOG_LEVEL=INFO
PORT=3000
PYTHON_BIN=python
```

### 4. Run the project
```bash
cd dashboard
npm start
```

Open `http://localhost:3000`, enter your keywords in the dashboard, and click **Start run**. The dashboard launches the Python pipeline, tracks progress, and refreshes the live lead table as the scraper writes to `data/dashboard_state.json`.

To run the Python pipeline directly without the dashboard:

```bash
python main.py --keywords "map animation" "geo layer" "geopolitics"
```

## 📡 API Reference

The dashboard server exposes the following routes:

| Method | Route | Description | Sample Request | Sample Response |
|-------|-------|-------------|----------------|-----------------|
| GET | `/api/state` | Returns the current dashboard state and whether the scraper is running. | `GET /api/state` | `{"state": {...}, "running": true}` |
| GET | `/api/leads` | Returns the current leads list, optionally filtered by `q` and `tier`. | `GET /api/leads?q=map&tier=Hot` | `{"leads": [...], "total": 12}` |
| GET | `/api/logs` | Returns the latest scraper log lines. | `GET /api/logs` | `{"logs": ["..."]}` |
| GET | `/api/summary` | Returns a compact run summary. | `GET /api/summary` | `{"status":"running","step":"scraping",...}` |
| GET | `/api/export/csv` | Downloads the current leads as CSV. | `GET /api/export/csv` | CSV attachment |
| GET | `/api/export/json` | Downloads the current leads as JSON. | `GET /api/export/json` | JSON attachment |
| POST | `/api/run` | Starts the Python scraper with the dashboard form settings. | `POST /api/run` with `{"keywords":["map animation"],"min_subs":10000,"max_subs":500000,"min_videos":5,"concurrency":3,"skip_scrape":false}` | `{"ok": true, "message": "Scraper started."}` |
| POST | `/api/stop` | Stops the running scraper process if one exists. | `POST /api/stop` | `{"ok": true, "message": "Stop signal sent."}` |
| GET | `/api/events` | Server-sent event stream for live state and log updates. | `GET /api/events` | `text/event-stream` |

The dashboard also serves static files from `/` using `dashboard/public/index.html`, `app.js`, and `styles.css`.

## 🗄️ Database Schema

No database or ORM is used in this project.

The automation persists data through:

- `data/raw_channels.csv`
- `data/filtered_channels.csv`
- `data/leads.csv`
- `data/dashboard_state.json`

These files act as the project’s runtime storage and dashboard handoff layer.

## 🧠 How It Works

The Python pipeline starts in `main.py`. It loads configuration from `config.py` and `.env`, validates that `YOUTUBE_API_KEY` is present, and then executes the workflow in stages: search channels, fetch channel statistics, save the raw result set, apply filters, optionally scrape About pages, and finally export scored leads. Search keywords default to `SEARCH_KEYWORDS` in `config.py`, but the CLI `--keywords` flag can override them at runtime.

The scraper flow is intentionally split across modules. `search_channels.py` queries YouTube for channel candidates, `fetch_channel_stats.py` enriches them with statistics, `filters.py` removes duplicates and applies audience/activity thresholds, `scrape_about.py` uses Playwright to extract public contact details from About pages, and `save_csv.py` writes the exported artifacts and optional integrations. The scoring logic in `save_csv.py` is heuristic by default and can switch to OpenAI scoring when enabled.

The dashboard is a separate Node.js application in `dashboard/`. It starts the Python pipeline as a child process, writes live run metadata to `data/dashboard_state.json`, and streams updates to the browser through server-sent events. The front-end at `dashboard/public/` exposes a control panel where users enter keywords, start or stop the run, monitor progress, inspect logs, and export leads.

## 🔧 Configuration

`config.py` is the central configuration file for the Python pipeline. It reads environment variables from `.env` and defines defaults for search keywords, subscriber thresholds, Playwright behavior, retry timing, logging, and optional integrations.

Important environment variables from `.env.example`:

- `YOUTUBE_API_KEY`
- `GOOGLE_SHEETS_ENABLED`
- `GOOGLE_SHEETS_CREDENTIALS_JSON`
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- `GOOGLE_SHEETS_WORKSHEET`
- `AIRTABLE_ENABLED`
- `AIRTABLE_API_KEY`
- `AIRTABLE_BASE_ID`
- `AIRTABLE_TABLE_NAME`
- `N8N_WEBHOOK_ENABLED`
- `N8N_WEBHOOK_URL`
- `OPENAI_ENABLED`
- `OPENAI_API_KEY`
- `OPENAI_MODEL`
- `LOG_LEVEL`
- `PORT`
- `PYTHON_BIN`

Dashboard behavior is controlled by the same root `.env` file. `PORT` sets the dashboard port, and `PYTHON_BIN` tells the dashboard which Python executable to use when it launches the scraper.

## 📦 Deployment

No dedicated deployment manifest is included in the repository.

Local deployment / run steps:

1. Install the Python and Node dependencies.
2. Populate the root `.env` file with the required API key and any optional integrations.
3. Run `cd dashboard && npm start` to launch the dashboard server.
4. Open `http://localhost:3000` and start the scraper from the browser.

If you deploy the dashboard elsewhere, ensure the runtime can:

- access the root `.env` file,
- execute the configured Python interpreter,
- write to the `data/` directory,
- and run Playwright Chromium.

## 🤝 Contributing

1. Fork the repository.
2. Create a feature branch.
3. Make focused changes with clear commit messages.
4. Verify the Python pipeline and dashboard still run successfully.
5. Open a pull request with a concise summary of the changes.

## 📄 License
MIT License
