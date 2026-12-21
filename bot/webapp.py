"""Вебсервер Mini App: віддає зібраний React-інтерфейс і JSON API з даними з бази бота."""
import asyncio
import logging
from pathlib import Path

from aiogram import Bot
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import BOT_TOKEN, QUESTIONS_PER_ROUND
from .db import DB
from .gemini import Gemini
from .stats import build_progress
from .webauth import InitDataError, validate_init_data

log = logging.getLogger(__name__)
DIST = Path(__file__).resolve().parent.parent / "miniapp" / "dist"


def create_app(db: DB, bot: Bot, gemini: Gemini) -> FastAPI:
    app = FastAPI(title="Confidence bot Mini App", docs_url=None, redoc_url=None, openapi_url=None)
    busy: set[int] = set()  # користувачі, для яких зараз генерується раунд

    def auth(init_data: str | None) -> int:
        try:
            user = validate_init_data(init_data or "", BOT_TOKEN)
        except InitDataError as e:
            raise HTTPException(401, f"Telegram initData не пройшла перевірку: {e}")
        return int(user["id"])

    async def pick_material(user_id: int, material_id: int | None) -> tuple[dict | None, list[dict]]:
        materials = await db.user_materials(user_id)
        if not materials:
            return None, []
        if material_id is not None:
            chosen = next((m for m in materials if m["id"] == material_id), None)
            if not chosen:
                raise HTTPException(404, "Матеріал не знайдено")
        else:  # найновіший матеріал, по якому вже є відповіді
            chosen = next((m for m in materials if m["answers"]), materials[0])
        return await db.get_material(chosen["id"]), materials

    @app.get("/api/progress")
    async def progress(material_id: int | None = None,
                       x_telegram_init_data: str | None = Header(default=None)):
        user_id = auth(x_telegram_init_data)
        material, materials = await pick_material(user_id, material_id)
        if not material:
            return {"empty": True, "materials": []}
        answers = await db.material_answers(material["id"], user_id)
        data = build_progress(material, answers)
        data["materials"] = [{"id": m["id"], "title": m["title"], "answers": m["answers"]} for m in materials]
        data["questions_per_round"] = QUESTIONS_PER_ROUND
        return data

    @app.post("/api/review")
    async def start_review(request: Request, x_telegram_init_data: str | None = Header(default=None)):
        """Кнопка «Почати повторення»: бот надсилає в чат новий раунд по слабких темах."""
        user_id = auth(x_telegram_init_data)
        body = await request.json() if await request.body() else {}
        material, _ = await pick_material(user_id, body.get("material_id"))
        if not material:
            raise HTTPException(400, "Спочатку надішли боту конспект")
        if user_id in busy:
            return {"ok": True, "already": True}
        answers = await db.material_answers(material["id"], user_id)
        weak = build_progress(material, answers)["weak_topics"]

        from .handlers import begin_round  # тут, щоб уникнути циклічного імпорту

        async def run():
            busy.add(user_id)
            try:
                await begin_round(bot, user_id, db, gemini, user_id, material["id"], weak or None)
            except Exception:
                log.exception("review round from Mini App failed")
            finally:
                busy.discard(user_id)

        asyncio.create_task(run())
        return {"ok": True}

    @app.exception_handler(HTTPException)
    async def http_error(_, exc: HTTPException):
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code)

    if DIST.is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def index(path: str):
            f = (DIST / path).resolve()
            if path and f.is_file() and DIST in f.parents:
                return FileResponse(f)
            # index.html не кешуємо, щоб Telegram завжди брав свіжу версію
            return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
    else:
        log.warning("Немає папки %s — інтерфейс Mini App не зібрано", DIST)

    return app
