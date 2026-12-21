"""Робота з Gemini: аналіз конспекту і генерація питань із хибними уявленнями."""
import logging
import re

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from .config import GEMINI_API_KEY, GEMINI_MODEL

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

    async def _json(self, contents, schema):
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

    async def summarize(self, files: list[tuple[bytes, str]]) -> dict:
        parts = [types.Part.from_bytes(data=data, mime_type=mime) for data, mime in files]
        result: Summary = await self._json(parts + [SUMMARY_PROMPT], Summary)
        return result.model_dump()

    async def make_quiz(self, summary: dict, n: int, focus_topics: list[str] | None = None) -> list[dict]:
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
        quiz: Quiz = await self._json([prompt], Quiz)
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
