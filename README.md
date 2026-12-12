# Campusly — Student Placement Portal

A full-stack placement portal built with Flask, MySQL, server-rendered HTML, CSS and vanilla JavaScript. Students can maintain their academic profile and resume, discover eligible roles and track applications. Administrators can manage listings, student access and application decisions.

## Features

- Student registration, secure password hashing, login/logout and role-based dashboards.
- Student profiles with student ID, department, graduation year, CGPA, comma-separated skills and private resume uploads.
- Job discovery with search across role/company/location, employment-type filters and a CGPA eligibility filter.
- Duplicate-safe applications with Pending, Selected and Rejected tracking.
- Admin job create/edit/delete, student directory and account activation, and application search/status management.
- Admin placement statistics and an interactive application-outcome chart.
- CSRF protection on forms, server-side validation, parameterized SQL, protected resume downloads and responsive layouts.

## Requirements

- Python 3.10+
- MySQL 8.0+ (or a compatible MySQL server)
- A modern browser

## Setup (Windows PowerShell)

1. Create a MySQL database and tables:

   ```powershell
   cmd /c "mysql -u root -p < schema.sql"
   ```

   The SQL creates `student_placement_portal`, its tables and sample companies. Demo job listings are added by the seed step below.

2. Create and activate a virtual environment, then install dependencies:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. Configure the database and application secret. Copy `.env.example` to `.env` and edit the values:

   ```powershell
   Copy-Item .env.example .env
   ```

   Flask and the seed script load `.env` automatically. For a production deployment, set `SECRET_KEY` to a long random value, set `COOKIE_SECURE=1` behind HTTPS, and use a least-privilege MySQL account. Never commit `.env`.

4. Create the administrator and add four demonstration job listings:

   ```powershell
   $env:ADMIN_EMAIL = "admin@placement.local"
   $env:ADMIN_PASSWORD = "Admin@123"
   python seed.py
   ```

   The seed script creates the account if missing and safely inserts sample companies/jobs. Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` to your own values before running it; rerunning the script updates that admin password.

5. Start the application:

   ```powershell
   python -m flask --app app run --debug
   ```

   Visit `http://127.0.0.1:5000`. Create a student account from the registration page, or sign in with the admin credentials set above.

### Environment variables

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | Development-only placeholder | Flask session and CSRF signing key |
| `MYSQL_HOST` | `127.0.0.1` | MySQL server host |
| `MYSQL_PORT` | `3306` | MySQL server port |
| `MYSQL_USER` | `root` | MySQL username |
| `MYSQL_PASSWORD` | empty | MySQL password |
| `MYSQL_DATABASE` | `student_placement_portal` | Database name |
| `COOKIE_SECURE` | `0` | Set to `1` when serving over HTTPS |
| `UPLOAD_FOLDER` | `instance/uploads` | Private directory for resumes |
| `ADMIN_EMAIL` | `admin@placement.local` | Admin seed email |
| `ADMIN_PASSWORD` | `Admin@123` | Admin seed password (change it outside a local demo) |

`python-dotenv` is included for local configuration. Load `.env` into the process environment using your shell or deployment environment before starting the app.

## Project structure

```text
.
├── app.py                 # Flask routes, authentication, validation and database access
├── seed.py                # Creates the admin and idempotent demo listings
├── schema.sql             # MySQL database schema and sample companies
├── requirements.txt
├── templates/             # Jinja pages for public, student and admin views
├── static/
│   ├── css/style.css
│   └── js/app.js
└── instance/uploads/      # Private resume files (created at runtime, git-ignored)
```

## Demo walkthrough

1. Sign in as the admin and review the dashboard statistics.
2. Create, edit or delete a role from **Job listings**.
3. Register a student with a graduation year; fill in the profile and upload a PDF/DOC/DOCX resume (maximum 5 MB).
4. Browse roles, search/filter, and apply when the CGPA meets the listing requirement.
5. Sign back in as the admin, open **Applications**, and update the status. The student's dashboard and application history reflect the decision.

## Notes

- Resume files are stored outside the static web directory and can only be downloaded by their owner or an administrator.
- Deleting a job also deletes its applications. Deactivating a student prevents sign-in but preserves their placement history.
- The default admin password is for a local classroom demonstration only. Choose a unique password for any shared instance.
- For deployment, use a production WSGI server, HTTPS, a strong `SECRET_KEY`, restricted database credentials and regular database backups.
