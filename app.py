import csv
import io
import math
import os
import secrets
import sqlite3
from datetime import datetime

from flask import (Flask, Response, g, jsonify, redirect, render_template,
                   request, session, url_for, flash, abort)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
DB_PATH = os.environ.get("DB_PATH", os.path.join(DATA_DIR, "platrerie.db"))
os.makedirs(DATA_DIR, exist_ok=True)

if os.environ.get("SECRET_KEY"):
    SECRET = os.environ["SECRET_KEY"]
else:
    secret_file = os.path.join(DATA_DIR, "secret_key")
    if os.path.exists(secret_file):
        with open(secret_file) as f:
            SECRET = f.read().strip()
    else:
        SECRET = secrets.token_hex(32)
        with open(secret_file, "w") as f:
            f.write(SECRET)

app = Flask(__name__)
app.secret_key = SECRET

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'employee',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS chantiers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    address TEXT DEFAULT '',
    lat REAL,
    lon REAL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS time_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    chantier_id INTEGER NOT NULL REFERENCES chantiers(id),
    date TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT NOT NULL,
    hours REAL NOT NULL,
    note TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS news (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript(SCHEMA)
    cur = db.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
    if cur.fetchone()[0] == 0:
        db.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
            ("Administrateur", "admin@entreprise.fr",
             generate_password_hash("admin123")),
        )
    db.commit()
    db.close()


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


@app.context_processor
def inject_user():
    return {"user": current_user()}


def login_required(view):
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    wrapper.__name__ = view.__name__
    return wrapper


def admin_required(view):
    def wrapper(*args, **kwargs):
        u = current_user()
        if not u:
            return redirect(url_for("login", next=request.path))
        if u["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    wrapper.__name__ = view.__name__
    return wrapper


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def compute_hours(start, end):
    sh, sm = map(int, start.split(":"))
    eh, em = map(int, end.split(":"))
    s = sh * 60 + sm
    e = eh * 60 + em
    if e < s:
        e += 24 * 60
    return round((e - s) / 60, 2)


def current_month():
    return datetime.now().strftime("%Y-%m")


@app.route("/")
def index():
    return redirect(url_for("home") if current_user() else url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user():
        return redirect(url_for("home"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "employee")
        if role not in ("employee", "subcontractor"):
            role = "employee"
        if not name or not email or len(password) < 6:
            flash("Nom, email et mot de passe (6 caractères min.) requis.")
            return render_template("register.html")
        db = get_db()
        if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            flash("Cet email est déjà utilisé.")
            return render_template("register.html")
        cur = db.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            (name, email, generate_password_hash(password), role),
        )
        db.commit()
        session["user_id"] = cur.lastrowid
        session.permanent = True
        return redirect(url_for("home"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("home"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        u = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if u and check_password_hash(u["password_hash"], password):
            session["user_id"] = u["id"]
            session.permanent = True
            nxt = request.args.get("next")
            return redirect(nxt if nxt and nxt.startswith("/") else url_for("home"))
        flash("Email ou mot de passe incorrect.")
    return render_template("login.html")


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/home")
@login_required
def home():
    db = get_db()
    chantiers = db.execute(
        "SELECT * FROM chantiers WHERE active = 1 ORDER BY code").fetchall()
    return render_template("home.html", chantiers=chantiers,
                           today=datetime.now().strftime("%Y-%m-%d"))


@app.route("/api/chantiers")
@login_required
def api_chantiers():
    rows = get_db().execute(
        "SELECT id, code, name, address FROM chantiers WHERE active = 1 ORDER BY code"
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/nearest")
@login_required
def api_nearest():
    try:
        lat = float(request.args.get("lat"))
        lon = float(request.args.get("lon"))
    except (TypeError, ValueError):
        return jsonify({"chantier": None, "error": "Coordonnées invalides"}), 400
    rows = get_db().execute(
        "SELECT * FROM chantiers WHERE active = 1 AND lat IS NOT NULL AND lon IS NOT NULL"
    ).fetchall()
    best = None
    best_d = None
    for r in rows:
        d = haversine_km(lat, lon, r["lat"], r["lon"])
        if best_d is None or d < best_d:
            best, best_d = r, d
    if not best:
        return jsonify({"chantier": None, "distance_km": None})
    return jsonify({"chantier": dict(best), "distance_km": round(best_d, 2)})


@app.route("/api/entries", methods=["POST"])
@login_required
def api_create_entry():
    data = request.get_json(silent=True) or request.form
    chantier_id = data.get("chantier_id")
    day = data.get("date") or datetime.now().strftime("%Y-%m-%d")
    start = data.get("start", "")
    end = data.get("end", "")
    note = data.get("note", "").strip()
    if not chantier_id or not start or not end:
        return jsonify({"error": "Chantier, heure de début et de fin requis."}), 400
    db = get_db()
    if not db.execute("SELECT 1 FROM chantiers WHERE id = ?", (chantier_id,)).fetchone():
        return jsonify({"error": "Chantier inconnu."}), 400
    try:
        datetime.strptime(day, "%Y-%m-%d")
        hours = compute_hours(start, end)
    except ValueError:
        return jsonify({"error": "Date ou heures invalides."}), 400
    if hours <= 0:
        return jsonify({"error": "La durée doit être positive."}), 400
    db.execute(
        "INSERT INTO time_entries (user_id, chantier_id, date, start, end, hours, note)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (session["user_id"], chantier_id, day, start, end, hours, note),
    )
    db.commit()
    return jsonify({"ok": True, "hours": hours})


@app.route("/my-hours")
@login_required
def my_hours():
    return render_template("my_hours.html", month=current_month())


@app.route("/api/my-entries")
@login_required
def api_my_entries():
    month = request.args.get("month") or current_month()
    rows = get_db().execute(
        "SELECT e.*, c.code AS chantier_code, c.name AS chantier_name"
        " FROM time_entries e JOIN chantiers c ON c.id = e.chantier_id"
        " WHERE e.user_id = ? AND e.date LIKE ? ORDER BY e.date, e.start",
        (session["user_id"], month + "%"),
    ).fetchall()
    total = sum(r["hours"] for r in rows)
    return jsonify({"entries": [dict(r) for r in rows], "total": total})


@app.route("/admin")
@admin_required
def admin():
    month = request.args.get("month") or current_month()
    user_id = request.args.get("user_id", "")
    db = get_db()
    users = db.execute("SELECT id, name, email, role FROM users ORDER BY name").fetchall()
    q = ("SELECT e.*, u.name AS user_name, u.email AS user_email, c.code AS chantier_code,"
         " c.name AS chantier_name FROM time_entries e"
         " JOIN users u ON u.id = e.user_id JOIN chantiers c ON c.id = e.chantier_id"
         " WHERE e.date LIKE ?")
    params = [month + "%"]
    if user_id:
        q += " AND e.user_id = ?"
        params.append(user_id)
    q += " ORDER BY u.name, e.date, e.start"
    entries = db.execute(q, params).fetchall()
    total = sum(e["hours"] for e in entries)
    return render_template("admin.html", month=month, users=users,
                           selected_user=user_id, entries=entries, total=total)


@app.route("/admin/export.csv")
@admin_required
def admin_export_csv():
    month = request.args.get("month") or current_month()
    user_id = request.args.get("user_id", "")
    db = get_db()
    q = ("SELECT e.date, u.name AS user_name, u.email, u.role, c.code AS chantier_code,"
         " c.name AS chantier_name, e.start, e.end, e.hours, e.note"
         " FROM time_entries e JOIN users u ON u.id = e.user_id"
         " JOIN chantiers c ON c.id = e.chantier_id WHERE e.date LIKE ?")
    params = [month + "%"]
    if user_id:
        q += " AND e.user_id = ?"
        params.append(user_id)
    q += " ORDER BY u.name, e.date"
    rows = db.execute(q, params).fetchall()
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["Date", "Salarié", "Email", "Statut", "Code chantier", "Chantier",
                "Début", "Fin", "Heures", "Note"])
    for r in rows:
        w.writerow([r["date"], r["user_name"], r["email"], r["role"],
                    r["chantier_code"], r["chantier_name"], r["start"], r["end"],
                    r["hours"], r["note"]])
    response = Response("\ufeff" + out.getvalue(), mimetype="text/csv")
    response.headers["Content-Disposition"] = (
        f'attachment; filename="fiche-heures-{month}.csv"')
    return response


@app.route("/admin/print")
@admin_required
def admin_print():
    month = request.args.get("month") or current_month()
    user_id = request.args.get("user_id", "")
    db = get_db()
    q = ("SELECT e.*, u.name AS user_name, c.code AS chantier_code, c.name AS chantier_name"
         " FROM time_entries e JOIN users u ON u.id = e.user_id"
         " JOIN chantiers c ON c.id = e.chantier_id WHERE e.date LIKE ?")
    params = [month + "%"]
    if user_id:
        q += " AND e.user_id = ?"
        params.append(user_id)
    q += " ORDER BY u.name, e.date, e.start"
    rows = db.execute(q, params).fetchall()
    by_user = {}
    for r in rows:
        by_user.setdefault(r["user_name"], []).append(r)
    return render_template("print.html", month=month, by_user=by_user)


@app.route("/admin/sous-traitants")
@admin_required
def admin_subcontractors():
    month = request.args.get("month", "")
    db = get_db()
    q = ("SELECT u.name AS user_name, c.code AS chantier_code, c.name AS chantier_name,"
         " COUNT(DISTINCT e.date) AS jours, SUM(e.hours) AS heures"
         " FROM time_entries e JOIN users u ON u.id = e.user_id"
         " JOIN chantiers c ON c.id = e.chantier_id WHERE u.role = 'subcontractor'")
    params = []
    if month:
        q += " AND e.date LIKE ?"
        params.append(month + "%")
    q += " GROUP BY u.id, c.id ORDER BY u.name, c.code"
    rows = db.execute(q, params).fetchall()
    return render_template("admin_st.html", rows=rows, month=month)


@app.route("/admin/chantiers", methods=["GET", "POST"])
@admin_required
def admin_chantiers():
    db = get_db()
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        name = request.form.get("name", "").strip()
        address = request.form.get("address", "").strip()
        lat = request.form.get("lat", "").strip()
        lon = request.form.get("lon", "").strip()
        if not code or not name:
            flash("Code et nom du chantier requis.")
        else:
            try:
                db.execute(
                    "INSERT INTO chantiers (code, name, address, lat, lon) VALUES (?, ?, ?, ?, ?)",
                    (code, name, address,
                     float(lat) if lat else None, float(lon) if lon else None),
                )
                db.commit()
                flash(f"Chantier {code} ajouté.")
            except sqlite3.IntegrityError:
                flash("Ce code chantier existe déjà.")
    chantiers = db.execute("SELECT * FROM chantiers ORDER BY code").fetchall()
    return render_template("admin_chantiers.html", chantiers=chantiers)


@app.route("/admin/chantiers/<int:cid>/toggle", methods=["POST"])
@admin_required
def admin_toggle_chantier(cid):
    db = get_db()
    row = db.execute("SELECT active FROM chantiers WHERE id = ?", (cid,)).fetchone()
    if row:
        db.execute("UPDATE chantiers SET active = ? WHERE id = ?",
                   (0 if row["active"] else 1, cid))
        db.commit()
    return redirect(url_for("admin_chantiers"))


@app.route("/admin/chantiers/<int:cid>/delete", methods=["POST"])
@admin_required
def admin_delete_chantier(cid):
    db = get_db()
    db.execute("DELETE FROM chantiers WHERE id = ?", (cid,))
    db.commit()
    return redirect(url_for("admin_chantiers"))


@app.route("/news")
@login_required
def news():
    rows = get_db().execute(
        "SELECT * FROM news ORDER BY created_at DESC").fetchall()
    return render_template("news.html", news=rows)


@app.route("/admin/news", methods=["GET", "POST"])
@admin_required
def admin_news():
    db = get_db()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        body = request.form.get("body", "").strip()
        if title and body:
            db.execute("INSERT INTO news (title, body) VALUES (?, ?)", (title, body))
            db.commit()
            flash("Information publiée.")
    rows = db.execute("SELECT * FROM news ORDER BY created_at DESC").fetchall()
    return render_template("admin_news.html", news=rows)


@app.route("/admin/news/<int:nid>/delete", methods=["POST"])
@admin_required
def admin_delete_news(nid):
    db = get_db()
    db.execute("DELETE FROM news WHERE id = ?", (nid,))
    db.commit()
    return redirect(url_for("admin_news"))


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
