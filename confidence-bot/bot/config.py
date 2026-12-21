import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
# Порожньо = бот сам обере найновішу стабільну Flash-модель через models.list()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "").strip()
DB_PATH = os.environ.get("DB_PATH", "data/bot.db")
QUESTIONS_PER_ROUND = int(os.environ.get("QUESTIONS_PER_ROUND", "8"))
MAX_FILE_MB = 20  # ліміт Bot API на завантаження файлів ботом
