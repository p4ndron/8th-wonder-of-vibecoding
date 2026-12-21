import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
# Порожньо = бот сам обере найновішу стабільну Flash-модель через models.list()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "").strip()
DB_PATH = os.environ.get("DB_PATH", "data/bot.db")
QUESTIONS_PER_ROUND = int(os.environ.get("QUESTIONS_PER_ROUND", "8"))
# Скільки секунд чекати одну спробу запиту до Gemini і скільки всього (з повторами)
GEMINI_ATTEMPT_TIMEOUT = float(os.environ.get("GEMINI_ATTEMPT_TIMEOUT", "120") or 120)
GEMINI_TOTAL_TIMEOUT = float(os.environ.get("GEMINI_TOTAL_TIMEOUT", "600") or 600)
MAX_FILE_MB = 20  # ліміт Bot API на завантаження файлів ботом

# --- Mini App ---
# Вебсервер Mini App запускається разом із ботом на цьому порту
WEB_HOST = os.environ.get("WEB_HOST", "127.0.0.1").strip() or "127.0.0.1"
WEB_PORT = int(os.environ.get("WEB_PORT", "8080") or 8080)
# Публічна HTTPS-адреса Mini App (наприклад, від ngrok). Порожньо = див. AUTO_TUNNEL
MINIAPP_URL = os.environ.get("MINIAPP_URL", "").strip().rstrip("/")
# 1 = бот сам запустить cloudflared і отримає адресу https://….trycloudflare.com
AUTO_TUNNEL = os.environ.get("AUTO_TUNNEL", "1").strip().lower() in ("1", "true", "yes", "on")
CLOUDFLARED_PATH = os.environ.get("CLOUDFLARED_PATH", "cloudflared").strip() or "cloudflared"
# Протокол тунелю cloudflared: http2 (TCP 443, працює майже всюди), quic або auto
TUNNEL_PROTOCOL = os.environ.get("TUNNEL_PROTOCOL", "http2").strip().lower() or "http2"
