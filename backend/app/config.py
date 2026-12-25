import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

DB_PATH = ROOT / "data" / "crowd.db"
FRONTEND_DIR = ROOT / "frontend"
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
MODEL = os.getenv("MODEL", "deepseek-flash")
MAX_CONCURRENCY = int(os.getenv("MAX_CONCURRENCY", "8"))
COST_LIMIT_YUAN = float(os.getenv("COST_LIMIT_YUAN", "30"))
PRICE_IN = float(os.getenv("PRICE_INPUT_PER_MILLION", "2"))
PRICE_OUT = float(os.getenv("PRICE_OUTPUT_PER_MILLION", "8"))
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8321"))
