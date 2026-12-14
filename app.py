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
APP_ENV = os.environ.get("APP_ENV", "development")
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "arena.db")

# Production must never run with the well-known default secret
if APP_ENV == "production" and (not os.environ.get("SECRET_KEY") or SECRET_KEY == "dev-only-secret"):
    raise RuntimeError("SECRET_KEY must be set in production")
# --- end settings ---

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["SECRET_KEY"] = SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = APP_ENV == "production"  # cookie only over https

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


# ------------------------------------------------------------------- login
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def public_user(row):
    return {"id": row["id"], "name": row["name"], "email": row["email"], "role": row["role"]}


def login_required(view):
    """401 unless a valid user is stored in the session cookie."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        user_id = session.get("user_id")
        user = None
        if user_id is not None:
            user = db().execute("SELECT id, name, email, role FROM users WHERE id = ?",
                                (user_id,)).fetchone()
        if user is None:
            return err("Login required", 401)
        g.user = user
        return view(*args, **kwargs)
    return wrapper


def staff_required(view):
    """401 if not logged in, 403 if logged in as a customer."""
    @login_required
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user["role"] != "staff":
            return err("Staff only", 403)
        return view(*args, **kwargs)
    return wrapper


# AI-assisted (Claude), checked by me: server-side validation of every register field
@app.route("/api/auth/register", methods=["POST"])
def register():
    data = json_body()
    if data is None:
        return err("Request body must be JSON", 400)
    name, email, password = data.get("name"), data.get("email"), data.get("password")
    name = name.strip() if isinstance(name, str) else ""
    email = email.strip().lower() if isinstance(email, str) else ""
    details = {}
    if not 2 <= len(name) <= 60:
        details["name"] = "name must be 2 to 60 characters"
    if not EMAIL_RE.match(email) or len(email) > 254:
        details["email"] = "email must be a valid email address"
    if (not isinstance(password, str) or len(password) < 8
            or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password)):
        details["password"] = "password must be 8+ characters with a letter and a digit"
    if details:
        return validation_error(details)
    conn = db()
    try:
        # the role is always 'customer' - any "role" sent by the browser is ignored
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'customer')",
            (name, email, generate_password_hash(password)))
        conn.commit()
    except sqlite3.IntegrityError:
        return err("Email already registered", 409)
    session.clear()
    session["user_id"] = cur.lastrowid
    user = conn.execute("SELECT id, name, email, role FROM users WHERE id = ?",
                        (cur.lastrowid,)).fetchone()
    return jsonify({"user": public_user(user)}), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = json_body()
    if data is None:
        return err("Request body must be JSON", 400)
    email, password = data.get("email"), data.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return validation_error({"email": "email and password are required"})
    row = db().execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
    # same message and status for a wrong email and a wrong password
    if row is None or not check_password_hash(row["password_hash"], password):
        return err("Invalid email or password", 401)
    session.clear()
    session["user_id"] = row["id"]
    return jsonify({"user": public_user(row)})


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"status": "logged out"})


@app.route("/api/auth/me")
@login_required
def me():
    return jsonify({"user": public_user(g.user)})


# ---------------------------------------------------------------- bookings
BOOKING_SELECT = (
    "SELECT b.id, b.user_id, b.court_id, c.name AS court_name, b.play_date, "
    "b.start_hour, b.hours, b.amount, b.status "
    "FROM bookings b JOIN courts c ON c.id = b.court_id ")


def validate_booking(court_id, play_date, start_hour, hours):
    """Return a dict of field -> message (empty when everything is fine)."""
    details = {}
    if not is_int(court_id):
        details["court_id"] = "court_id must be a whole number"
    if not valid_date(play_date):
        details["date"] = "date must be a real date as YYYY-MM-DD"
    if not is_int(start_hour) or not 6 <= start_hour <= 21:
        details["start_hour"] = "start_hour must be a whole number from 6 to 21"
    if not is_int(hours) or not 1 <= hours <= 3:
        details["hours"] = "hours must be a whole number from 1 to 3"
    if not details:
        message = pricing.check_slot(start_hour, hours)
        if message:
            details["slot"] = message
    return details


# AI-assisted (Claude), checked by me: the amount is always calculated on the server
@app.route("/api/bookings", methods=["POST"])
@login_required
def create_booking():
    data = json_body()
    if data is None:
        return err("Request body must be JSON", 400)
    court_id, play_date = data.get("court_id"), data.get("date")
    start_hour, hours = data.get("start_hour"), data.get("hours")
    details = validate_booking(court_id, play_date, start_hour, hours)
    if details:
        return validation_error(details)
    court = get_active_court(court_id)
    if court is None:
        return err("Court not found", 404)
    amount = pricing.quote(court["price_per_hour"], play_date, start_hour, hours)["total"]
    conn = db()
    conn.execute("BEGIN IMMEDIATE")  # lock so two people cannot take the same slot
    clash = conn.execute(
        "SELECT 1 FROM bookings WHERE court_id = ? AND play_date = ? AND status = 'booked' "
        "AND start_hour < ? AND start_hour + hours > ?",
        (court_id, play_date, start_hour + hours, start_hour)).fetchone()
    if clash:
        conn.rollback()
        return err("Slot already booked", 409)
    cur = conn.execute(
        "INSERT INTO bookings (user_id, court_id, play_date, start_hour, hours, amount, status) "
        "VALUES (?, ?, ?, ?, ?, ?, 'booked')",
        (g.user["id"], court_id, play_date, start_hour, hours, amount))
    conn.commit()
    row = conn.execute(BOOKING_SELECT + "WHERE b.id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(dict(row)), 201


@app.route("/api/bookings/mine")
@login_required
def my_bookings():
    rows = db().execute(
        BOOKING_SELECT + "WHERE b.user_id = ? ORDER BY b.play_date, b.start_hour, b.id",
        (g.user["id"],)).fetchall()
    bookings = [dict(r) for r in rows]
    return jsonify({"count": len(bookings), "bookings": bookings})


@app.route("/api/bookings/<int:booking_id>/cancel", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    conn = db()
    row = conn.execute(BOOKING_SELECT + "WHERE b.id = ?", (booking_id,)).fetchone()
    if row is None:
        return err("Booking not found", 404)
    if row["user_id"] != g.user["id"] and g.user["role"] != "staff":
        return err("Not your booking", 403)
    if row["status"] == "cancelled":
        return err("Booking already cancelled", 409)
    conn.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
    conn.commit()
    row = conn.execute(BOOKING_SELECT + "WHERE b.id = ?", (booking_id,)).fetchone()
    return jsonify(dict(row))


@app.route("/api/admin/bookings")
@staff_required
def admin_bookings():
    play_date = request.args.get("date")
    if not valid_date(play_date):
        return validation_error({"date": "date is required as a real date, YYYY-MM-DD"})
    rows = db().execute(
        "SELECT b.id, b.user_id, u.name AS customer_name, b.court_id, c.name AS court_name, "
        "b.play_date, b.start_hour, b.hours, b.amount, b.status "
        "FROM bookings b JOIN courts c ON c.id = b.court_id JOIN users u ON u.id = b.user_id "
        "WHERE b.play_date = ? ORDER BY b.court_id, b.start_hour", (play_date,)).fetchall()
    bookings = [dict(r) for r in rows]
    return jsonify({"date": play_date, "count": len(bookings), "bookings": bookings})


# ------------------------------------------------------------------- quote
def int_arg(name):
    """Read an integer query-string value, or None if it is missing or not a whole number."""
    text = request.args.get(name, "")
    return int(text) if re.fullmatch(r"-?[0-9]+", text) else None


@app.route("/api/quote")
def quote_endpoint():
    court_id, start_hour, hours = int_arg("court_id"), int_arg("start_hour"), int_arg("hours")
    play_date = request.args.get("date")
    details = validate_booking(court_id, play_date, start_hour, hours)
    if details:
        return validation_error(details)
    court = get_active_court(court_id)
    if court is None:
        return err("Court not found", 404)
    result = pricing.quote(court["price_per_hour"], play_date, start_hour, hours)
    return jsonify({"court_id": court_id, "date": play_date, "start_hour": start_hour,
                    "hours": hours, "lines": result["lines"], "subtotal": result["subtotal"],
                    "gst": result["gst"], "total": result["total"]})


# The live host (gunicorn) imports this file, so build the database here if it is missing
if not os.path.exists(DATABASE_PATH):
    init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
