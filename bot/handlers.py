import logging
from html import escape
from io import BytesIO

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from . import zones as Z
from . import runtime
from .config import MAX_FILE_MB, QUESTIONS_PER_ROUND
from .db import DB
from .gemini import Gemini, GeminiTimeout

log = logging.getLogger(__name__)
router = Router()
LETTERS = "ABCD"


class Conf(CallbackData, prefix="c"):
    r: int
    q: int
    v: str


class Ans(CallbackData, prefix="a"):
    r: int
    q: int
    i: int


class Act(CallbackData, prefix="x"):
    action: str  # done / cancel / start / next / weak
    id: int = 0


def kb(*rows: list[tuple[str, CallbackData]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t, callback_data=cd.pack()) for t, cd in row] for row in rows
        ]
    )


def app_button() -> list[InlineKeyboardButton]:
    """Рядок із кнопкою Mini App (порожній, якщо адреса ще невідома)."""
    if not runtime.miniapp_url:
        return []
    return [InlineKeyboardButton(text="📊 Мій прогрес", web_app=WebAppInfo(url=runtime.miniapp_url))]


def with_app(markup: InlineKeyboardMarkup) -> InlineKeyboardMarkup:
    row = app_button()
    if row:
        markup.inline_keyboard.append(row)
    return markup


def wait_notifier(status: Message, base: str):
    """Колбек для Gemini: показує в чаті, що модель зайнята і бот пробує знову."""
    async def on_wait(attempt: int, delay: float, reason: str):
        await status.edit_text(
            f"{base}\n\n⏳ {reason.capitalize()}, чекаю {round(delay)} с і пробую ще раз (спроба {attempt + 1})…"
        )
    return on_wait


FAIL_TIMEOUT = "⌛ Модель так і не відповіла (зараз вона дуже завантажена)."


async def send_long(msg: Message, text: str, **kw):
    """Telegram обмежує повідомлення 4096 символами — ріжемо по абзацах."""
    chunks, cur = [], ""
    for para in text.split("\n\n"):
        if len(cur) + len(para) + 2 > 3900 and cur:
            chunks.append(cur)
            cur = ""
        cur += ("\n\n" if cur else "") + para
    chunks.append(cur)
    for i, c in enumerate(chunks):
        await msg.answer(c, **(kw if i == len(chunks) - 1 else {}))


# ---------------- старт і завантаження ----------------
@router.message(CommandStart())
async def cmd_start(m: Message, db: DB):
    await db.ensure_user(m.from_user.id, m.from_user.username)
    await m.answer(
        "Привіт! Я покажу не лише те, чого ти не знаєш, а й те, чого ти не знаєш, "
        "<b>хоча впевнений, що знаєш</b>.\n\n"
        "1. Надішли PDF або фото конспекту (можна кілька сторінок).\n"
        "2. Натисни «Готово» — я складу короткий конспект.\n"
        "3. Пройди тест: перед кожною відповіддю позначай, наскільки ти впевнений.\n"
        "4. Отримай карту: міцні знання, ілюзія знання, чесна прогалина, вгадав.\n\n"
        "/test — новий раунд по останньому матеріалу\n"
        "/app — відкрити Mini App з прогресом і картою знань"
    )


@router.message(Command("app"))
async def cmd_app(m: Message):
    row = app_button()
    if not row:
        await m.answer("Mini App ще не налаштована: адреса невідома. Див. інструкцію в README (MINIAPP_URL / AUTO_TUNNEL).")
        return
    await m.answer(
        "📊 Прогрес, карта знань по темах, калібрування впевненості і список «що повторити»:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[row]),
    )


@router.message(F.photo | F.document)
async def on_file(m: Message, db: DB):
    await db.ensure_user(m.from_user.id, m.from_user.username)
    if m.photo:
        ph = m.photo[-1]  # найбільша роздільність
        file_id, mime, size = ph.file_id, "image/jpeg", ph.file_size or 0
    else:
        d = m.document
        mime = d.mime_type or ""
        if mime != "application/pdf" and not mime.startswith("image/"):
            await m.answer("Поки що я читаю лише PDF і зображення 📄🖼")
            return
        file_id, size = d.file_id, d.file_size or 0
    if size > MAX_FILE_MB * 1024 * 1024:
        await m.answer(f"Файл завеликий: Telegram дозволяє боту завантажити до {MAX_FILE_MB} МБ.")
        return
    count = await db.add_pending(m.from_user.id, file_id, mime)
    # Для альбому Telegram шле кожне фото окремо — відповідаємо лише на перше в групі
    if m.media_group_id and count > 1:
        return
    await m.answer(
        f"Отримав ({count}). Надішли ще сторінки або натисни «Готово».",
        reply_markup=kb([("✅ Готово", Act(action="done")), ("✖️ Скасувати", Act(action="cancel"))]),
    )


@router.callback_query(Act.filter(F.action == "cancel"))
async def on_cancel(cb: CallbackQuery, db: DB):
    await db.clear_pending(cb.from_user.id)
    await cb.message.edit_text("Скасовано. Можеш надіслати інший матеріал.")
    await cb.answer()


def format_summary(s: dict) -> str:
    parts = [f"📘 <b>{escape(s['title'])}</b>"]
    for i, t in enumerate(s["topics"], 1):
        facts = "\n".join(f"• {escape(f)}" for f in t["facts"])
        parts.append(f"<b>{i}. {escape(t['name'])}</b>\n{escape(t['summary'])}\n{facts}")
    return "\n\n".join(parts)


@router.callback_query(Act.filter(F.action == "done"))
async def on_done(cb: CallbackQuery, db: DB, gemini: Gemini, bot: Bot):
    files = await db.pop_pending(cb.from_user.id)
    if not files:
        await cb.answer("Спочатку надішли PDF або фото", show_alert=True)
        return
    await cb.answer()
    base = f"⏳ Читаю матеріал ({len(files)} файл.)… це може зайняти до хвилини."
    await cb.message.edit_text(base)
    try:
        blobs = []
        for f in files:
            buf: BytesIO = await bot.download(f["file_id"], destination=BytesIO())
            blobs.append((buf.getvalue(), f["mime_type"]))
        summary = await gemini.summarize(blobs, on_wait=wait_notifier(cb.message, base))
    except GeminiTimeout:
        log.exception("summarize timed out")
        for f in files:  # повертаємо файли, щоб можна було просто натиснути «Готово» ще раз
            await db.add_pending(cb.from_user.id, f["file_id"], f["mime_type"])
        await cb.message.edit_text(
            FAIL_TIMEOUT + " Файли збережено, спробуй ще раз за кілька хвилин.",
            reply_markup=kb([("🔁 Спробувати ще раз", Act(action="done"))]),
        )
        return
    except Exception:
        log.exception("summarize failed")
        await cb.message.edit_text("😔 Не вдалося обробити матеріал. Спробуй ще раз або надішли чіткіше фото.")
        return
    mid = await db.add_material(cb.from_user.id, summary)
    await cb.message.delete()
    await send_long(
        cb.message,
        format_summary(summary),
        reply_markup=kb([("🧠 Почати тест", Act(action="start", id=mid))]),
    )


# ---------------- раунд тесту ----------------
async def begin_round(bot: Bot, chat_id: int, db: DB, gemini: Gemini, user_id: int, material_id: int,
                      focus: list[str] | None = None):
    material = await db.get_material(material_id)
    status = await bot.send_message(chat_id, "⏳ Складаю питання…")
    try:
        qs = await gemini.make_quiz(material["summary"], QUESTIONS_PER_ROUND, focus,
                                    on_wait=wait_notifier(status, "⏳ Складаю питання…"))
    except GeminiTimeout:
        log.exception("make_quiz timed out")
        await status.edit_text(FAIL_TIMEOUT + " Спробуй ще раз за кілька хвилин: /test")
        return
    except Exception:
        log.exception("make_quiz failed")
        await status.edit_text("😔 Не вдалося скласти питання. Спробуй ще раз: /test")
        return
    if not qs:
        await status.edit_text("😔 Модель повернула порожній тест. Спробуй ще раз: /test")
        return
    qids = await db.add_questions(material_id, qs)
    rid = await db.start_round(material_id, user_id, qids)
    rnd = await db.get_round(rid)
    note = f"\nФокус на темах: {escape(', '.join(focus))}" if focus else ""
    await status.edit_text(
        f"🎯 Раунд {rnd['number']}: {len(qids)} питань.{note}\n\n"
        "Перед відповіддю чесно познач впевненість: 🟢 знаю / 🟡 здогадуюсь / 🔴 не знаю."
    )
    await send_question(bot, chat_id, db, rid)


def question_text(q: dict, pos: int, total: int) -> str:
    opts = "\n".join(f"<b>{LETTERS[i]})</b> {escape(o)}" for i, o in enumerate(q["options"]))
    return (
        f"<i>Питання {pos + 1}/{total} · {escape(q['topic'])}</i>\n\n"
        f"<b>{escape(q['text'])}</b>\n\n{opts}"
    )


async def send_question(bot: Bot, chat_id: int, db: DB, rid: int):
    rnd = await db.get_round(rid)
    qid = rnd["question_ids"][rnd["position"]]
    q = await db.get_question(qid)
    await bot.send_message(
        chat_id,
        question_text(q, rnd["position"], len(rnd["question_ids"])) + "\n\nНаскільки ти впевнений?",
        reply_markup=kb([(label, Conf(r=rid, q=qid, v=v)) for v, label in Z.CONFIDENCE_LABELS.items()]),
    )


def is_current(rnd: dict, qid: int) -> bool:
    return (
        rnd["finished_at"] is None
        and rnd["position"] < len(rnd["question_ids"])
        and rnd["question_ids"][rnd["position"]] == qid
    )


@router.callback_query(Act.filter(F.action == "start"))
async def on_start_test(cb: CallbackQuery, callback_data: Act, db: DB, gemini: Gemini):
    await cb.answer()
    await cb.message.edit_reply_markup(reply_markup=None)
    await begin_round(cb.bot, cb.message.chat.id, db, gemini, cb.from_user.id, callback_data.id)


@router.message(Command("test"))
async def cmd_test(m: Message, db: DB, gemini: Gemini):
    material = await db.latest_material(m.from_user.id)
    if not material:
        await m.answer("Спочатку надішли конспект (PDF або фото).")
        return
    await begin_round(m.bot, m.chat.id, db, gemini, m.from_user.id, material["id"])


@router.callback_query(Conf.filter())
async def on_confidence(cb: CallbackQuery, callback_data: Conf, db: DB):
    rnd = await db.get_round(callback_data.r)
    if rnd["user_id"] != cb.from_user.id or not is_current(rnd, callback_data.q):
        await cb.answer("Це питання вже неактуальне")
        return
    await db.set_confidence(callback_data.r, callback_data.q, callback_data.v)
    q = await db.get_question(callback_data.q)
    await cb.message.edit_text(
        question_text(q, rnd["position"], len(rnd["question_ids"]))
        + f"\n\nТвоя впевненість: {Z.CONFIDENCE_LABELS[callback_data.v]}\nТвоя відповідь?",
        reply_markup=kb([(LETTERS[i], Ans(r=callback_data.r, q=callback_data.q, i=i)) for i in range(4)]),
    )
    await cb.answer()


@router.callback_query(Ans.filter())
async def on_answer(cb: CallbackQuery, callback_data: Ans, db: DB):
    rid, qid, idx = callback_data.r, callback_data.q, callback_data.i
    rnd = await db.get_round(rid)
    ans = await db.get_answer(rid, qid)
    if rnd["user_id"] != cb.from_user.id or not is_current(rnd, qid) or not ans or not ans["confidence"]:
        await cb.answer("Це питання вже неактуальне")
        return
    q = await db.get_question(qid)
    correct = idx == q["correct_index"]
    zone = Z.classify(ans["confidence"], correct)
    await db.save_answer(rid, qid, idx, correct, zone)
    await cb.answer()

    zname, _ = Z.ZONE_META[zone]
    lines = [
        question_text(q, rnd["position"], len(rnd["question_ids"])),
        "",
        f"Впевненість: {Z.CONFIDENCE_LABELS[ans['confidence']]} · Відповідь: {LETTERS[idx]}",
        ("✅ Правильно!" if correct else f"❌ Неправильно. Правильна відповідь: <b>{LETTERS[q['correct_index']]}</b>"),
        f"Зона: {zname}",
    ]
    trap = q["misconceptions"].get(str(idx))
    if not correct and trap:
        lines.append(f"🪤 Типова пастка: {escape(trap)}")
    lines.append(f"💡 {escape(q['explanation'])}")
    await cb.message.edit_text("\n".join(lines), reply_markup=None)

    rnd = await db.get_round(rid)
    if rnd["position"] < len(rnd["question_ids"]):
        await send_question(cb.bot, cb.message.chat.id, db, rid)
    else:
        await db.finish_round(rid)
        await send_report(cb.message, db, rid)


# ---------------- підсумок раунду ----------------
def weak_topics(answers: list[dict]) -> list[str]:
    """Слабкі теми, ілюзії знання першими (вони повертаються найчастіше)."""
    score: dict[str, int] = {}
    weight = {Z.ILLUSION: 3, Z.GAP: 2, Z.LUCKY: 1}
    for a in answers:
        if a["zone"] in weight:
            score[a["topic"]] = score.get(a["topic"], 0) + weight[a["zone"]]
    return sorted(score, key=score.get, reverse=True)


async def send_report(msg: Message, db: DB, rid: int):
    rnd = await db.get_round(rid)
    answers = await db.round_answers(rid)
    total = len(answers)
    right = sum(a["is_correct"] for a in answers)
    parts = [f"📊 <b>Підсумок раунду {rnd['number']}</b>\nТочність: {right}/{total} ({round(100 * right / total)}%)"]

    for zone in Z.ZONE_ORDER:
        items = [a for a in answers if a["zone"] == zone]
        name, hint = Z.ZONE_META[zone]
        block = f"<b>{name}: {len(items)}</b>\n<i>{hint}</i>"
        if items and zone != Z.SOLID:
            block += "\n" + "\n".join(f"• {escape(a['topic'])}: {escape(a['text'][:90])}" for a in items)
        parts.append(block)

    cal = Z.calibration(answers)
    cal_lines = []
    for conf, (ok, n) in cal.items():
        if n:
            cal_lines.append(f"{Z.CONFIDENCE_LABELS[conf]}: правильно {ok}/{n} ({round(100 * ok / n)}%)")
    parts.append("🎯 <b>Калібрування</b> (коли ти так кажеш, наскільки часто ти правий)\n" + "\n".join(cal_lines))
    sure_ok, sure_n = cal[Z.SURE]
    if sure_n and sure_ok / sure_n < 0.75:
        parts.append("⚠️ Коли ти кажеш «знаю», ти часто помиляєшся. Саме тут ховається ілюзія компетентності.")

    weak = weak_topics(answers)
    buttons = []
    if weak:
        buttons.append([("🔁 Новий раунд по слабких темах", Act(action="next", id=rid))])
        buttons.append([("📖 Конспект слабких тем", Act(action="weak", id=rid))])
    else:
        parts.append("🏆 Усе у зоні міцних знань! Повтори через кілька днів, щоб перевірити, що не забулося.")
        buttons.append([("🔁 Ще раунд", Act(action="next", id=rid))])
    await send_long(msg, "\n\n".join(parts), reply_markup=with_app(kb(*buttons)))


@router.callback_query(Act.filter(F.action == "next"))
async def on_next_round(cb: CallbackQuery, callback_data: Act, db: DB, gemini: Gemini):
    rnd = await db.get_round(callback_data.id)
    if rnd["user_id"] != cb.from_user.id:
        await cb.answer()
        return
    await cb.answer()
    await cb.message.edit_reply_markup(reply_markup=None)
    weak = weak_topics(await db.round_answers(rnd["id"]))
    await begin_round(cb.bot, cb.message.chat.id, db, gemini, cb.from_user.id, rnd["material_id"], weak or None)


@router.callback_query(Act.filter(F.action == "weak"))
async def on_weak_summary(cb: CallbackQuery, callback_data: Act, db: DB):
    rnd = await db.get_round(callback_data.id)
    if rnd["user_id"] != cb.from_user.id:
        await cb.answer()
        return
    await cb.answer()
    weak = weak_topics(await db.round_answers(rnd["id"]))
    material = await db.get_material(rnd["material_id"])
    topics = [t for t in material["summary"]["topics"] if t["name"] in weak]
    if not topics:  # модель могла трохи змінити назву теми
        topics = material["summary"]["topics"]
    text = format_summary({"title": "Повтори ці теми", "topics": topics})
    await send_long(
        cb.message, text,
        reply_markup=kb([("🔁 Новий раунд по слабких темах", Act(action="next", id=rnd["id"]))]),
    )
