import os

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:
    def load_dotenv() -> None:
        env_path = os.path.join(os.path.dirname(__file__), ".env")
        if not os.path.exists(env_path):
            return
        with open(env_path, "r", encoding="utf-8") as handle:
            for line in handle:
                value = line.strip()
                if not value or value.startswith("#") or "=" not in value:
                    continue
                key, raw = value.split("=", 1)
                key = key.strip()
                raw = raw.strip().strip("\"'")
                if key and key not in os.environ:
                    os.environ[key] = raw

load_dotenv()

# ── YouTube API ──────────────────────────────────────────────────────────────
YOUTUBE_API_KEY: str = os.getenv("YOUTUBE_API_KEY", "")
YOUTUBE_API_SERVICE_NAME = "youtube"
YOUTUBE_API_VERSION = "v3"

# ── Search ───────────────────────────────────────────────────────────────────
SEARCH_KEYWORDS: list[str] = [
    "Geo Layer 3",
    "map animation",
    "geopolitics animation",
    "geography animation",
    "country comparison",
    "war simulation",
    "geopolitical map",
    "historical map animation",
    "world map data visualization",
]

MAX_RESULTS_PER_KEYWORD: int = 50   # YouTube API max per request is 50

# ── Subscriber Filters ───────────────────────────────────────────────────────
MIN_SUBSCRIBERS: int = 10_000
MAX_SUBSCRIBERS: int = 500_000

# ── Rate Limiting ────────────────────────────────────────────────────────────
DELAY_BETWEEN_REQUESTS: float = 1.5   # seconds between API calls
DELAY_BETWEEN_PAGES: float   = 2.5   # seconds between Playwright page loads
MAX_RETRIES: int              = 3
RETRY_BACKOFF: float          = 2.0   # exponential backoff multiplier

# ── Playwright ───────────────────────────────────────────────────────────────
PLAYWRIGHT_HEADLESS: bool  = True
PLAYWRIGHT_TIMEOUT: int    = 30_000  # ms

ROTATING_USER_AGENTS: list[str] = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36 Edg/123.0.0.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
]

# ── Output Paths ─────────────────────────────────────────────────────────────
DATA_DIR              = os.path.join(os.path.dirname(__file__), "data")
RAW_CHANNELS_CSV      = os.path.join(DATA_DIR, "raw_channels.csv")
FILTERED_CHANNELS_CSV = os.path.join(DATA_DIR, "filtered_channels.csv")
LEADS_CSV             = os.path.join(DATA_DIR, "leads.csv")

# ── Google Sheets (optional) ─────────────────────────────────────────────────
GOOGLE_SHEETS_ENABLED:       bool = os.getenv("GOOGLE_SHEETS_ENABLED", "false").lower() == "true"
GOOGLE_SHEETS_CREDENTIALS:   str  = os.getenv("GOOGLE_SHEETS_CREDENTIALS_JSON", "credentials.json")
GOOGLE_SHEETS_SPREADSHEET_ID: str = os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", "")
GOOGLE_SHEETS_WORKSHEET:      str = os.getenv("GOOGLE_SHEETS_WORKSHEET", "Leads")

# ── Airtable (optional) ──────────────────────────────────────────────────────
AIRTABLE_ENABLED:    bool = os.getenv("AIRTABLE_ENABLED", "false").lower() == "true"
AIRTABLE_API_KEY:    str  = os.getenv("AIRTABLE_API_KEY", "")
AIRTABLE_BASE_ID:    str  = os.getenv("AIRTABLE_BASE_ID", "")
AIRTABLE_TABLE_NAME: str  = os.getenv("AIRTABLE_TABLE_NAME", "Leads")

# ── n8n Webhook (optional) ───────────────────────────────────────────────────
N8N_WEBHOOK_ENABLED: bool = os.getenv("N8N_WEBHOOK_ENABLED", "false").lower() == "true"
N8N_WEBHOOK_URL:     str  = os.getenv("N8N_WEBHOOK_URL", "")

# ── OpenAI / GPT Lead Scoring (optional) ─────────────────────────────────────
OPENAI_ENABLED: bool = os.getenv("OPENAI_ENABLED", "false").lower() == "true"
OPENAI_API_KEY: str  = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL:   str  = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# ── Logging ──────────────────────────────────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
