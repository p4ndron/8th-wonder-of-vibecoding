"""Чотири зони знань: порівняння впевненості з результатом."""

SURE, GUESS, DONT_KNOW = "sure", "guess", "dont_know"

CONFIDENCE_LABELS = {
    SURE: "🟢 знаю",
    GUESS: "🟡 здогадуюсь",
    DONT_KNOW: "🔴 не знаю",
}

SOLID, ILLUSION, GAP, LUCKY = "solid", "illusion", "gap", "lucky"

ZONE_META = {
    SOLID: ("💪 Міцні знання", "Впевнений і правий. Повторювати рідше."),
    ILLUSION: ("🪞 Ілюзія знання", "Впевнений, але помилився. Найнебезпечніша зона: тут ти найбільше втрачаєш на контрольній."),
    GAP: ("🕳 Чесна прогалина", "Не знав і чесно це визнав. Легко закрити: просто вивчи."),
    LUCKY: ("🍀 Вгадав", "Правильно, але без упевненості. Знання ще крихке."),
}

ZONE_ORDER = [ILLUSION, GAP, LUCKY, SOLID]


def classify(confidence: str, is_correct: bool) -> str:
    """🟢 + правильно = міцні; 🟢 + помилка = ілюзія;
    🟡/🔴 + правильно = вгадав; 🟡/🔴 + помилка = чесна прогалина."""
    if confidence == SURE:
        return SOLID if is_correct else ILLUSION
    return LUCKY if is_correct else GAP


def calibration(answers: list[dict]) -> dict[str, tuple[int, int]]:
    """Для кожного рівня впевненості: (правильних, усього)."""
    out: dict[str, tuple[int, int]] = {}
    for conf in (SURE, GUESS, DONT_KNOW):
        sub = [a for a in answers if a["confidence"] == conf]
        out[conf] = (sum(1 for a in sub if a["is_correct"]), len(sub))
    return out
