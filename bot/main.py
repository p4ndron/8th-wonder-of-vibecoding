import asyncio
import contextlib
import logging
import sys

import uvicorn
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, MenuButtonCommands, MenuButtonWebApp, WebAppInfo

from . import runtime
from .config import (AUTO_TUNNEL, BOT_TOKEN, CLOUDFLARED_PATH, GEMINI_API_KEY, TUNNEL_PROTOCOL,
                     MINIAPP_URL, WEB_HOST, WEB_PORT)
from .db import DB
from .gemini import Gemini
from .handlers import router
from .tunnel import start_cloudflared
from .webapp import create_app

log = logging.getLogger("bot")


class EmbeddedServer(uvicorn.Server):
    """uvicorn усередині процесу бота: Ctrl+C обробляє aiogram, а не uvicorn."""

    @contextlib.contextmanager
    def capture_signals(self):
        yield


async def setup_miniapp_url(force: bool = False) -> asyncio.subprocess.Process | None:
    """Визначає публічну адресу Mini App: з MINIAPP_URL або через тунель cloudflared."""
    if runtime.miniapp_url and not force:
        if not runtime.miniapp_url.startswith("https://"):
            log.warning("MINIAPP_URL має починатися з https:// — Telegram не відкриє http-адресу")
        return None
    if not AUTO_TUNNEL:
        log.warning("MINIAPP_URL порожній і AUTO_TUNNEL=0 — кнопка Mini App не з'явиться")
        return None
    try:
        proc, url = await start_cloudflared(CLOUDFLARED_PATH, WEB_PORT, TUNNEL_PROTOCOL)
    except FileNotFoundError:
        log.error("Не знайдено cloudflared. Встанови його (див. README) або вкажи MINIAPP_URL у .env")
        return None
    except Exception as e:
        log.error("Тунель cloudflared не запустився: %s", e)
        return None
    runtime.miniapp_url = url
    return proc


def announce(url: str):
    print("\n" + "=" * 60)
    print(f"  Mini App працює: {url}")
    print("  У Telegram: кнопка «📊 Прогрес» зліва від поля вводу або /app")
    print("=" * 60 + "\n", flush=True)


async def set_menu(bot: Bot):
    if runtime.miniapp_url:
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(
            text="📊 Прогрес", web_app=WebAppInfo(url=runtime.miniapp_url)))
    else:
        await bot.set_chat_menu_button(menu_button=MenuButtonCommands())


class TunnelKeeper:
    """Стежить за cloudflared: якщо він впав, запускає знову й оновлює кнопку «📊 Прогрес»."""

    def __init__(self, bot: Bot, proc: asyncio.subprocess.Process | None):
        self.bot, self.proc, self.stopping = bot, proc, False

    async def run(self):
        delay = 5
        while not self.stopping:
            if self.proc is not None:
                await self.proc.wait()
                if self.stopping:
                    return
                log.warning("Тунель cloudflared зупинився — перезапускаю…")
            await asyncio.sleep(delay)
            self.proc = await setup_miniapp_url(force=True)
            if self.proc is None:
                delay = min(delay * 2, 300)
                continue
            delay = 5
            with contextlib.suppress(Exception):
                await set_menu(self.bot)
            announce(runtime.miniapp_url)
            print("  (адреса змінилася: якщо Mini App вже відкрита, закрий її й відкрий знову)", flush=True)

    def stop(self):
        self.stopping = True
        if self.proc and self.proc.returncode is None:
            self.proc.kill()


async def main():
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    if not BOT_TOKEN or not GEMINI_API_KEY:
        sys.exit("Заповни BOT_TOKEN і GEMINI_API_KEY у файлі .env (див. .env.example)")

    db = DB()
    await db.connect()
    gemini = Gemini()
    await gemini.resolve_model()

    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(db=db, gemini=gemini)  # db і gemini потрапляють у хендлери як аргументи
    dp.include_router(router)

    # Вебсервер Mini App працює в тому ж процесі, що й бот (спільна база)
    server = EmbeddedServer(uvicorn.Config(
        create_app(db, bot, gemini), host=WEB_HOST, port=WEB_PORT, log_level="warning",
    ))
    web_task = asyncio.create_task(server.serve())
    await asyncio.sleep(0.5)
    if web_task.done():  # наприклад, порт уже зайнятий
        web_task.result()

    tunnel = await setup_miniapp_url()
    await bot.set_my_commands([
        BotCommand(command="start", description="Що вміє бот"),
        BotCommand(command="test", description="Новий раунд по останньому матеріалу"),
        BotCommand(command="app", description="Відкрити Mini App з прогресом"),
    ])
    await set_menu(bot)
    if runtime.miniapp_url:
        announce(runtime.miniapp_url)
    keeper = None
    if AUTO_TUNNEL and not MINIAPP_URL:  # стежимо лише за автоматичним тунелем
        keeper = TunnelKeeper(bot, tunnel)
        asyncio.create_task(keeper.run())

    try:
        await dp.start_polling(bot)
    finally:
        server.should_exit = True
        if keeper:
            keeper.stop()
        elif tunnel and tunnel.returncode is None:
            tunnel.kill()
        with contextlib.suppress(Exception):
            await web_task
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
