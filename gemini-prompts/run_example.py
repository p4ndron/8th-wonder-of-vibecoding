"""
Перевірка промптів на прикладі (example/).

  python run_example.py          # офлайн: зібрати всі промпти, перевірити зразкові відповіді
                                 # за JSON-схемами і змістовими перевірками
  python run_example.py --live   # те саме, але відповіді генерує справжній Gemini
                                 # (pip install google-genai jsonschema; export GEMINI_API_KEY=...)
"""
import json
import sys
from pathlib import Path

import jsonschema

import prompts as P

EX = Path(__file__).parent / "example"
LIVE = "--live" in sys.argv
ok = True


def report(name, errs):
    global ok
    ok &= not errs
    print(f"[{'OK ' if not errs else 'ERR'}] {name}" + "".join(f"\n      - {e}" for e in errs))


def load(name):
    return json.loads((EX / name).read_text(encoding="utf-8"))


konspekt = (EX / "konspekt.txt").read_text(encoding="utf-8")

# 1. Аналіз
sys_, user, schema = P.build_analyze(konspekt, subject="Фізика", level="9 клас")
analysis = P.call_gemini(sys_, user, schema, "analyze") if LIVE else load("1_analysis.json")
jsonschema.validate(analysis, schema)
report("1 аналіз: схема + посилання", P.check_analysis(analysis))
report("1 аналіз: помилку «вага в кг» знайдено",
       [] if any("кілограм" in i["quote"] for i in analysis["material_issues"]) else ["не знайдено"])

# 2. Питання
fact_ids = ["t1f1", "t2f2", "t3f2", "t4f2"]
sys_, user, schema = P.build_questions(analysis, fact_ids)
qs = P.call_gemini(sys_, user, schema, "questions") if LIVE else load("2_questions.json")
jsonschema.validate(qs, schema)
for q in qs["questions"]:
    report(f"2 питання {q['fact_id']}: {q['stem'][:50]}…", P.check_question(q, analysis))

# 3. Перефразування для «ілюзії знання»
prev = next(q for q in qs["questions"] if q["fact_id"] == "t2f2")
wrong = next(o for o in prev["options"] if o["misconception_id"] == "t2m1")
sys_, user, schema = P.build_rephrase(analysis, prev, zone="illusion", chosen_option=wrong["text"],
                                      confidence="🟢 знаю", used_strategies=[])
new = P.call_gemini(sys_, user, schema, "rephrase") if LIVE else load("3_rephrase.json")
new.pop("_input", None)
jsonschema.validate(new, schema)
report("3 перефразування: питання", P.check_question(new["question"], analysis))
report("3 перефразування: нове і з тією ж пасткою", P.check_rephrase(new, prev, "illusion", "t2m1"))

# 4. Фейнман
topic = next(t for t in analysis["topics"] if t["id"] == "t3")
student_prompt = P.build_feynman_student(topic)
report("4 учень: промпт зібрано без незаповнених {полів}",
       ["лишилися фігурні дужки"] if "{" in student_prompt else [])
dialogue = []
for line in (EX / "4_feynman_dialogue.txt").read_text(encoding="utf-8").splitlines():
    if line.startswith(("STUDENT:", "USER:")):
        who, msg = line.split(":", 1)
        dialogue.append((who, msg.strip()))
sys_, user, schema = P.build_feynman_eval(topic, dialogue)
ev = P.call_gemini(sys_, user, schema, "feynman_eval") if LIVE else load("5_feynman_eval.json")
jsonschema.validate(ev, schema)
errs = []
if not any(m["misconception_id"] == "t3m1" and m["status"] == "expressed_by_user" for m in ev["misconceptions"]):
    errs.append("не впіймано, що користувач погодився «Земля тягне сильніше» (t3m1)")
if "t3f2" in ev["review_fact_ids"]:
    errs.append("t3f2 пояснено добре, але потрапив у повторення")
report("4 оцінювач: ловить ілюзію t3m1 і не карає за добре пояснене", errs)

print("\nУСЕ ГАРАЗД" if ok else "\nЄ ПОМИЛКИ")
sys.exit(0 if ok else 1)
