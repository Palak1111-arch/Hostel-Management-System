from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from pathlib import Path

app = Flask(__name__)
app.secret_key = "change-this-secret-key-before-deployment"
DB_PATH = Path(__file__).with_name("hostel.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_number TEXT UNIQUE NOT NULL,
            capacity INTEGER NOT NULL CHECK(capacity > 0)
        );
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            course TEXT,
            room_id INTEGER,
            total_fee REAL NOT NULL DEFAULT 0,
            paid_fee REAL NOT NULL DEFAULT 0,
            FOREIGN KEY(room_id) REFERENCES rooms(id) ON DELETE SET NULL
        );
        """)
        admin = db.execute("SELECT id FROM admins WHERE username = ?", ("admin",)).fetchone()
        if not admin:
            db.execute(
                "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
                ("admin", generate_password_hash("admin123"))
            )
        if db.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0:
            db.executemany(
                "INSERT INTO rooms (room_number, capacity) VALUES (?, ?)",
                [("101", 2), ("102", 3), ("103", 2), ("104", 3)]
            )

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "admin_id" not in session:
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

@app.route("/", methods=["GET", "POST"])
def login():
    if "admin_id" in session:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with get_db() as db:
            admin = db.execute("SELECT * FROM admins WHERE username = ?", (username,)).fetchone()
        if admin and check_password_hash(admin["password_hash"], password):
            session.clear()
            session["admin_id"] = admin["id"]
            session["username"] = admin["username"]
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    with get_db() as db:
        total_students = db.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        total_rooms = db.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
        total_capacity = db.execute("SELECT COALESCE(SUM(capacity), 0) FROM rooms").fetchone()[0]
        pending = db.execute("SELECT COALESCE(SUM(total_fee - paid_fee), 0) FROM students").fetchone()[0]
        recent = db.execute("""
            SELECT s.*, r.room_number FROM students s
            LEFT JOIN rooms r ON s.room_id = r.id
            ORDER BY s.id DESC LIMIT 5
        """).fetchall()
    occupied_beds = total_students
    available_beds = max(total_capacity - occupied_beds, 0)
    return render_template("dashboard.html", total_students=total_students,
        total_rooms=total_rooms, available_beds=available_beds,
        pending=pending, recent=recent)

@app.route("/students")
@login_required
def students():
    search = request.args.get("q", "").strip()
    with get_db() as db:
        rows = db.execute("""
            SELECT s.*, r.room_number FROM students s
            LEFT JOIN rooms r ON s.room_id = r.id
            WHERE s.name LIKE ? OR s.email LIKE ? OR s.phone LIKE ?
            ORDER BY s.name
        """, (f"%{search}%", f"%{search}%", f"%{search}%")).fetchall()
    return render_template("students.html", students=rows, search=search)

@app.route("/students/add", methods=["GET", "POST"])
@login_required
def add_student():
    with get_db() as db:
        rooms = db.execute("SELECT * FROM rooms ORDER BY room_number").fetchall()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        course = request.form.get("course", "").strip()
        room_id = request.form.get("room_id") or None
        total_fee = request.form.get("total_fee", "0")
        if not name:
            flash("Student name is required.", "error")
            return render_template("student_form.html", student=None, rooms=rooms)
        try:
            total_fee = max(float(total_fee), 0)
            with get_db() as db:
                if room_id:
                    room = db.execute("SELECT capacity FROM rooms WHERE id = ?", (room_id,)).fetchone()
                    count = db.execute("SELECT COUNT(*) FROM students WHERE room_id = ?", (room_id,)).fetchone()[0]
                    if not room or count >= room["capacity"]:
                        flash("That room is full. Please choose another room.", "error")
                        return render_template("student_form.html", student=None, rooms=rooms)
                db.execute("""INSERT INTO students
                    (name, email, phone, course, room_id, total_fee, paid_fee)
                    VALUES (?, ?, ?, ?, ?, ?, 0)""",
                    (name, email, phone, course, room_id, total_fee))
            flash("Student added successfully.", "success")
            return redirect(url_for("students"))
        except ValueError:
            flash("Please enter a valid fee amount.", "error")
    return render_template("student_form.html", student=None, rooms=rooms)

@app.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
@login_required
def edit_student(student_id):
    with get_db() as db:
        student = db.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        rooms = db.execute("SELECT * FROM rooms ORDER BY room_number").fetchall()
    if not student:
        flash("Student not found.", "error")
        return redirect(url_for("students"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        room_id = request.form.get("room_id") or None
        try:
            total_fee = max(float(request.form.get("total_fee", "0")), 0)
            paid_fee = student["paid_fee"]
            if total_fee < paid_fee:
                flash("Total fee cannot be less than the amount already paid.", "error")
                return render_template("student_form.html", student=student, rooms=rooms)
            with get_db() as db:
                if room_id:
                    room = db.execute("SELECT capacity FROM rooms WHERE id = ?", (room_id,)).fetchone()
                    count = db.execute("SELECT COUNT(*) FROM students WHERE room_id = ? AND id != ?",
                                       (room_id, student_id)).fetchone()[0]
                    if not room or count >= room["capacity"]:
                        flash("That room is full. Please choose another room.", "error")
                        return render_template("student_form.html", student=student, rooms=rooms)
                db.execute("""UPDATE students SET name=?, email=?, phone=?, course=?,
                    room_id=?, total_fee=? WHERE id=?""",
                    (name, request.form.get("email", "").strip(),
                     request.form.get("phone", "").strip(),
                     request.form.get("course", "").strip(), room_id,
                     total_fee, student_id))
            flash("Student details updated.", "success")
            return redirect(url_for("students"))
        except ValueError:
            flash("Please enter a valid fee amount.", "error")
    return render_template("student_form.html", student=student, rooms=rooms)

@app.route("/students/<int:student_id>/delete", methods=["POST"])
@login_required
def delete_student(student_id):
    with get_db() as db:
        db.execute("DELETE FROM students WHERE id = ?", (student_id,))
    flash("Student record deleted.", "success")
    return redirect(url_for("students"))

@app.route("/rooms", methods=["GET", "POST"])
@login_required
def rooms():
    if request.method == "POST":
        room_number = request.form.get("room_number", "").strip()
        try:
            capacity = int(request.form.get("capacity", "0"))
            if not room_number or capacity <= 0:
                raise ValueError
            with get_db() as db:
                db.execute("INSERT INTO rooms (room_number, capacity) VALUES (?, ?)",
                           (room_number, capacity))
            flash("Room added successfully.", "success")
            return redirect(url_for("rooms"))
        except ValueError:
            flash("Enter a room number and a capacity greater than zero.", "error")
        except sqlite3.IntegrityError:
            flash("That room number already exists.", "error")
    with get_db() as db:
        rows = db.execute("""
            SELECT r.*, COUNT(s.id) AS occupied
            FROM rooms r LEFT JOIN students s ON s.room_id = r.id
            GROUP BY r.id ORDER BY r.room_number
        """).fetchall()
    return render_template("rooms.html", rooms=rows)

@app.route("/rooms/<int:room_id>/delete", methods=["POST"])
@login_required
def delete_room(room_id):
    with get_db() as db:
        db.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
    flash("Room deleted. Students assigned to it are now unassigned.", "success")
    return redirect(url_for("rooms"))

@app.route("/fees", methods=["GET", "POST"])
@login_required
def fees():
    if request.method == "POST":
        student_id = request.form.get("student_id")
        try:
            amount = float(request.form.get("amount", "0"))
            if amount <= 0:
                raise ValueError
            with get_db() as db:
                student = db.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
                if not student:
                    flash("Student not found.", "error")
                elif student["paid_fee"] + amount > student["total_fee"]:
                    flash("Payment exceeds the student's remaining balance.", "error")
                else:
                    db.execute("UPDATE students SET paid_fee = paid_fee + ? WHERE id = ?",
                               (amount, student_id))
                    flash("Payment recorded successfully.", "success")
                    return redirect(url_for("fees"))
        except ValueError:
            flash("Enter a valid payment amount.", "error")
    with get_db() as db:
        rows = db.execute("""
            SELECT s.*, r.room_number FROM students s
            LEFT JOIN rooms r ON r.id = s.room_id ORDER BY s.name
        """).fetchall()
    return render_template("fees.html", students=rows)

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
