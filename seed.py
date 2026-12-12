import os
import sys
from datetime import date, timedelta

import mysql.connector
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash


load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


def main():
    email = os.environ.get("ADMIN_EMAIL", "admin@placement.local").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "Admin@123")
    name = os.environ.get("ADMIN_NAME", "Placement Administrator").strip()
    if len(password) < 8:
        raise SystemExit("ADMIN_PASSWORD must contain at least 8 characters.")

    connection = mysql.connector.connect(
        host=os.environ.get("MYSQL_HOST", "127.0.0.1"),
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        user=os.environ.get("MYSQL_USER", "root"),
        password=os.environ.get("MYSQL_PASSWORD", ""),
        database=os.environ.get("MYSQL_DATABASE", "student_placement_portal"),
        charset="utf8mb4",
    )
    try:
        cursor = connection.cursor()
        cursor.execute(
            """INSERT INTO users (full_name, email, password_hash, role)
               VALUES (%s,%s,%s,'admin')
               ON DUPLICATE KEY UPDATE
                 full_name=VALUES(full_name),
                 password_hash=VALUES(password_hash),
                 role='admin',
                 is_active=TRUE""",
            (name, email, generate_password_hash(password)),
        )
        cursor.execute("SELECT id FROM users WHERE email=%s", (email,))
        admin_id = cursor.fetchone()[0]
        demo_jobs = [
            (
                "Northstar Technologies", "Software Engineer - Graduate",
                "Bengaluru, India", "Full-time",
                "Build reliable product features with a collaborative engineering team. Includes mentorship and a structured graduate onboarding program.",
                "Java, SQL, Data structures, Git", 7.00, date.today() + timedelta(days=45),
            ),
            (
                "Aster Labs", "Frontend Developer Intern", "Remote - India",
                "Internship",
                "Create accessible, responsive web experiences and work with designers and backend engineers on real product releases.",
                "HTML, CSS, JavaScript, React", 6.50, date.today() + timedelta(days=30),
            ),
            (
                "BluePeak Systems", "Data Analyst Associate", "Pune, India",
                "Full-time",
                "Turn business data into clear insights, maintain dashboards, and communicate findings to cross-functional stakeholders.",
                "Python, SQL, Excel, Statistics", 7.50, date.today() + timedelta(days=60),
            ),
            (
                "CloudHarbor", "Cloud Platform Intern", "Hyderabad, India",
                "Internship",
                "Help automate cloud infrastructure and improve observability under the guidance of an experienced platform team.",
                "Linux, Python, Cloud fundamentals", 6.00, date.today() + timedelta(days=25),
            ),
        ]
        for company, title, location, employment_type, description, skills, cgpa, deadline in demo_jobs:
            cursor.execute(
                "INSERT INTO companies (name) VALUES (%s) "
                "ON DUPLICATE KEY UPDATE id=LAST_INSERT_ID(id)",
                (company,),
            )
            company_id = cursor.lastrowid
            cursor.execute(
                "SELECT id FROM jobs WHERE company_id=%s AND title=%s",
                (company_id, title),
            )
            if cursor.fetchone() is None:
                cursor.execute(
                    """INSERT INTO jobs
                       (company_id, title, location, employment_type, description,
                        skills, eligibility_cgpa, deadline, posted_by)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        company_id, title, location, employment_type, description,
                        skills, cgpa, deadline, admin_id,
                    ),
                )
        connection.commit()
    finally:
        cursor.close()
        connection.close()
    print("Admin account ready.")
    print("Email: " + email)
    if password == "Admin@123":
        print("Demo password: Admin@123 (change it for any shared or deployed instance).")


if __name__ == "__main__":
    try:
        main()
    except mysql.connector.Error as error:
        print("Could not initialize the admin account: " + str(error), file=sys.stderr)
        raise SystemExit(1)
