import os
import re
import secrets
from contextlib import contextmanager
from datetime import date
from functools import wraps
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename


ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
UPLOAD_FOLDER = Path(os.environ.get("UPLOAD_FOLDER", ROOT / "instance" / "uploads"))
ALLOWED_RESUME_EXTENSIONS = {"pdf", "doc", "docx"}
MAX_RESUME_BYTES = 5 * 1024 * 1024

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "change-this-secret-before-deployment"),
    MAX_CONTENT_LENGTH=MAX_RESUME_BYTES + 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)
CSRFProtect(app)
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)


@contextmanager
def db_cursor(dictionary=True):
    connection = mysql.connector.connect(
        host=os.environ.get("MYSQL_HOST", "127.0.0.1"),
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        user=os.environ.get("MYSQL_USER", "root"),
        password=os.environ.get("MYSQL_PASSWORD", ""),
        database=os.environ.get("MYSQL_DATABASE", "student_placement_portal"),
        charset="utf8mb4",
    )
    cursor = connection.cursor(dictionary=dictionary)
    try:
        yield connection, cursor
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def current_user():
    return session.get("user")


@app.context_processor
def inject_user():
    return {"current_user": current_user(), "today": date.today()}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user()["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def student_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user()["role"] != "student":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def valid_email(value):
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value or ""))


def get_student_profile(user_id):
    with db_cursor() as (_, cursor):
        cursor.execute("SELECT * FROM students WHERE user_id = %s", (user_id,))
        return cursor.fetchone()


def load_job_form():
    title = request.form.get("title", "").strip()
    company_name = request.form.get("company_name", "").strip()
    location = request.form.get("location", "").strip()
    employment_type = request.form.get("employment_type", "Full-time").strip()
    description = request.form.get("description", "").strip()
    skills = request.form.get("skills", "").strip()
    deadline_raw = request.form.get("deadline", "").strip()
    cgpa_raw = request.form.get("eligibility_cgpa", "").strip()

    if not all((title, company_name, location, description, deadline_raw, cgpa_raw)):
        raise ValueError("Complete all required job fields.")
    if len(title) > 120 or len(company_name) > 120 or len(location) > 120:
        raise ValueError("Title, company and location must be 120 characters or fewer.")
    if employment_type not in {"Full-time", "Internship", "Contract"}:
        raise ValueError("Choose a valid employment type.")
    try:
        minimum_cgpa = float(cgpa_raw)
        deadline = date.fromisoformat(deadline_raw)
    except ValueError as exc:
        raise ValueError("Enter a valid minimum CGPA and application deadline.") from exc
    if not 0 <= minimum_cgpa <= 10:
        raise ValueError("Minimum CGPA must be between 0 and 10.")
    if deadline < date.today():
        raise ValueError("Application deadline cannot be in the past.")
    if len(description) > 8000 or len(skills) > 500:
        raise ValueError("Description or skills list is too long.")
    return {
        "title": title,
        "company_name": company_name,
        "location": location,
        "employment_type": employment_type,
        "description": description,
        "skills": skills,
        "deadline": deadline,
        "minimum_cgpa": minimum_cgpa,
    }


def save_job(data, posted_by, job_id=None):
    with db_cursor() as (_, cursor):
        cursor.execute(
            "INSERT INTO companies (name) VALUES (%s) "
            "ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)",
            (data["company_name"],),
        )
        company_id = cursor.lastrowid
        if job_id:
            cursor.execute(
                """UPDATE jobs SET company_id=%s, title=%s, location=%s,
                   employment_type=%s, description=%s, skills=%s,
                   eligibility_cgpa=%s, deadline=%s
                   WHERE id=%s""",
                (
                    company_id, data["title"], data["location"],
                    data["employment_type"], data["description"], data["skills"],
                    data["minimum_cgpa"], data["deadline"], job_id,
                ),
            )
        else:
            cursor.execute(
                """INSERT INTO jobs
                   (company_id, title, location, employment_type, description,
                    skills, eligibility_cgpa, deadline, posted_by)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    company_id, data["title"], data["location"],
                    data["employment_type"], data["description"], data["skills"],
                    data["minimum_cgpa"], data["deadline"], posted_by,
                ),
            )


@app.route("/")
def home():
    if current_user():
        return redirect(url_for("dashboard"))
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT j.id, j.title, j.location, j.employment_type,
                      j.eligibility_cgpa, j.deadline, c.name AS company_name
               FROM jobs j JOIN companies c ON c.id=j.company_id
               WHERE j.deadline >= CURDATE()
               ORDER BY j.created_at DESC LIMIT 6"""
        )
        jobs = cursor.fetchall()
    return render_template("home.html", jobs=jobs)


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user():
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        student_number = request.form.get("student_number", "").strip()
        department = request.form.get("department", "").strip()
        graduation_year = request.form.get("graduation_year", "").strip()
        if not name or len(name) > 120 or not valid_email(email):
            flash("Enter a valid name and email address.", "danger")
        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
        elif not student_number or len(student_number) > 50 or not department or len(department) > 120:
            flash("Enter your student ID and department.", "danger")
        else:
            try:
                year = int(graduation_year)
                if not 2000 <= year <= 2100:
                    raise ValueError
                with db_cursor() as (_, cursor):
                    cursor.execute(
                        """INSERT INTO users (full_name, email, password_hash, role)
                           VALUES (%s,%s,%s,'student')""",
                        (name, email, generate_password_hash(password)),
                    )
                    user_id = cursor.lastrowid
                    cursor.execute(
                        """INSERT INTO students
                           (user_id, student_number, department, graduation_year)
                           VALUES (%s,%s,%s,%s)""",
                        (user_id, student_number, department, year),
                    )
                flash("Your account is ready. Sign in to complete your profile.", "success")
                return redirect(url_for("login"))
            except ValueError:
                flash("Graduation year must be between 2000 and 2100.", "danger")
            except mysql.connector.IntegrityError:
                flash("That email address or student ID is already registered.", "danger")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with db_cursor() as (_, cursor):
            cursor.execute(
                "SELECT id, full_name, email, password_hash, role, is_active "
                "FROM users WHERE email=%s",
                (email,),
            )
            user = cursor.fetchone()
        if user and user["is_active"] and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user"] = {
                "id": user["id"],
                "name": user["full_name"],
                "email": user["email"],
                "role": user["role"],
            }
            destination = request.args.get("next", "")
            if not destination.startswith("/") or destination.startswith("//"):
                destination = url_for("dashboard")
            return redirect(destination)
        flash("Email or password is incorrect, or this account is inactive.", "danger")
    return render_template("login.html")


@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("home"))


@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    if user["role"] == "admin":
        with db_cursor() as (_, cursor):
            cursor.execute("SELECT COUNT(*) AS count FROM students")
            student_count = cursor.fetchone()["count"]
            cursor.execute("SELECT COUNT(*) AS count FROM jobs")
            job_count = cursor.fetchone()["count"]
            cursor.execute("SELECT COUNT(*) AS count FROM applications")
            application_count = cursor.fetchone()["count"]
            cursor.execute("SELECT status, COUNT(*) AS count FROM applications GROUP BY status")
            status_rows = cursor.fetchall()
            cursor.execute(
                """SELECT j.title, c.name AS company_name, COUNT(a.id) AS applicants
                   FROM jobs j JOIN companies c ON c.id=j.company_id
                   LEFT JOIN applications a ON a.job_id=j.id
                   GROUP BY j.id, j.title, c.name, j.created_at
                   ORDER BY applicants DESC, j.created_at DESC LIMIT 5"""
            )
            popular_jobs = cursor.fetchall()
            cursor.execute(
                """SELECT a.id, a.status, a.applied_at, u.full_name,
                          j.title, c.name AS company_name
                   FROM applications a JOIN users u ON u.id=a.student_id
                   JOIN jobs j ON j.id=a.job_id JOIN companies c ON c.id=j.company_id
                   ORDER BY a.applied_at DESC LIMIT 6"""
            )
            recent = cursor.fetchall()
        status_map = {row["status"]: row["count"] for row in status_rows}
        chart = {
            "labels": ["Pending", "Selected", "Rejected"],
            "values": [status_map.get(key, 0) for key in ("Pending", "Selected", "Rejected")],
        }
        return render_template(
            "admin_dashboard.html",
            student_count=student_count,
            job_count=job_count,
            application_count=application_count,
            selected_count=status_map.get("Selected", 0),
            chart=chart,
            popular_jobs=popular_jobs,
            recent=recent,
        )

    profile = get_student_profile(user["id"])
    with db_cursor() as (_, cursor):
        cursor.execute(
            "SELECT status, COUNT(*) AS count FROM applications WHERE student_id=%s GROUP BY status",
            (user["id"],),
        )
        status_rows = cursor.fetchall()
        cursor.execute(
            """SELECT a.status, a.applied_at, j.title, j.id AS job_id,
                      c.name AS company_name
               FROM applications a JOIN jobs j ON j.id=a.job_id
               JOIN companies c ON c.id=j.company_id
               WHERE a.student_id=%s ORDER BY a.applied_at DESC LIMIT 5""",
            (user["id"],),
        )
        recent = cursor.fetchall()
        cursor.execute(
            """SELECT j.id, j.title, c.name AS company_name, j.location,
                      j.eligibility_cgpa, j.deadline
               FROM jobs j JOIN companies c ON c.id=j.company_id
               WHERE j.deadline >= CURDATE()
               ORDER BY j.created_at DESC LIMIT 4"""
        )
        latest_jobs = cursor.fetchall()
    status_map = {row["status"]: row["count"] for row in status_rows}
    return render_template(
        "student_dashboard.html",
        profile=profile,
        applied_count=sum(status_map.values()),
        selected_count=status_map.get("Selected", 0),
        pending_count=status_map.get("Pending", 0),
        recent=recent,
        latest_jobs=latest_jobs,
    )


@app.route("/jobs")
@login_required
def jobs():
    query = request.args.get("q", "").strip()[:100]
    job_type = request.args.get("type", "").strip()
    eligible_only = request.args.get("eligible") == "1"
    parameters = []
    conditions = ["j.deadline >= CURDATE()"]
    if query:
        conditions.append("(j.title LIKE %s OR c.name LIKE %s OR j.location LIKE %s)")
        term = "%" + query + "%"
        parameters.extend((term, term, term))
    if job_type in {"Full-time", "Internship", "Contract"}:
        conditions.append("j.employment_type=%s")
        parameters.append(job_type)
    profile = get_student_profile(current_user()["id"]) if current_user()["role"] == "student" else None
    if eligible_only and profile:
        conditions.append("j.eligibility_cgpa <= %s")
        parameters.append(profile["cgpa"] or 0)
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT j.*, c.name AS company_name,
                      (SELECT COUNT(*) FROM applications a WHERE a.job_id=j.id) AS applicant_count,
                      (SELECT a.status FROM applications a
                       WHERE a.job_id=j.id AND a.student_id=%s) AS application_status
               FROM jobs j JOIN companies c ON c.id=j.company_id
               WHERE """
            + " AND ".join(conditions)
            + " ORDER BY j.deadline ASC, j.created_at DESC",
            [current_user()["id"]] + parameters,
        )
        job_rows = cursor.fetchall()
    return render_template(
        "jobs.html", jobs=job_rows, query=query, job_type=job_type,
        eligible_only=eligible_only, profile=profile,
    )


@app.post("/jobs/<int:job_id>/apply")
@student_required
def apply_job(job_id):
    profile = get_student_profile(current_user()["id"])
    if not profile:
        abort(404)
    try:
        with db_cursor() as (_, cursor):
            cursor.execute(
                "SELECT eligibility_cgpa, deadline FROM jobs WHERE id=%s",
                (job_id,),
            )
            job = cursor.fetchone()
            if not job:
                abort(404)
            if job["deadline"] < date.today():
                flash("Applications for this job have closed.", "warning")
            elif profile["cgpa"] is None or profile["cgpa"] < job["eligibility_cgpa"]:
                flash("Update your CGPA and meet the eligibility requirement before applying.", "warning")
            else:
                cursor.execute(
                    "INSERT INTO applications (student_id, job_id) VALUES (%s,%s)",
                    (current_user()["id"], job_id),
                )
                flash("Application submitted successfully.", "success")
    except mysql.connector.IntegrityError:
        flash("You have already applied for this job.", "info")
    return redirect(url_for("jobs"))


@app.route("/applications")
@login_required
def applications():
    user = current_user()
    if user["role"] == "admin":
        return redirect(url_for("admin_applications"))
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT a.id, a.status, a.applied_at, j.title, j.id AS job_id,
                      c.name AS company_name, j.location
               FROM applications a JOIN jobs j ON j.id=a.job_id
               JOIN companies c ON c.id=j.company_id
               WHERE a.student_id=%s ORDER BY a.applied_at DESC""",
            (user["id"],),
        )
        rows = cursor.fetchall()
    return render_template("applications.html", applications=rows)


@app.route("/profile", methods=["GET", "POST"])
@student_required
def profile():
    user = current_user()
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        department = request.form.get("department", "").strip()
        student_number = request.form.get("student_number", "").strip()
        graduation_year_raw = request.form.get("graduation_year", "").strip()
        cgpa_raw = request.form.get("cgpa", "").strip()
        skills = request.form.get("skills", "").strip()
        try:
            year = int(graduation_year_raw)
            cgpa = float(cgpa_raw) if cgpa_raw else None
            if (
                not full_name or len(full_name) > 120 or not department
                or len(department) > 120 or not student_number or len(student_number) > 50
            ):
                raise ValueError("Complete the required profile fields.")
            if not 2000 <= year <= 2100:
                raise ValueError("Graduation year must be between 2000 and 2100.")
            if cgpa is not None and not 0 <= cgpa <= 10:
                raise ValueError("CGPA must be between 0 and 10.")
            if len(skills) > 1000:
                raise ValueError("Skills must be 1000 characters or fewer.")
        except ValueError as exc:
            flash(str(exc) or "Enter valid academic details.", "danger")
            return redirect(url_for("profile"))

        upload = request.files.get("resume")
        resume_filename = None
        if upload and upload.filename:
            safe_name = secure_filename(upload.filename)
            extension = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
            if extension not in ALLOWED_RESUME_EXTENSIONS:
                flash("Resume must be a PDF, DOC or DOCX file.", "danger")
                return redirect(url_for("profile"))
            upload.stream.seek(0, os.SEEK_END)
            if upload.stream.tell() > MAX_RESUME_BYTES:
                flash("Resume must be 5 MB or smaller.", "danger")
                return redirect(url_for("profile"))
            upload.stream.seek(0)
            resume_filename = secrets.token_hex(16) + "." + extension
            upload.save(UPLOAD_FOLDER / resume_filename)

        try:
            with db_cursor() as (_, cursor):
                cursor.execute(
                    "UPDATE users SET full_name=%s WHERE id=%s",
                    (full_name, user["id"]),
                )
                if resume_filename:
                    cursor.execute(
                        """UPDATE students SET department=%s, student_number=%s,
                           graduation_year=%s, cgpa=%s, skills=%s, resume_filename=%s
                           WHERE user_id=%s""",
                        (department, student_number, year, cgpa, skills, resume_filename, user["id"]),
                    )
                else:
                    cursor.execute(
                        """UPDATE students SET department=%s, student_number=%s,
                           graduation_year=%s, cgpa=%s, skills=%s WHERE user_id=%s""",
                        (department, student_number, year, cgpa, skills, user["id"]),
                    )
            session["user"]["name"] = full_name
            flash("Profile updated.", "success")
        except mysql.connector.IntegrityError:
            if resume_filename:
                (UPLOAD_FOLDER / resume_filename).unlink(missing_ok=True)
            flash("That student ID is already in use.", "danger")
        return redirect(url_for("profile"))
    return render_template("profile.html", profile=get_student_profile(user["id"]))


@app.get("/resume/<int:student_id>")
@login_required
def download_resume(student_id):
    user = current_user()
    if user["role"] != "admin" and user["id"] != student_id:
        abort(403)
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT s.resume_filename, u.full_name FROM students s
               JOIN users u ON u.id=s.user_id WHERE s.user_id=%s""",
            (student_id,),
        )
        row = cursor.fetchone()
    if not row or not row["resume_filename"]:
        abort(404)
    path = UPLOAD_FOLDER / row["resume_filename"]
    if not path.is_file():
        abort(404)
    download_name = secure_filename(row["full_name"] + "_resume" + path.suffix)
    return send_file(path, as_attachment=True, download_name=download_name)


@app.route("/admin/jobs")
@admin_required
def admin_jobs():
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT j.*, c.name AS company_name,
                      (SELECT COUNT(*) FROM applications a WHERE a.job_id=j.id) AS applicant_count
               FROM jobs j JOIN companies c ON c.id=j.company_id
               ORDER BY j.created_at DESC"""
        )
        rows = cursor.fetchall()
    return render_template("admin_jobs.html", jobs=rows)


@app.route("/admin/jobs/new", methods=["GET", "POST"])
@admin_required
def new_job():
    if request.method == "POST":
        try:
            save_job(load_job_form(), current_user()["id"])
            flash("Job listing created.", "success")
            return redirect(url_for("admin_jobs"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("job_form.html", job=None)


@app.route("/admin/jobs/<int:job_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_job(job_id):
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT j.*, c.name AS company_name FROM jobs j
               JOIN companies c ON c.id=j.company_id WHERE j.id=%s""",
            (job_id,),
        )
        job = cursor.fetchone()
    if not job:
        abort(404)
    if request.method == "POST":
        try:
            save_job(load_job_form(), current_user()["id"], job_id)
            flash("Job listing updated.", "success")
            return redirect(url_for("admin_jobs"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("job_form.html", job=job)


@app.post("/admin/jobs/<int:job_id>/delete")
@admin_required
def delete_job(job_id):
    with db_cursor() as (_, cursor):
        cursor.execute("DELETE FROM jobs WHERE id=%s", (job_id,))
        deleted = cursor.rowcount
    flash("Job listing deleted." if deleted else "Job listing not found.", "success" if deleted else "warning")
    return redirect(url_for("admin_jobs"))


@app.route("/admin/students")
@admin_required
def admin_students():
    query = request.args.get("q", "").strip()[:100]
    sql = """SELECT u.id, u.full_name, u.email, u.is_active, s.student_number,
                    s.department, s.graduation_year, s.cgpa, s.skills, s.resume_filename,
                    (SELECT COUNT(*) FROM applications a WHERE a.student_id=u.id) AS applications
             FROM users u JOIN students s ON s.user_id=u.id"""
    params = []
    if query:
        sql += " WHERE u.full_name LIKE %s OR u.email LIKE %s OR s.student_number LIKE %s"
        term = "%" + query + "%"
        params = [term, term, term]
    sql += " ORDER BY u.full_name"
    with db_cursor() as (_, cursor):
        cursor.execute(sql, params)
        rows = cursor.fetchall()
    return render_template("admin_students.html", students=rows, query=query)


@app.post("/admin/students/<int:student_id>/toggle")
@admin_required
def toggle_student(student_id):
    with db_cursor() as (_, cursor):
        cursor.execute(
            """UPDATE users SET is_active=NOT is_active
               WHERE id=%s AND role='student'""",
            (student_id,),
        )
        changed = cursor.rowcount
    flash("Student account updated." if changed else "Student not found.", "success" if changed else "warning")
    return redirect(url_for("admin_students"))


@app.route("/admin/applications")
@admin_required
def admin_applications():
    status = request.args.get("status", "")
    query = request.args.get("q", "").strip()[:100]
    conditions = []
    params = []
    if status in {"Pending", "Selected", "Rejected"}:
        conditions.append("a.status=%s")
        params.append(status)
    if query:
        conditions.append("(u.full_name LIKE %s OR c.name LIKE %s OR j.title LIKE %s)")
        term = "%" + query + "%"
        params.extend((term, term, term))
    sql = """SELECT a.id, a.student_id, a.status, a.applied_at, u.full_name, u.email,
                    s.student_number, s.cgpa, s.resume_filename, j.title,
                    j.id AS job_id, c.name AS company_name
             FROM applications a JOIN users u ON u.id=a.student_id
             JOIN students s ON s.user_id=u.id JOIN jobs j ON j.id=a.job_id
             JOIN companies c ON c.id=j.company_id"""
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY a.applied_at DESC"
    with db_cursor() as (_, cursor):
        cursor.execute(sql, params)
        rows = cursor.fetchall()
    return render_template("admin_applications.html", applications=rows, status=status, query=query)


@app.post("/admin/applications/<int:application_id>/status")
@admin_required
def update_application_status(application_id):
    status = request.form.get("status", "")
    if status not in {"Pending", "Selected", "Rejected"}:
        flash("Choose a valid application status.", "danger")
    else:
        with db_cursor() as (_, cursor):
            cursor.execute(
                "SELECT id FROM applications WHERE id=%s",
                (application_id,),
            )
            exists = cursor.fetchone()
            if exists:
                cursor.execute(
                    "UPDATE applications SET status=%s WHERE id=%s",
                    (status, application_id),
                )
        flash("Application status updated." if exists else "Application not found.",
              "success" if exists else "warning")
    return redirect(url_for("admin_applications"))


@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, message="You do not have permission to view this page."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="The page or resource could not be found."), 404


@app.errorhandler(413)
def upload_too_large(_error):
    flash("The uploaded file is too large.", "danger")
    return redirect(url_for("profile"))


@app.errorhandler(500)
def server_error(error):
    app.logger.exception("Unhandled application error: %s", error)
    return render_template("error.html", code=500, message="Something went wrong. Please try again later."), 500


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
