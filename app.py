# app.py - Aadukalam Sports Arena: Flask server (API, login, settings, quote)
# AI-assisted (Claude), checked by me - see AI_Log
import os
import re
import sqlite3
from datetime import date
from functools import wraps

from flask import Flask, g, jsonify, request, send_from_directory, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

import pricing

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# --- settings ---
DATABASE_PATH = os.environ.get("DATABASE_PATH", "arena.db")
APP_ENV = "development"
SECRET_KEY = "dev-only-secret"
# --- end settings ---

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["SECRET_KEY"] = SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Test accounts only - real hashes are written into the database by init_db()
SEED_PASSWORDS = {
    "nandhini@aadukalam.in": "Staff@2026",  # staff
    "arun@example.com": "Arun@2026",
    "divya@example.com": "Divya@2026",
    "farhan@example.com": "Farhan@2026",
}

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------- database
def get_db():
    """Open the SQLite database (rows behave like dicts, foreign keys are enforced)."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Rebuild the tables from schema.sql + seed.sql and give the seed users real hashes."""
    conn = get_db()
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    with open(os.path.join(BASE_DIR, "seed.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    for email, password in SEED_PASSWORDS.items():
        conn.execute("UPDATE users SET password_hash = ? WHERE email = ?",
                     (generate_password_hash(password), email))
    conn.commit()
    conn.close()


def db():
    """One connection per request, closed automatically at the end."""
    if "db" not in g:
        g.db = get_db()
    return g.db


@app.teardown_appcontext
def close_db(_error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


# ----------------------------------------------------------------- helpers
def err(message, status, details=None):
    body = {"error": message}
    if details is not None:
        body["details"] = details
    return jsonify(body), status


def validation_error(details):
    return err("Validation failed", 400, details)


def json_body():
    """The JSON object sent by the browser, or None if the body is not a JSON object."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def valid_date(text):
    if not isinstance(text, str) or not DATE_RE.match(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def get_active_court(court_id):
    return db().execute(
        "SELECT id, name, sport, price_per_hour FROM courts WHERE id = ? AND is_active = 1",
        (court_id,)).fetchone()


# ------------------------------------------------------------ error pages
@app.errorhandler(HTTPException)
def handle_http_error(e):
    if e.code == 404:
        return err("Not found", 404)
    if e.code == 405:
        return err("Method not allowed", 405)
    return err(e.name, e.code)


@app.errorhandler(Exception)
def handle_crash(e):
    app.logger.exception(e)
    return err("Internal server error", 500)


# --------------------------------------------------------- public routes
@app.route("/")
def home():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "env": APP_ENV})


@app.route("/api/courts")
def list_courts():
    sport = request.args.get("sport")
    sql = "SELECT id, name, sport, price_per_hour FROM courts WHERE is_active = 1"
    params = []
    if sport:
        sql += " AND LOWER(sport) = LOWER(?)"
        params.append(sport)
    rows = db().execute(sql + " ORDER BY id", params).fetchall()
    courts = [dict(r) for r in rows]
    return jsonify({"count": len(courts), "courts": courts})


@app.route("/api/courts/<int:court_id>")
def get_court(court_id):
    court = get_active_court(court_id)
    if court is None:
        return err("Court not found", 404)
    return jsonify(dict(court))


# AI-assisted (Claude), checked by me: a multi-hour booking blocks every hour it covers
@app.route("/api/courts/<int:court_id>/slots")
def court_slots(court_id):
    if get_active_court(court_id) is None:
        return err("Court not found", 404)
    play_date = request.args.get("date")
    if not valid_date(play_date):
        return validation_error({"date": "date is required as a real date, YYYY-MM-DD"})
    rows = db().execute(
        "SELECT start_hour, hours FROM bookings "
        "WHERE court_id = ? AND play_date = ? AND status = 'booked'",
        (court_id, play_date)).fetchall()
    taken = set()
    for row in rows:
        taken.update(range(row["start_hour"], row["start_hour"] + row["hours"]))
    slots = [{"hour": h, "available": h not in taken} for h in range(6, 22)]
    return jsonify({"court_id": court_id, "date": play_date, "slots": slots})


# The live host (gunicorn) imports this file, so build the database here if it is missing
if not os.path.exists(DATABASE_PATH):
    init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
