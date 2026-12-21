"""Рахує все, що показує Mini App: раунди, зони, теми, калібрування, що повторити."""
from datetime import datetime, timedelta, timezone

from . import zones as Z

# Очікувана точність для кожного рівня впевненості (для графіка калібрування)
EXPECTED = {Z.SURE: 90, Z.GUESS: 50, Z.DONT_KNOW: 10}
# Через скільки днів повторити тему залежно від її головної зони
REVIEW_DAYS = {Z.ILLUSION: 1, Z.GAP: 1, Z.LUCKY: 3, Z.SOLID: 7}
# Вага зони для вибору «головної» зони теми і для порядку в «Повторити»
WEIGHT = {Z.ILLUSION: 3, Z.GAP: 2, Z.LUCKY: 1}


def _parse(ts: str | None) -> datetime:
    if not ts:
        return datetime.now(timezone.utc)
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def dominant_zone(z: dict[str, int]) -> str:
    total = sum(z.values())
    if not total:
        return Z.SOLID
    # ілюзія важить найбільше: навіть одна впевнена помилка з кількох — тривожний знак
    score = {Z.ILLUSION: z[Z.ILLUSION] * 2.0, Z.GAP: z[Z.GAP] * 1.5, Z.LUCKY: z[Z.LUCKY] * 1.2, Z.SOLID: z[Z.SOLID] * 1.0}
    return max(score, key=lambda k: (score[k], k == Z.ILLUSION))


def build_progress(material: dict, answers: list[dict]) -> dict:
    topics_summary = {t["name"]: t for t in material["summary"].get("topics", [])}

    # --- раунди ---
    rounds: dict[int, dict] = {}
    for a in answers:
        r = rounds.setdefault(a["round_number"], {"n": a["round_number"], "right": 0, "total": 0, "illusions": 0})
        r["total"] += 1
        r["right"] += int(bool(a["is_correct"]))
        r["illusions"] += int(a["zone"] == Z.ILLUSION)
    round_list = [
        {**r, "acc": round(100 * r["right"] / r["total"])} for _, r in sorted(rounds.items()) if r["total"]
    ]

    # --- зони ---
    zone_counts = {z: 0 for z in (Z.SOLID, Z.ILLUSION, Z.GAP, Z.LUCKY)}
    for a in answers:
        if a["zone"] in zone_counts:
            zone_counts[a["zone"]] += 1

    # --- теми ---
    by_topic: dict[str, dict] = {}
    for a in answers:
        t = by_topic.setdefault(a["topic"], {
            "name": a["topic"], "zones": {z: 0 for z in zone_counts}, "right": 0, "total": 0,
            "last": None, "last_wrong": None,
        })
        if a["zone"] in t["zones"]:
            t["zones"][a["zone"]] += 1
        t["total"] += 1
        t["right"] += int(bool(a["is_correct"]))
        t["last"] = a["answered_at"]
        if not a["is_correct"]:
            t["last_wrong"] = a
    topics = []
    for t in by_topic.values():
        dom = dominant_zone(t["zones"])
        due = _parse(t["last"]) + timedelta(days=REVIEW_DAYS[dom])
        topics.append({
            "name": t["name"], "zones": t["zones"], "right": t["right"], "total": t["total"],
            "dominant": dom, "due": due.isoformat(timespec="seconds"),
            "_last_wrong": t["last_wrong"],
        })
    # спершу проблемні теми
    topics.sort(key=lambda t: -sum(WEIGHT.get(z, 0) * n for z, n in t["zones"].items()))

    # --- калібрування ---
    cal = Z.calibration(answers)
    calibration = [
        {"level": conf, "right": ok, "total": n, "acc": round(100 * ok / n) if n else None, "expected": EXPECTED[conf]}
        for conf, (ok, n) in cal.items()
    ]

    # --- що повторити ---
    review = []
    for t in topics:
        weak = {z: n for z, n in t["zones"].items() if z != Z.SOLID and n}
        if not weak:
            continue
        lw = t["_last_wrong"]
        mistake = None
        if lw:
            chosen = lw["options"][lw["chosen_index"]] if 0 <= lw["chosen_index"] < len(lw["options"]) else ""
            mistake = {
                "question": lw["text"],
                "chosen": chosen,
                "correct": lw["options"][lw["correct_index"]],
                "confident": lw["confidence"] == Z.SURE,
                "trap": lw["misconceptions"].get(str(lw["chosen_index"])),
                "explanation": lw["explanation"],
            }
        ts = topics_summary.get(t["name"])
        review.append({
            "topic": t["name"], "zones": weak, "due": t["due"],
            # найгірша зона теми: нею фарбується смужка в «Повторити»
            "dominant": next(z for z in (Z.ILLUSION, Z.GAP, Z.LUCKY) if z in weak),
            "mistake": mistake,
            "summary": ts["summary"] if ts else None,
            "facts": ts["facts"] if ts else [],
        })
    # ілюзії першими, далі прогалини, далі «вгадав»
    review.sort(key=lambda r: (-r["zones"].get(Z.ILLUSION, 0), -r["zones"].get(Z.GAP, 0), -r["zones"].get(Z.LUCKY, 0)))

    for t in topics:
        t.pop("_last_wrong", None)

    weak_topics = [t["name"] for t in topics if t["dominant"] != Z.SOLID]
    next_check = min((t["due"] for t in topics), default=None)
    return {
        "material": {
            "id": material["id"], "title": material["title"],
            "rounds": len(round_list), "answers": len(answers),
        },
        "rounds": round_list,
        "zones": zone_counts,
        "topics": topics,
        "calibration": calibration,
        "review": review,
        "weak_topics": weak_topics,
        "next_check": next_check,
    }
