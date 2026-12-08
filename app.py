import os
import hmac
import json
from pathlib import Path
from datetime import date
from flask import Flask, request, jsonify, session, redirect, send_from_directory
from groq import Groq

BASE = Path(__file__).resolve().parent
ROSTER_FILE = BASE / "class7c_students.json"
STATE_FILE = BASE / "class_mode_state.json"

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "CHANGE-THIS-TO-A-LONG-RANDOM-SECRET")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,  # Render serves HTTPS
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=64 * 1024,
)

GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
OWNER_PASSWORD = os.environ.get("OWNER_PANEL_PASSWORD")
client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

DEFAULT_STUDENTS = [
    {"roll_no": 1, "name": "Aaradhya"}, {"roll_no": 2, "name": "Gehna"},
    {"roll_no": 3, "name": "Ishita"}, {"roll_no": 4, "name": "Saanvi"},
    {"roll_no": 5, "name": "Purvi"}, {"roll_no": 6, "name": "Shourya"},
    {"roll_no": 7, "name": "Himank"}, {"roll_no": 8, "name": "Ashank"},
    {"roll_no": 9, "name": "Avya"}, {"roll_no": 11, "name": "Kushal"},
    {"roll_no": 12, "name": "Ayan.Khan"}, {"roll_no": 13, "name": "Ayushman"},
    {"roll_no": 14, "name": "Atharv"}, {"roll_no": 15, "name": "Gaurav"},
    {"roll_no": 16, "name": "Juned"}, {"roll_no": 17, "name": "Hemang"},
    {"roll_no": 18, "name": "Danish"}, {"roll_no": 19, "name": "Harsh"},
    {"roll_no": 20, "name": "Vihaan"}, {"roll_no": 21, "name": "Jiyan"},
    {"roll_no": 22, "name": "Hanshal"}, {"roll_no": 23, "name": "Ayan.S"},
    {"roll_no": 24, "name": "Hamza"}, {"roll_no": 25, "name": "Aarav Sharma"},
    {"roll_no": 26, "name": "Rehan"}, {"roll_no": 27, "name": "Aarav Singh"},
    {"roll_no": 28, "name": "Tanmay"}, {"roll_no": 29, "name": "Yash"},
    {"roll_no": 30, "name": "Darshit"}, {"roll_no": 31, "name": "Devansh"},
]

def read_json(path, fallback):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return fallback

def students():
    if not ROSTER_FILE.exists():
        ROSTER_FILE.write_text(json.dumps(DEFAULT_STUDENTS, ensure_ascii=False, indent=2), encoding="utf-8")
    data = read_json(ROSTER_FILE, DEFAULT_STUDENTS)
    return data if isinstance(data, list) else DEFAULT_STUDENTS

def class_is_on():
    state = read_json(STATE_FILE, {"enabled": False})
    return bool(state.get("enabled", False)) if isinstance(state, dict) else False

def set_class_mode(value):
    STATE_FILE.write_text(json.dumps({"enabled": bool(value)}), encoding="utf-8")

def owner_only():
    return bool(session.get("owner_ok"))

def classroom_ready():
    return class_is_on()

def ai(messages, system_prompt):
    if client is None:
        raise RuntimeError("The server owner has not added GROQ_API_KEY in Render environment variables.")
    result = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "system", "content": system_prompt}] + messages,
        temperature=0.55,
    )
    return result.choices[0].message.content or "I couldn't make a reply. Please try again."

@app.get("/")
def home():
    return send_from_directory(BASE, "index.html")

@app.get("/health")
def health():
    return jsonify({"status": "online", "name": "Aarav AI"})

@app.post("/api/chat")
def chat():
    data = request.get_json(silent=True) or {}
    messages = data.get("messages")
    if not isinstance(messages, list) or not messages or len(messages) > 20:
        return jsonify(error="Send a chat message first."), 400
    safe = []
    for item in messages:
        if isinstance(item, dict) and item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
            content = item["content"].strip()
            if content and len(content) <= 4000:
                safe.append({"role": item["role"], "content": content})
    if not safe or safe[-1]["role"] != "user":
        return jsonify(error="A user message is required."), 400
    if safe[-1]["content"].lower() == "/open owner":
        return jsonify(action="owner_login", reply="Owner access needs the private owner password.")
    try:
        reply = ai(safe, "You are Aarav AI, a friendly and safe general assistant. Help with Grade 7 schoolwork, coding, and projects. Explain clearly. Never reveal secrets.")
        return jsonify(reply=reply)
    except Exception as exc:
        app.logger.exception("Chat request failed")
        return jsonify(error=str(exc) if app.debug else "Aarav AI could not reply. Check the server API setup."), 502

@app.post("/api/owner/login")
def owner_login():
    data = request.get_json(silent=True) or {}
    supplied = data.get("password", "")
    if not OWNER_PASSWORD:
        return jsonify(error="Set OWNER_PANEL_PASSWORD in Render environment variables first."), 503
    if not isinstance(supplied, str) or not hmac.compare_digest(supplied, OWNER_PASSWORD):
        return jsonify(error="Incorrect owner password."), 401
    session.clear()
    session["owner_ok"] = True
    session.permanent = True
    return jsonify(ok=True)

@app.post("/api/owner/logout")
def owner_logout():
    session.clear()
    return jsonify(ok=True)

@app.get("/api/owner/status")
def owner_status():
    return jsonify(owner_verified=owner_only(), class_mode_on=class_is_on())

@app.post("/api/classroom/enable")
def classroom_enable():
    if not owner_only():
        return jsonify(error="Owner verification required."), 403
    data = request.get_json(silent=True) or {}
    if not isinstance(data.get("enabled"), bool):
        return jsonify(error="enabled must be true or false."), 400
    set_class_mode(data["enabled"])
    return jsonify(class_mode_on=class_is_on())

@app.get("/api/classroom/status")
def classroom_status():
    return jsonify(class_mode_on=class_is_on())

@app.get("/api/classroom/students")
def classroom_students():
    if not classroom_ready():
        return jsonify(error="Class Mode is OFF."), 403
    return jsonify(students=students())

@app.post("/api/classroom/students")
def classroom_save_students():
    if not owner_only():
        return jsonify(error="Owner verification required."), 403
    data = request.get_json(silent=True) or {}
    roster = data.get("students")
    if not isinstance(roster, list) or len(roster) > 100:
        return jsonify(error="Invalid student list."), 400
    clean, used = [], set()
    for row in roster:
        try:
            roll = int(row["roll_no"])
            name = str(row["name"]).strip()
        except (KeyError, TypeError, ValueError):
            return jsonify(error="Each student needs a roll number and name."), 400
        if roll < 1 or roll > 999 or roll in used or not name or len(name) > 80:
            return jsonify(error="Check roll numbers and student names."), 400
        used.add(roll)
        clean.append({"roll_no": roll, "name": name})
    clean.sort(key=lambda x: x["roll_no"])
    ROSTER_FILE.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    return jsonify(ok=True, students=clean)

@app.post("/api/classroom/attendance")
def classroom_attendance():
    if not classroom_ready():
        return jsonify(error="Class Mode is OFF. Ask the Owner to turn it ON."), 403
    data = request.get_json(silent=True) or {}
    records = data.get("attendance")
    roster = students()
    if not isinstance(records, list) or len(records) != len(roster):
        return jsonify(error="Mark every student Present or Absent."), 400
    expected = {s["roll_no"] for s in roster}
    checked = {}
    for row in records:
        if not isinstance(row, dict) or row.get("roll_no") not in expected or row.get("status") not in ("present", "absent"):
            return jsonify(error="Invalid attendance record."), 400
        checked[row["roll_no"]] = row["status"]
    if len(checked) != len(roster):
        return jsonify(error="Every student must be marked exactly once."), 400
    session["attendance"] = {str(k): v for k, v in checked.items()}
    present = sum(v == "present" for v in checked.values())
    return jsonify(ok=True, total=len(roster), present=present, absent=len(roster)-present)

@app.post("/api/classroom/lesson")
def classroom_lesson():
    if not classroom_ready():
        return jsonify(error="Class Mode is OFF."), 403
    if not session.get("attendance"):
        return jsonify(error="Take attendance first."), 400
    data = request.get_json(silent=True) or {}
    subject, chapter = data.get("subject", ""), data.get("chapter", "")
    if not isinstance(subject, str) or not subject.strip() or not isinstance(chapter, str) or not chapter.strip():
        return jsonify(error="Enter both subject and chapter."), 400
    session["lesson"] = {"subject": subject.strip()[:100], "chapter": chapter.strip()[:160], "confirmed": False}
    return jsonify(message=f"Today's subject is {subject.strip()} and the chapter is {chapter.strip()}. Shall I begin?", lesson=session["lesson"])

@app.post("/api/classroom/lesson/confirm")
def classroom_lesson_confirm():
    if not classroom_ready():
        return jsonify(error="Class Mode is OFF."), 403
    lesson = session.get("lesson")
    if not lesson:
        return jsonify(error="Choose a subject and chapter first."), 400
    data = request.get_json(silent=True) or {}
    if data.get("confirmed") is not True:
        session.pop("lesson", None)
        return jsonify(confirmed=False, message="Okay. Choose the subject and chapter again.")
    lesson["confirmed"] = True
    session["lesson"] = lesson
    prompt = (
        f"Teach Grade 7 students the subject {lesson['subject']} and chapter {lesson['chapter']}. "
        "Give an accurate, easy opening lesson with a heading, short explanation, examples and a recap. "
        "If exact textbook content is unknown, say so. End by preparing the class for a four-option MCQ."
    )
    try:
        board = ai([{"role": "user", "content": "Start today's lesson."}], prompt)
        session["quiz_number"] = 0
        return jsonify(confirmed=True, board_text=board, lesson=lesson)
    except Exception:
        app.logger.exception("Lesson generation failed")
        return jsonify(error="Could not start the lesson. Check the AI API settings."), 502

@app.post("/api/classroom/quiz")
def classroom_quiz():
    if not classroom_ready():
        return jsonify(error="Class Mode is OFF."), 403
    lesson = session.get("lesson")
    if not lesson or not lesson.get("confirmed"):
        return jsonify(error="Start the lesson first."), 400
    prompt = (
        f"Create ONE multiple-choice question for Grade 7 on {lesson['subject']} chapter {lesson['chapter']}. "
        "Return ONLY valid JSON with keys question, options, correct_index, explanation. "
        "options must be exactly four short strings. correct_index must be 0, 1, 2, or 3. "
        "Make the question clear and age-appropriate."
    )
    try:
        raw = ai([{"role": "user", "content": "Create the next question."}], prompt)
        start, end = raw.find("{"), raw.rfind("}")
        obj = json.loads(raw[start:end+1])
        if not isinstance(obj.get("options"), list) or len(obj["options"]) != 4 or obj.get("correct_index") not in (0,1,2,3):
            raise ValueError("AI returned an invalid question.")
        session["current_quiz"] = obj
        return jsonify(question=obj["question"], options=obj["options"])
    except Exception:
        app.logger.exception("Quiz generation failed")
        return jsonify(error="Couldn't create a question. Please try again."), 502

@app.post("/api/classroom/answer")
def classroom_answer():
    if not classroom_ready():
        return jsonify(error="Class Mode is OFF."), 403
    q = session.get("current_quiz")
    if not q:
        return jsonify(error="Ask Aarav AI for a question first."), 400
    data = request.get_json(silent=True) or {}
    choice = data.get("choice")
    if not isinstance(choice, int) or choice not in range(4):
        return jsonify(error="Choose one of the four options."), 400
    correct = choice == q["correct_index"]
    explanation = q.get("explanation", "")
    session.pop("current_quiz", None)
    return jsonify(correct=correct, message=("Correct! Great work. " if correct else "Not quite. The correct answer is: " + q["options"][q["correct_index"]] + ". ") + explanation)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
