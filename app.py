import os
import json
import sqlite3
from datetime import datetime, date
from flask import Flask, request, jsonify, render_template, g
import anthropic

app = Flask(__name__)
DATABASE = "agenda.db"
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

# ── Database ──────────────────────────────────────────────────────────────────

def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_db(exc):
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()

def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT NOT NULL,
            descripcion TEXT,
            prioridad TEXT DEFAULT 'media',
            fecha TEXT,
            categoria TEXT DEFAULT 'otro',
            completada INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    db.commit()
    db.close()

# ── Helpers ───────────────────────────────────────────────────────────────────

def tasks_summary():
    db = get_db()
    rows = db.execute(
        "SELECT titulo, prioridad, fecha, categoria, completada FROM tasks ORDER BY completada, prioridad DESC, fecha"
    ).fetchall()
    if not rows:
        return "Ninguna tarea registrada aún."
    lines = []
    for r in rows:
        status = "✓" if r["completada"] else "○"
        fecha = f" — {r['fecha']}" if r["fecha"] else ""
        lines.append(f"{status} [{r['prioridad'].upper()}] {r['titulo']}{fecha} ({r['categoria']})")
    return "\n".join(lines)

def build_system_prompt():
    today = date.today().isoformat()
    today_str = datetime.now().strftime("%A %d de %B de %Y")
    current_tasks = tasks_summary()

    return f"""Eres un agente de agenda y gestión de tareas laborales para Javier. Hoy es {today_str} ({today}).

Tu trabajo es:
1. Detectar si el usuario está agregando una tarea/pendiente nueva
2. Responder de forma concisa y útil
3. Si detectas tareas nuevas, incluirlas al final en formato JSON

TAREAS ACTUALES EN AGENDA:
{current_tasks}

REGLAS DE EXTRACCIÓN:
- Si el mensaje describe algo que hacer (reunión, informe, revisión, llamada, email, etc.), es una tarea nueva.
- Infiere la prioridad: palabras como "urgente", "importante", "crítico", "ya" → alta; "cuando puedas", "eventualmente" → baja; resto → media.
- Infiere la categoría: reunion, informe, email, llamada, revision, otro.
- Si mencionan fecha/día, conviértela a formato YYYY-MM-DD relativo a hoy ({today}).
- Si preguntan por el estado de la agenda (qué tengo hoy, qué es urgente, resumen, etc.) NO agregues tareas, solo responde.

FORMATO DE RESPUESTA:
Texto natural breve en español + opcionalmente al final:

TASKS_JSON:[{{"titulo":"...","descripcion":"...","prioridad":"alta|media|baja","fecha":"YYYY-MM-DD o null","categoria":"reunion|informe|email|llamada|revision|otro"}}]

Máximo 2-3 oraciones de texto. Sin markdown. Sin listas largas."""


SYSTEM_PROMPT_CACHE = None

def get_system_prompt():
    return build_system_prompt()

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/tasks", methods=["GET"])
def get_tasks():
    db = get_db()
    rows = db.execute(
        "SELECT * FROM tasks ORDER BY completada, prioridad DESC, fecha NULLS LAST, created_at DESC"
    ).fetchall()
    return jsonify([dict(r) for r in rows])

@app.route("/api/tasks/<int:task_id>/toggle", methods=["POST"])
def toggle_task(task_id):
    db = get_db()
    db.execute("UPDATE tasks SET completada = 1 - completada WHERE id = ?", (task_id,))
    db.commit()
    row = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return jsonify(dict(row))

@app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    db = get_db()
    db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    db.commit()
    return jsonify({"ok": True})

@app.route("/api/chat", methods=["POST"])
def chat():
    if not ANTHROPIC_API_KEY:
        return jsonify({"error": "ANTHROPIC_API_KEY no configurada"}), 500

    data = request.json
    user_message = data.get("message", "").strip()
    if not user_message:
        return jsonify({"error": "Mensaje vacío"}), 400

    db = get_db()

    # Load last 10 turns of history
    history_rows = db.execute(
        "SELECT role, content FROM chat_history ORDER BY id DESC LIMIT 20"
    ).fetchall()
    history = [{"role": r["role"], "content": r["content"]} for r in reversed(history_rows)]
    history.append({"role": "user", "content": user_message})

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=800,
        system=get_system_prompt(),
        messages=history,
    )

    full_text = response.content[0].text
    added_tasks = []

    # Extract and save tasks if present
    import re
    match = re.search(r"TASKS_JSON:(\[.*?\])", full_text, re.DOTALL)
    if match:
        try:
            new_tasks = json.loads(match.group(1))
            for t in new_tasks:
                db.execute(
                    "INSERT INTO tasks (titulo, descripcion, prioridad, fecha, categoria) VALUES (?,?,?,?,?)",
                    (
                        t.get("titulo", "Sin título"),
                        t.get("descripcion", ""),
                        t.get("prioridad", "media"),
                        t.get("fecha"),
                        t.get("categoria", "otro"),
                    ),
                )
                added_tasks.append(t)
            db.commit()
        except Exception:
            pass

    display_text = re.sub(r"TASKS_JSON:\[.*?\]", "", full_text, flags=re.DOTALL).strip()

    # Save conversation
    db.execute("INSERT INTO chat_history (role, content) VALUES (?, ?)", ("user", user_message))
    db.execute("INSERT INTO chat_history (role, content) VALUES (?, ?)", ("assistant", full_text))
    db.commit()

    return jsonify({
        "reply": display_text,
        "added_tasks": len(added_tasks),
        "task_names": [t.get("titulo") for t in added_tasks],
    })

@app.route("/api/stats", methods=["GET"])
def stats():
    db = get_db()
    today = date.today().isoformat()
    total = db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    pending = db.execute("SELECT COUNT(*) FROM tasks WHERE completada=0").fetchone()[0]
    high = db.execute("SELECT COUNT(*) FROM tasks WHERE prioridad='alta' AND completada=0").fetchone()[0]
    done = db.execute("SELECT COUNT(*) FROM tasks WHERE completada=1").fetchone()[0]
    overdue = db.execute(
        "SELECT COUNT(*) FROM tasks WHERE completada=0 AND fecha IS NOT NULL AND fecha < ?", (today,)
    ).fetchone()[0]
    return jsonify({"total": total, "pending": pending, "high": high, "done": done, "overdue": overdue})

if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
