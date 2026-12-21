
import os
import asyncio

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import (
    Message,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo
)
from dotenv import load_dotenv
import uvicorn

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://example.com")

app = FastAPI(title="Hackathon Telegram App")

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()


# -------------------------
# TELEGRAM BOT
# -------------------------

@dp.message(CommandStart())
async def start(message: Message):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🚀 Відкрити застосунок",
                    web_app=WebAppInfo(url=WEBAPP_URL)
                )
            ]
        ]
    )

    await message.answer(
        "Вітаю! Натисни кнопку нижче, щоб відкрити застосунок.",
        reply_markup=keyboard
    )


# -------------------------
# WEB APP
# -------------------------

@app.get("/", response_class=HTMLResponse)
async def home():
    return """
    <!DOCTYPE html>
    <html lang="uk">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Hackathon App</title>

        <script src="https://telegram.org/js/telegram-web-app.js"></script>

        <style>
            * {
                box-sizing: border-box;
            }

            body {
                margin: 0;
                padding: 25px;
                font-family: Arial, sans-serif;
                background: var(--tg-theme-bg-color, #17212b);
                color: var(--tg-theme-text-color, white);
            }

            .container {
                max-width: 500px;
                margin: 50px auto;
                text-align: center;
            }

            h1 {
                font-size: 28px;
            }

            p {
                color: var(--tg-theme-hint-color, #aaa);
            }

            button {
                width: 100%;
                padding: 16px;
                border: none;
                border-radius: 12px;
                background: var(--tg-theme-button-color, #2481cc);
                color: var(--tg-theme-button-text-color, white);
                font-size: 16px;
                cursor: pointer;
            }

            .card {
                padding: 25px;
                margin: 25px 0;
                border-radius: 16px;
                background: var(--tg-theme-secondary-bg-color, #232e3c);
            }
        </style>
    </head>

    <body>
        <div class="container">
            <h1>🚀 Hackathon App</h1>
            <p>Ласкаво просимо до нашого проєкту!</p>

            <div class="card">
                <h2 id="username">Привіт!</h2>
                <p>Це стартова сторінка Telegram Mini App.</p>
            </div>

            <button onclick="showMessage()">
                Натисни мене
            </button>
        </div>

        <script>
            const tg = window.Telegram.WebApp;

            tg.ready();
            tg.expand();

            const user = tg.initDataUnsafe?.user;

            if (user) {
                document.getElementById("username").innerText =
                    "Привіт, " + (user.first_name || "користувач") + "!";
            }

            function showMessage() {
                tg.showAlert("Застосунок працює!");
            }
        </script>
    </body>
    </html>
    """


# -------------------------
# API
# -------------------------

@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "message": "Hackathon API is running"
    }


# -------------------------
# STARTUP / SHUTDOWN
# -------------------------

@app.on_event("startup")
async def startup():
    if bot:
        asyncio.create_task(dp.start_polling(bot))


@app.on_event("shutdown")
async def shutdown():
    if bot:
        await bot.session.close()


# -------------------------
# RUN
# -------------------------

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
