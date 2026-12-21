"""Робота з Gemini: аналіз конспекту і генерація питань із хибними уявленнями."""
import asyncio
import logging
import random
import re
import time
from typing import Awaitable, Callable

try:  # новіші google-genai тягнуть httpx2 замість httpx
    import httpx as _httpx
except ImportError:
    try:
        import httpx2 as _httpx
    except ImportError:
        _httpx = None
_NET_ERRORS = (ConnectionError, OSError) + ((_httpx.TransportError,) if getattr(_httpx, "TransportError", None) else ())
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field, ValidationError

from .config import GEMINI_API_KEY, GEMINI_ATTEMPT_TIMEOUT, GEMINI_MODEL, GEMINI_TOTAL_TIMEOUT

log = logging.getLogger(__name__)


# ---------- схеми відповіді ----------
class Topic(BaseModel):
    name: str = Field(description="Коротка назва теми")
    summary: str = Field(description="2–3 речення суті теми простими словами")
    facts: list[str] = Field(description="3–6 ключових фактів, формул чи визначень")


class Summary(BaseModel):
    title: str = Field(description="Назва матеріалу")
    topics: list[Topic]


class Distractor(BaseModel):
    option_index: int
    misconception: str = Field(description="Яке реальне хибне уявлення стоїть за цим варіантом")


class Question(BaseModel):
    topic: str = Field(description="Назва теми точно як у конспекті")
    text: str
    options: list[str] = Field(description="Рівно 4 варіанти")
    correct_index: int = Field(description="Індекс правильного варіанта, 0–3")
    explanation: str = Field(description="1–2 речення, чому правильна відповідь правильна")
    distractors: list[Distractor]


class Quiz(BaseModel):
    questions: list[Question]


SUMMARY_PROMPT = """Ти — помічник учня, який готується до НМТ чи іспиту.
Перед тобою конспект (PDF або фото сторінок). Уважно прочитай його, включно з рукописним текстом.
Склади короткий структурований конспект українською мовою:
- title: назва матеріалу;
- topics: від 2 до 8 тем; для кожної — суть у 2–3 реченнях і 3–6 ключових фактів.
Спирайся лише на те, що є в матеріалі. Не вигадуй фактів, яких там немає.
Якщо матеріал нечитабельний або порожній, поверни одну тему з назвою "Не вдалося прочитати"."""

QUIZ_PROMPT = """Ось конспект учня у форматі JSON:
{summary}

Склади {n} питань із вибором однієї відповіді (4 варіанти) українською мовою.
Вимоги:
1. Питання перевіряють розуміння, а не дослівне запам'ятовування фрази з конспекту.
2. Розподіли питання рівномірно між темами. Поле topic — точно назва теми з конспекту.
3. Неправильні варіанти (дистрактори) мають відображати РЕАЛЬНІ типові помилки й хибні уявлення,
   у які учні щиро вірять (переплутані поняття, неправильний знак, зворотний причинно-наслідковий
   зв'язок, надмірне узагальнення тощо). Для кожного дистрактора поясни в distractors, яке хибне
   уявлення за ним стоїть. Без жартівливих чи очевидно абсурдних варіантів.
4. Правильна відповідь не повинна вирізнятися довжиною чи стилем. Розташовуй її на різних позиціях.
5. Факти — тільки з конспекту.
{extra}"""


# Тимчасові помилки: модель перевантажена (503), ліміт запитів (429), збої сервера
RETRY_CODES = {408, 429, 500, 502, 503, 504}
WaitCallback = Callable[[int, float, str], Awaitable[None]]


class GeminiTimeout(Exception):
    """Модель так і не відповіла за GEMINI_TOTAL_TIMEOUT секунд."""


def _retry_reason(e: Exception) -> str | None:
    """Повертає коротку причину, якщо помилку варто повторити, інакше None."""
    if isinstance(e, errors.APIError):
        if e.code in (429,):
            return "ліміт запитів"
        if e.code in RETRY_CODES:
            return "модель перевантажена"
        return None  # 400/401/403/404 — повтор не допоможе (поганий ключ, запит тощо)
    if isinstance(e, asyncio.TimeoutError):
        return "модель довго не відповідає"
    if isinstance(e, _NET_ERRORS):
        return "проблема з мережею"
    if isinstance(e, (ValidationError, ValueError)):
        return "модель повернула некоректну відповідь"
    return None


class Gemini:
    def __init__(self):
        self.client = genai.Client(api_key=GEMINI_API_KEY)
        self.model = GEMINI_MODEL

    async def resolve_model(self) -> str:
        """Якщо модель не задана в .env — беремо найновішу стабільну Flash-модель."""
        if self.model:
            return self.model
        candidates = []
        try:
            pager = await self.client.aio.models.list()
            async for m in pager:
                name = (m.name or "").removeprefix("models/")
                actions = m.supported_actions or []
                if "generateContent" not in actions:
                    continue
                if not re.fullmatch(r"gemini-\d+(\.\d+)?-flash", name):
                    continue  # без lite/preview/image/tts/live
                ver = float(re.match(r"gemini-(\d+(?:\.\d+)?)", name).group(1))
                candidates.append((ver, name))
        except Exception as e:  # noqa: BLE001
            log.warning("models.list() не спрацював: %s", e)
        self.model = max(candidates)[1] if candidates else "gemini-2.5-flash"
        log.info("Gemini model: %s", self.model)
        return self.model

    async def _json(self, contents, schema, on_wait: WaitCallback | None = None):
        """Запит до Gemini з повторами, доки не буде відповіді або не мине GEMINI_TOTAL_TIMEOUT."""
        deadline = time.monotonic() + GEMINI_TOTAL_TIMEOUT
        attempt = 0
        while True:
            attempt += 1
            left = deadline - time.monotonic()
            try:
                return await asyncio.wait_for(
                    self._json_once(contents, schema), timeout=max(5.0, min(GEMINI_ATTEMPT_TIMEOUT, left))
                )
            except Exception as e:  # noqa: BLE001
                reason = _retry_reason(e)
                if reason is None:
                    raise
                # 2, 4, 8, 16, 30, 30… секунд + трохи випадковості
                delay = min(30.0, 2.0 ** attempt) + random.uniform(0, 1.5)
                if time.monotonic() + delay >= deadline:
                    raise GeminiTimeout(f"немає відповіді за {GEMINI_TOTAL_TIMEOUT} с ({attempt} спроб): {e}") from e
                log.warning("Gemini, спроба %d: %s (%s). Повтор через %.0f с", attempt, reason, e, delay)
                if on_wait:
                    try:
                        await on_wait(attempt, delay, reason)
                    except Exception:  # noqa: BLE001 — повідомлення в чат не має ламати запит
                        log.debug("on_wait failed", exc_info=True)
                await asyncio.sleep(delay)

    async def _json_once(self, contents, schema):
        model = await self.resolve_model()
        resp = await self.client.aio.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
                temperature=0.4,
            ),
        )
        if resp.parsed is not None:
            return resp.parsed
        return schema.model_validate_json(resp.text)

    async def summarize(self, files: list[tuple[bytes, str]], on_wait: WaitCallback | None = None) -> dict:
        parts = [types.Part.from_bytes(data=data, mime_type=mime) for data, mime in files]
        result: Summary = await self._json(parts + [SUMMARY_PROMPT], Summary, on_wait)
        return result.model_dump()

    async def make_quiz(self, summary: dict, n: int, focus_topics: list[str] | None = None,
                        on_wait: WaitCallback | None = None) -> list[dict]:
        import json

        extra = ""
        if focus_topics:
            extra = (
                "6. Зроби більшість питань (приблизно 2/3) по цих слабких темах: "
                + ", ".join(focus_topics)
                + ". Формулюй питання інакше, ніж у попередніх раундах."
            )
        prompt = QUIZ_PROMPT.format(
            summary=json.dumps(summary, ensure_ascii=False), n=n, extra=extra
        )
        quiz: Quiz = await self._json([prompt], Quiz, on_wait)
        out = []
        for q in quiz.questions:
            if len(q.options) != 4 or not 0 <= q.correct_index < 4:
                continue  # відкидаємо криві питання замість падіння
            out.append(
                {
                    "topic": q.topic,
                    "text": q.text,
                    "options": q.options,
                    "correct_index": q.correct_index,
                    "explanation": q.explanation,
                    "misconceptions": {
                        str(d.option_index): d.misconception
                        for d in q.distractors
                        if 0 <= d.option_index < 4 and d.option_index != q.correct_index
                    },
                }
            )
        return out
