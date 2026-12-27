"""پیکربندی مرکزی از متغیرهای محیطی و سقف‌های ایمنی."""
import base64
import hashlib
import logging
import os

log = logging.getLogger("studio")


def _load_env_file():
    """بارگذاری ساده فایل .env در توسعه محلی (بدون وابستگی اضافه)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key, val = key.strip(), val.strip().strip('"').strip("'")
                os.environ.setdefault(key, val)
    except OSError:
        pass


_load_env_file()


def _bool(name, default=False):
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _int(name, default):
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


ENV = os.getenv("APP_ENV", "production" if os.getenv("RENDER") else "development").lower()
DEBUG = _bool("DEBUG", ENV != "production")

# --- پلتفرم ---
BASE_URL = (os.getenv("BASE_URL") or os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")
DATABASE_URL = os.getenv("DATABASE_URL", "")
REDIS_URL = os.getenv("REDIS_URL", "")
SECRET_KEY = os.getenv("SECRET_KEY", "")
STUDIO_BOT_TOKEN = (os.getenv("STUDIO_BOT_TOKEN") or os.getenv("BOT_TOKEN", ""))
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x.strip().lstrip("-").isdigit()]
DEV_AUTH = _bool("DEV_AUTH", ENV != "production" and not STUDIO_BOT_TOKEN)
ALLOW_PRIVATE_HTTP = _bool("ALLOW_PRIVATE_HTTP", False)
INLINE_WORKER = _bool("INLINE_WORKER", ENV != "production")

# --- هوش مصنوعی (سازگار با OpenAI) ---
AI_BASE_URL = os.getenv("AI_BASE_URL", "").rstrip("/")
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_MODEL = os.getenv("AI_MODEL", "")
AI_MAX_TOKENS = _int("AI_MAX_TOKENS", 4000)

# --- سقف‌ها ---
MAX_PROJECTS_PER_USER = _int("MAX_PROJECTS", 30)
MAX_NODES = _int("MAX_NODES", 200)
MAX_EDGES = _int("MAX_EDGES", 500)
MAX_STEPS = _int("MAX_STEPS", 250)
MAX_LOOP_ITERATIONS = 500
MAX_VERSIONS = _int("MAX_VERSIONS", 20)
MAX_RECORDS_PER_TABLE = _int("MAX_RECORDS_PER_TABLE", 5000)
MAX_BROADCAST = _int("MAX_BROADCAST", 5000)
HTTP_TIMEOUT = _int("HTTP_TIMEOUT", 20)
PAYLOAD_LIMIT = 2_000_000

# --- Telegram ---
TG_API = "https://api.telegram.org"

log_level = logging.DEBUG if DEBUG else logging.INFO
logging.basicConfig(level=log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def is_production():
    return ENV == "production"


def require_secret():
    if not SECRET_KEY:
        if is_production():
            raise RuntimeError("متغیر محیطی SECRET_KEY تنظیم نشده است.")
        return "dev-insecure-secret-key-change-me"
    return SECRET_KEY


def fernet_key():
    digest = hashlib.sha256(require_secret().encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def missing_env():
    """لیست متغیرهای ضروری که در حالت Production خالی هستند."""
    missing = []
    if is_production():
        if not SECRET_KEY:
            missing.append("SECRET_KEY")
        if not os.getenv("MONGO_URI"):
            missing.append("MONGO_URI")
        if not REDIS_URL:
            missing.append("REDIS_URL")
        if not BASE_URL:
            missing.append("BASE_URL")
        if not STUDIO_BOT_TOKEN:
            missing.append("STUDIO_BOT_TOKEN")
    return missing
