CREATE DATABASE IF NOT EXISTS student_placement_portal
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE student_placement_portal;

CREATE TABLE IF NOT EXISTS users (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(120) NOT NULL,
  email VARCHAR(190) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('student', 'admin') NOT NULL DEFAULT 'student',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS students (
  user_id INT UNSIGNED NOT NULL PRIMARY KEY,
  student_number VARCHAR(50) NOT NULL UNIQUE,
  department VARCHAR(120) NOT NULL,
  graduation_year SMALLINT UNSIGNED NOT NULL,
  cgpa DECIMAL(4,2) NULL,
  skills VARCHAR(1000) NOT NULL DEFAULT '',
  resume_filename VARCHAR(255) NULL,
  CONSTRAINT fk_students_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS companies (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL UNIQUE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS jobs (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  company_id INT UNSIGNED NOT NULL,
  title VARCHAR(120) NOT NULL,
  location VARCHAR(120) NOT NULL,
  employment_type ENUM('Full-time', 'Internship', 'Contract') NOT NULL DEFAULT 'Full-time',
  description TEXT NOT NULL,
  skills VARCHAR(500) NOT NULL DEFAULT '',
  eligibility_cgpa DECIMAL(4,2) NOT NULL DEFAULT 0.00,
  deadline DATE NOT NULL,
  posted_by INT UNSIGNED NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_jobs_deadline (deadline),
  INDEX idx_jobs_title (title),
  CONSTRAINT fk_jobs_company FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE RESTRICT,
  CONSTRAINT fk_jobs_admin FOREIGN KEY (posted_by) REFERENCES users(id) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS applications (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  student_id INT UNSIGNED NOT NULL,
  job_id INT UNSIGNED NOT NULL,
  status ENUM('Pending', 'Selected', 'Rejected') NOT NULL DEFAULT 'Pending',
  applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_student_job (student_id, job_id),
  INDEX idx_applications_status (status),
  CONSTRAINT fk_applications_student FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_applications_job FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
) ENGINE=InnoDB;

INSERT IGNORE INTO companies (name) VALUES
  ('Northstar Technologies'),
  ('Aster Labs'),
  ('BluePeak Systems'),
  ('CloudHarbor');

