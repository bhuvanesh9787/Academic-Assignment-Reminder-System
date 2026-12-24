# Academic Assignment & Reminder System

A secure, role-based Flask web application for managing academic assignments, student submissions, staff feedback, HOD analytics, live deadline countdowns, and persistent email reminders—built on the existing Flask/Jinja/Bootstrap 5 foundation and ready for **MySQL 8+**.

---

## Features

- **Four-Role Access Control (`admin`, `hod`, `staff`, `student`)**
  - **Admin Portal (`/admin`)**: Highest-level authority managing college departments, sections, HOD accounts, staff accounts, multi-department/multi-section staff allocations, password resets, safe deletion/deactivation, audit logs, and institution-wide statistics.
  - **Student Registration & Joining Requests (`/register`, `/student/join-status`)**: Public registration creates pending student accounts with Register Number, Department, Section, and Year of Study. Students stay pending until an authorized staff member approves their joining request.
  - **Staff Portal (`/staff`)**: Approve/reject student joining requests only for allocated departments & sections (with concurrency protection and email notifications), create/manage assignments, review text and PDF submissions.
  - **HOD Portal (`/hod`)**: Department-scoped monitoring of department staff, students, sections, section-wise performance, staff-wise statistics, assignments, and submissions.
- **Assignment & Submission Workflows**
  - Staff can create assignments for multiple active students with subject/course, priority (`low`, `medium`, `high`), and timezone-aware deadlines (stored in UTC).
  - Students can view only their assigned work, track live `Xd Xh Xm Xs` / `Overdue` countdowns, submit or update notes before review, and read staff feedback.
  - Staff can review submissions (`pending`, `submitted`, `reviewed`, `late`), add feedback, edit assignments safely, archive/restore, or delete unsubmitted assignments.
- **Interactive UI/UX & Dashboards**
  - Responsive academic SaaS layout with collapsible sidebar, mobile drawer, top bar alert indicator, profile menu, and persistent light/dark theme toggle.
  - Real SQL-backed KPI cards, search with clear button, status/priority/subject/date-range filters, sortable tables, pagination, confirmation dialogs, and Chart.js analytics with drill-down links.
- **Fault-Tolerant Persistent Reminders**
  - Reminder deliveries (`assigned`, `24_hour`, `1_hour`, configurable via `REMINDER_INTERVALS_HOURS`) are tracked in `reminder_logs` to prevent duplicates and recover pending reminders across restarts.
  - Missing mail credentials never crash normal app operation.

---

## Project Structure

```text
├── app/
│   ├── __init__.py          # App factory, blueprints, error handlers, CLI commands
│   ├── extensions.py        # SQLAlchemy, Migrate, Mail, CSRFProtect
│   ├── models.py            # User, Assignment, AssignmentRecipient, Submission, ReminderLog
│   ├── auth/                # Login, student registration, logout, profile & RBAC decorators
│   ├── student/             # Student dashboard, detail, submission routes & forms
│   ├── staff/               # Staff dashboard, assignment CRUD, submission review
│   ├── hod/                 # HOD analytics, user provisioning, institution assignment view
│   ├── services/            # Email delivery, persistent reminder scheduler, status helpers
│   └── utils/               # UTC/local timezone conversion & formatting helpers
├── migrations/              # Flask-Migrate / Alembic schema migrations
├── scripts/
│   └── migrate_sqlite_to_mysql.py  # Safe read-only SQLite -> MySQL data importer
├── static/                  # app.css, light-style.css, dark-style.css, app.js, countdown.js
├── templates/               # Jinja2 templates & shared partials/
├── tests/                   # Pytest suite (auth, RBAC, workflows, reminders, migration)
├── config.py                # Environment configuration
├── run.py                   # Primary Flask entry point
├── app.py                   # Compatibility entry point
├── requirements.txt
└── .env.example
```

---

## Quick Start (Local Development)

### 1. Create and Activate Virtual Environment

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment (`.env`)

Copy `.env.example` to `.env` and fill in your local values (never commit `.env`):

```env
FLASK_SECRET_KEY=replace_with_a_long_random_secret
FLASK_ENV=development
DATABASE_URL=mysql+pymysql://academic_app:YOUR_PASSWORD@localhost:3306/academic_reminder

MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=True
MAIL_USERNAME=
MAIL_PASSWORD=
APP_TIMEZONE=Asia/Kolkata
REMINDER_INTERVALS_HOURS=24,1
```

> **Note:** If your MySQL password contains special characters (`@`, `#`, `:`, `/`, `%`, etc.), URL-encode them in `DATABASE_URL` (e.g., via `urllib.parse.quote_plus`). If `DATABASE_URL` is omitted during local development, the app falls back to `instance/app_dev.db` without touching your original `instance/database.db`.

---

## MySQL 8 Setup & Data Migration

1. **Create the MySQL database and user** in MySQL Workbench or MySQL CLI:

   ```sql
   CREATE DATABASE IF NOT EXISTS academic_reminder
     CHARACTER SET utf8mb4
     COLLATE utf8mb4_unicode_ci;

   CREATE USER IF NOT EXISTS 'academic_app'@'localhost' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';
   GRANT ALL PRIVILEGES ON academic_reminder.* TO 'academic_app'@'localhost';
   FLUSH PRIVILEGES;
   ```

2. **Apply Alembic migrations to MySQL:**

   ```powershell
   .venv\Scripts\flask.exe --app run db upgrade
   ```

3. **Optional: Import existing records from legacy `instance/database.db` (non-destructive):**

   ```powershell
   # Validate first without committing
   .venv\Scripts\python.exe scripts\migrate_sqlite_to_mysql.py --dry-run

   # Perform the one-time import (hashes legacy plaintext passwords automatically)
   .venv\Scripts\python.exe scripts\migrate_sqlite_to_mysql.py
   ```

4. **Create an initial Admin account (and optional sample departments/sections):**

   ```powershell
   .venv\Scripts\python.exe -m flask --app run create-admin
   .venv\Scripts\python.exe -m flask --app run seed-academics
   ```

---

## Running the App & Tests

- **Start the web server:**
  ```powershell
  .venv\Scripts\python.exe run.py
  ```
- **Run due reminders manually (optional CLI worker):**
  ```powershell
  .venv\Scripts\flask.exe --app run process-reminders
  ```
- **Run automated tests (uses isolated in-memory SQLite):**
  ```powershell
  .venv\Scripts\python.exe -m pytest -v
  ```
