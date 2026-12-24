<div align="center">

# 🎓 Academic Assignment & Reminder System

### Smart Academic Management Platform

*A centralized platform for assignment management, student submissions, departmental monitoring and automated deadline reminders.*

<br>

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-4479A1?style=for-the-badge&logo=mysql&logoColor=white)
![Bootstrap](https://img.shields.io/badge/Bootstrap-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white)

![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white)
![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=for-the-badge&logo=css3&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)

<br>

![Project](https://img.shields.io/badge/Project-Academic_Management-6366F1?style=flat-square)
![Database](https://img.shields.io/badge/Database-MySQL-00758F?style=flat-square)

</div>

---

## 📖 Project Overview

The **Academic Assignment & Reminder System** is a full-stack web application developed to streamline academic assignment management within educational institutions.

The platform connects administrators, Heads of Departments (HODs), staff and students through dedicated role-based dashboards. It enables staff to assign coursework, students to submit assignments, HODs to monitor departmental progress and administrators to manage college-wide academic operations.

The system also incorporates automated email reminders, deadline countdowns, PDF submissions, department management and student join requests.

---

## 🌟 Key Features

### 1. Role-Based Access Control

| Role | Responsibilities |
|---|---|
| **Admin** | Manage departments, HODs, staff and students, and monitor college-wide statistics. |
| **HOD** | Monitor departmental staff, assignments and student progress. |
| **Staff** | Create assignments, manage coursework and approve student join requests. |
| **Student** | View assignments, upload PDF submissions and receive reminders. |

Each role has dedicated permissions and dashboard functionality.

### 2. Assignment Management

- Create and assign academic coursework.
- Define assignment instructions and submission deadlines.
- Track assignment submission status.
- Monitor student completion progress.
- Display live deadline countdown timers.

### 3. Automated Email Reminders

The system is designed to deliver three automated email notifications for each assignment.

| Notification | Trigger |
|---|---|
| **Assignment Notification** | Immediately after assignment creation |
| **Midway Reminder** | Halfway through the allocated submission period |
| **Final Reminder** | 60 minutes before the deadline |

### 4. Student Dashboard

- View assigned coursework.
- Upload assignment submissions in PDF format.
- Track submission status and deadlines.
- View live countdown timers.
- Request to join staff.
- Manage profile and account details.

### 5. Staff Dashboard

- Create and manage assignments.
- Assign coursework to students.
- Associate with multiple departments.
- Approve or reject student join requests.
- Monitor submissions and student progress.

### 6. HOD Dashboard

- Access department-specific information.
- Monitor departmental staff.
- Review assignments created by staff.
- Track student assignment completion.
- Maintain department-scoped access.

### 7. Admin Dashboard

- Create and manage departments.
- Provision HOD and staff accounts.
- Activate or deactivate accounts.
- View college-wide student statistics.
- Access student management features.

### 8. Department & Section Management

- Organize students by department and section.
- Support multiple academic departments.
- Associate staff with multiple departments.
- Maintain role-specific access to academic information.

### 9. User Authentication

- Separate login options for students, staff and HODs.
- Admin authentication through existing role login pages.
- Password hashing and account management.
- Email normalization and unique account validation.
- CSRF-protected forms and session-based authentication.

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Database | MySQL |
| ORM | SQLAlchemy |
| Database Migrations | Flask-Migrate, Alembic |
| Frontend | HTML, CSS, JavaScript, Bootstrap |
| Authentication | Flask-Login, Werkzeug |
| Forms | Flask-WTF, WTForms |
| Email | Flask-Mail |
| Scheduling | APScheduler |
| Database Driver | PyMySQL |
| Configuration | python-dotenv |
| Testing | Pytest |

---

## 🗄️ Database Design

The application uses a relational MySQL database to manage academic users, departments, sections, assignments and submissions.

### Core Entities

- **Users:** Account information, roles and account status.
- **Departments:** Academic department information.
- **Sections:** Student grouping within departments.
- **Assignments:** Assignment details, deadlines and staff ownership.
- **Submissions:** Student assignment uploads and submission status.
- **Join Requests:** Student requests to join staff and approval status.

### Conceptual Relationships

```text
Departments 1 ─ N Sections
Departments 1 ─ N Students
Staff       N ─ N Departments
Staff       1 ─ N Assignments
Students    1 ─ N Submissions
Assignments 1 ─ N Submissions
```

---

## 📁 Project Structure

```text
Academic-Assignment-Reminder-System/
├── app/
│   ├── auth/
│   ├── student/
│   ├── staff/
│   ├── hod/
│   ├── admin/
│   ├── templates/
│   ├── static/
│   ├── extensions.py
│   └── __init__.py
├── migrations/
├── scripts/
├── tests/
├── instance/
├── config.py
├── run.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.13
- MySQL Server
- MySQL Workbench (optional)
- Git

### Setup

**1. Clone the repository**

```bash
git clone https://github.com/bhuvanesh9787/Academic-Assignment-Reminder-System.git
cd Academic-Assignment-Reminder-System
```

**2. Create a virtual environment**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Configure environment variables**

Copy `.env.example` to `.env` and configure your local MySQL connection, application secret key and email settings.

```powershell
Copy-Item .env.example .env
```

Never commit your real `.env` file or credentials.

**5. Create the MySQL database**

Create the database configured in your `.env` file, then apply the migrations.

```bash
python -m flask --app run db upgrade
```

**6. Create an administrator account**

```bash
python -m flask --app run create-admin
```

**7. Run the application**

```bash
python -m flask --app run run --debug
```

**8. Open the application**

```text
http://127.0.0.1:5000
```

---

## 🎨 User Interface

- Responsive role-based dashboards.
- Modern cards and interactive navigation.
- Colour-coded status indicators.
- Live assignment countdown timers.
- Interactive hover and focus effects.
- Mobile-friendly layouts.

---

## 🔒 Security & Data Protection

- Password hashing.
- Role-based authorization.
- CSRF protection.
- Environment-based configuration.
- Department-scoped access.
- Restricted file upload validation.
- Database migrations and relational integrity.

---

## 🧪 Testing

Run the automated test suite using:

```bash
python -m pytest
```

Tests cover authentication, role permissions, department isolation, student join requests and assignment submission workflows.

---

## 🔮 Future Improvements

- Mobile application for students and staff.
- Real-time push notifications.
- Advanced assignment analytics.
- Calendar integration.
- Cloud-based file storage.
- Automated deployment and production monitoring.

---

<div align="center">

## 👨‍💻 Author

### Bhuvanesh K S

**B.Tech Information Technology | Python Developer**

[![GitHub](https://img.shields.io/badge/GitHub-bhuvanesh9787-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/bhuvanesh9787)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Bhuvanesh_K_S-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/bhuvanesh-k-s-4a41ba322)

<br>

*Built with Python, Flask and MySQL.*

</div>
