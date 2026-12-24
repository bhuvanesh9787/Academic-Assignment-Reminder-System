SPEC.md --- Academic Assignment & Reminder System
1. Project overview
Upgrade the existing Academic Assignment & Reminder System. The
current project is a partially completed Flask application with
HTML/Jinja templates, Bootstrap styling, role-based dashboards,
assignment creation, countdown timers, email notifications, and
SQLAlchemy models.
The goal is to turn the existing codebase into a complete, secure,
maintainable academic assignment management web application and connect
it to a proper SQL database (prefer MySQL).
Important: This is an enhancement of the existing project, not a
request to discard it and build an unrelated application. First inspect
the repository, understand the current implementation, and preserve
working features and the existing visual direction where practical.
2. Existing implementation discovered
The uploaded project currently contains:
`app.py` --- Flask application, SQLAlchemy models, routes, email
helper, APScheduler reminders.
`templates/base.html`
`templates/login.html`
`templates/register.html`
`templates/student_dashboard.html`
`templates/staff_dashboard.html`
`templates/hod_dashboard.html`
`templates/create_assignment.html`
`static/countdown.js`
`static/dark-style.css`
`static/style.css`
`.env`
`instance/database.db` --- existing SQLite database.
Current features already started: - Student, Staff, and HOD roles. -
Registration and login. - Student dashboard showing assigned work. -
Staff dashboard listing assignments. - Staff can create and assign an
assignment to a student. - Assignment deadline countdown. - HOD
dashboard showing users and a chart. - Email notification/reminder logic
using Flask-Mail and APScheduler. - Dark/light theme toggle logic in the
base template.
3. Important problems to fix
Inspect and fix these issues as part of the upgrade:
Passwords are currently stored and checked as plain text. Use
Werkzeug password hashing (`generate_password_hash` and
`check_password_hash`).
Public registration currently allows a visitor to choose `staff` or
`hod`. Public registration must create Student accounts only.
Staff and HOD accounts must be created by an authorized HOD/admin
process or seeded securely.
Login routes are duplicated and contain references to endpoint names
such as `login_get` that may not exist. Consolidate into one correct
GET/POST login route and fix every `url_for` reference.
The assignment model stores staff/student email and staff name as
text. Replace this with proper foreign-key relationships to user
IDs.
Validate all form inputs on the server. Do not trust client-side
validation.
Check authorization on every protected route and every record-level
action. A user must never access another student's assignments by
changing a URL or request parameter.
Do not expose mail credentials, secret keys, password hashes, stack
traces, or sensitive configuration in pages or logs.
Remove the publicly accessible test-email route from production, or
protect it so only an authorized administrator can use it.
APScheduler jobs currently live only in process memory and may be
duplicated when Flask's reloader starts multiple processes. Design
reminder scheduling so jobs are not duplicated and can be recovered
after an application restart. If a persistent job store is not
practical, store reminder status/timestamps in SQL and have a safe
scheduler worker process due reminders.
Ensure assignments with past deadlines do not receive future
reminder jobs.
Add database migrations. Do not rely only on `db.create_all()` for
schema changes.
Fix inconsistent template inheritance and theme stylesheet
references. The current base template refers to a light stylesheet
that is not present in the uploaded project; either create it or use
the existing styles correctly.
Use consistent flash-message handling and consistent route names.
Avoid broad `except:` blocks. Handle expected errors explicitly and
log unexpected errors safely.
Do not commit `.env`, database credentials, or real email
credentials.
4. Technology requirements
Use the following stack unless the existing repository requires a
compatible adjustment:
Backend: Python 3, Flask.
ORM: Flask-SQLAlchemy / SQLAlchemy.
SQL database: MySQL 8+.
MySQL driver: `PyMySQL` or `mysqlclient`; prefer PyMySQL for easier
Windows setup.
Migrations: Flask-Migrate (Alembic).
Authentication: Flask sessions with Werkzeug password hashing.
Forms and validation: Flask-WTF / WTForms with CSRF protection, or
equivalent secure server-side validation.
Frontend: existing HTML, Jinja2, Bootstrap 5, CSS, and vanilla
JavaScript.
Charts: Chart.js.
Email: Flask-Mail, configured through environment variables.
Reminders: APScheduler with persistent/recoverable scheduling or a
dedicated scheduler process backed by SQL reminder records.
Testing: pytest and Flask test client.
Do not replace the existing Flask/Jinja application with React or
another frontend framework unless absolutely necessary. Keep the project
beginner-friendly and straightforward to run locally.
5. Roles and permissions
Student
Register using name, email, password, and optional student
identifier/department fields if appropriate.
Log in and log out.
View only assignments assigned to their own account.
View assignment title, description, assigned staff member, creation
date, deadline, and status.
See a live countdown for upcoming deadlines.
See overdue assignments clearly.
Mark an assignment as submitted, with submission date/time and
optional submission note.
View submission status and staff feedback if enabled.
Update permitted profile details and change password.
Staff
Log in and log out.
View assignments created by that staff member.
Create assignments for one student or multiple selected students.
Edit or delete their own assignments, subject to sensible
restrictions (for example, prevent destructive changes after
submission, or require confirmation).
Set title, description, deadline, priority, and optional
subject/course.
View submission status for each assigned student.
Review a student's submission and add feedback/status.
Filter assignments by course, deadline, and status.
Cannot access HOD-only user-management functions.
HOD
View a dashboard with total students, total staff, total
assignments, pending submissions, submitted assignments, and overdue
assignments.
View user lists and filter by role.
Create/activate/deactivate staff accounts and, if needed, other HOD
accounts.
View all assignments across the institution.
View assignment/submission analytics.
Have administrative access without being able to view plaintext
passwords (passwords must never be recoverable).
Enforce permissions in backend route logic, not only by hiding buttons
in templates.
6. Functional requirements
6.1 Authentication and account management
Secure login/logout.
Student-only public registration.
Unique, normalized email addresses (trim whitespace and compare
case-insensitively).
Password hashing and password-strength validation.
Session protection and CSRF protection.
Clear validation messages for duplicate email, invalid credentials,
and missing fields.
Optional account activation/deactivation.
A secure way for HOD to create staff accounts.
Do not reveal whether an email exists during password recovery
unless the flow is designed to avoid account enumeration.
6.2 Assignment management
Create, read, update, and delete assignments according to role
permissions.
Assign an assignment to one or multiple students.
Validate that selected recipients are active student accounts.
Deadline must be a valid future date/time when creating a new
assignment.
Store timestamps consistently (UTC in the database; display in the
configured local timezone).
Search assignments by title or description.
Filter by upcoming, overdue, submitted, and pending.
Show helpful empty states when there are no assignments.
Add pagination if lists become long.
6.3 Student submissions
Add a submission workflow to complete the project: - Student can mark an
assignment as submitted and provide a submission note. - Record
`submitted_at`. - Prevent accidental duplicate submissions or support an
explicit resubmission policy. - Staff can view submissions and provide
feedback. - Submission status options: `pending`, `submitted`,
`reviewed`, and `late` (define status transitions clearly). - For the
first version, a text submission/note is sufficient. File uploads are
optional and should only be added with file type, size, and storage
validation.
6.4 Dashboard and analytics
Student dashboard: - Total assigned. - Pending. - Submitted. -
Overdue. - Upcoming deadlines. - Assignment cards or a clean responsive
table.
Staff dashboard: - Assignments created by the logged-in staff member. -
Total assigned students. - Pending submissions. - Submitted
submissions. - Overdue assignments. - Quick action to create an
assignment.
HOD dashboard: - Total students and staff. - Total assignments. -
Submission status summary. - Charts for assignment/submission status and
user roles. - Recent activity list.
All dashboard counts must come from SQL queries, not hard-coded values.
6.5 Deadline countdown and reminders
Keep the existing JavaScript countdown feature and improve it.
Show days, hours, minutes, and seconds for future deadlines.
Show `Overdue` when the deadline has passed.
Do not rely on the browser countdown as the source of truth;
determine status on the server too.
Send an email when an assignment is created/assigned.
Send configurable reminder emails before the deadline (for example,
24 hours and 1 hour before, only when those times are still in the
future).
Avoid duplicate emails.
Store reminder type, scheduled time, sent time, status, and related
assignment/student in SQL.
If email configuration is missing, the app must continue working and
show a safe log message. Do not claim an email was sent if it was
not.
Provide a HOD/admin configuration option only if it can be
implemented securely; otherwise keep reminder intervals in
environment/config settings.
7. MySQL database design
Use SQLAlchemy models with relationships and foreign keys. Suggested
schema:
`users`
`id` --- primary key.
`name` --- required.
`email` --- required, unique, normalized.
`password_hash` --- required.
`role` --- enum/string constrained to `student`, `staff`, `hod`.
`student_identifier` --- nullable, for students if needed.
`department` --- nullable.
`is_active` --- boolean, default true.
`created_at` --- timestamp.
`updated_at` --- timestamp.
`assignments`
`id` --- primary key.
`title` --- required.
`description` --- text.
`created_by_id` --- foreign key to `users.id` (staff).
`created_at` --- timestamp.
`deadline` --- timestamp, required.
`priority` --- `low`, `medium`, or `high`.
`subject` --- optional.
`is_archived` --- boolean, default false.
`updated_at` --- timestamp.
`assignment_recipients`
Use a many-to-many association table so one assignment can be assigned
to multiple students. - `id` --- primary key, or composite primary
key. - `assignment_id` --- foreign key to `assignments.id`. -
`student_id` --- foreign key to `users.id`. - Unique constraint on
(`assignment_id`, `student_id`). - `assigned_at` --- timestamp.
`submissions`
`id` --- primary key.
`assignment_id` --- foreign key to `assignments.id`.
`student_id` --- foreign key to `users.id`.
`submission_text` --- text, nullable if only status is submitted.
`submitted_at` --- nullable timestamp.
`status` --- `pending`, `submitted`, `reviewed`, or `late`.
`feedback` --- text, nullable.
`reviewed_by_id` --- nullable foreign key to `users.id`.
`reviewed_at` --- nullable timestamp.
Unique constraint on (`assignment_id`, `student_id`) for one current
submission per student/assignment.
`reminder_logs`
`id` --- primary key.
`assignment_id` --- foreign key to `assignments.id`.
`student_id` --- foreign key to `users.id`.
`reminder_type` --- e.g. `assigned`, `24_hour`, `1_hour`.
`scheduled_at` --- timestamp.
`sent_at` --- nullable timestamp.
`status` --- `pending`, `sent`, or `failed`.
`error_message` --- sanitized, nullable.
Unique constraint to prevent duplicate reminder type for the same
assignment/student.
Database rules
Add indexes for frequently queried fields such as user email, role,
assignment deadline, creator, recipient, and submission status.
Use foreign keys and appropriate cascade behavior.
Do not store recipient emails or staff names as the only
relationship reference.
Use parameterized ORM queries; never build SQL by concatenating user
input.
Configure MySQL connection through `DATABASE_URL`, for example:
`mysql+pymysql://USERNAME:PASSWORD@localhost:3306/academic_reminder`
URL-encode special characters in database passwords.
Keep SQLite available as an optional local/test fallback if useful,
but MySQL must be the documented primary database.
Create migration scripts and a safe migration path from the existing
SQLite database. Do not delete or overwrite the existing
`instance/database.db`.
8. UI/UX requirements
Keep the current academic reminder identity and improve its
consistency.
Create a clean, modern, professional, responsive interface.
Use Bootstrap 5 components and the existing Jinja template
architecture.
Consistent navigation with role-aware links.
Consistent cards, tables, badges, buttons, spacing, and typography.
Working light/dark theme toggle; persist preference in local
storage.
Ensure both themes have readable contrast.
Add mobile-friendly layouts.
Add confirmation dialogs for destructive actions.
Add accessible labels, keyboard focus states, and useful validation
feedback.
Use clear status badges:
Pending
Submitted
Reviewed
Overdue
Do not overcomplicate the interface with unnecessary animations.
9. Suggested project structure
Refactor gradually into a maintainable structure. A suitable target is:
``` text
academic_assignment_system/
├── app/
│   ├── __init__.py
│   ├── models.py
│   ├── extensions.py
│   ├── auth/
│   │   ├── routes.py
│   │   └── forms.py
│   ├── student/
│   │   └── routes.py
│   ├── staff/
│   │   └── routes.py
│   ├── hod/
│   │   └── routes.py
│   ├── assignments/
│   │   └── routes.py
│   ├── services/
│   │   ├── email_service.py
│   │   └── reminder_service.py
│   ├── templates/
│   └── static/
├── migrations/
├── tests/
├── config.py
├── run.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```
This is a suggested structure, not a reason to rewrite everything in one
risky step. Keep the app runnable after each major refactor.
10. Environment configuration
Create `.env.example` with placeholders only:
``` env
FLASK_SECRET_KEY=replace_with_a_long_random_secret
FLASK_ENV=development
DATABASE_URL=mysql+pymysql://username:password@localhost:3306/academic_reminder

MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=True
MAIL_USERNAME=
MAIL_PASSWORD=
```
Load `.env` locally, but never commit the real `.env`.
Add `.env` and local database files to `.gitignore`.
Fail safely with a clear setup error if required production
configuration is missing.
Never print passwords, secret keys, or full connection strings.
11. Testing and acceptance criteria
The upgrade is complete only when these checks pass:
Authentication
Student can register and log in.
Password is stored as a hash, not plaintext.
Invalid login is rejected.
Public registration cannot create staff or HOD accounts.
Logout clears the session.
Inactive accounts cannot log in.
Authorization
Student cannot open staff/HOD pages.
Staff cannot open HOD-only pages.
Student A cannot view or submit Student B's assignments.
Staff cannot edit another staff member's assignments unless
explicitly authorized.
All protected actions validate role and record ownership on the
server.
Assignments and submissions
Staff can create an assignment for one or multiple students.
Student sees only their own assigned work.
Staff can see submission status for recipients of their assignments.
Student can submit a note and the system records the timestamp.
Staff can review and add feedback.
Deadline and status filters work.
Invalid or past deadlines are handled with clear messages.
Database
Application connects successfully to MySQL using `.env`.
Migrations create/update all tables.
Foreign-key relationships work.
Existing SQLite database is not deleted.
App can run against SQLite for tests if configured.
Reminders
Assignment notification works when mail is configured.
Reminder records prevent duplicate messages.
Restarting the app does not silently lose all pending reminders.
Missing email settings do not crash normal application use.
UI
All pages render without template errors.
Navigation links and form actions work.
Light/dark themes both work.
Layout is usable on mobile and desktop.
Empty states and flash messages display correctly.
Quality
No duplicate Flask route definitions.
No unresolved `url_for` endpoint names.
No plaintext passwords or hard-coded production secrets.
No unprotected admin/test routes.
Add automated tests for authentication, permissions, assignments,
and submissions.
12. Implementation order
Work in small phases. Do not attempt a large unverified rewrite.
Phase 1 --- Audit and stabilize - Inspect all files and current
database schema. - Run the current app and identify existing errors. -
Fix duplicate routes, endpoint references, template errors, and missing
stylesheet references. - Add requirements and `.env.example`. - Preserve
a backup of the existing SQLite database.
Phase 2 --- Secure authentication and roles - Hash passwords. -
Restrict public registration to students. - Implement secure staff/HOD
account creation. - Add CSRF and server-side validation. - Test
role-based access.
Phase 3 --- MySQL integration - Configure SQLAlchemy from
`DATABASE_URL`. - Add PyMySQL and Flask-Migrate. - Implement the
relational schema and relationships. - Create migrations. - Document how
to create the MySQL database and run migrations. - Provide an optional
one-time SQLite-to-MySQL migration/import script with duplicate and
data-validation checks. Never silently discard data.
Phase 4 --- Assignment and submission workflow - Add multiple
recipients. - Add student submission and staff review/feedback. - Add
filters, status badges, and ownership checks.
Phase 5 --- Dashboards and UI - Improve student, staff, and HOD
dashboards. - Add real SQL-based statistics and charts. - Fix responsive
layouts and theme switching.
Phase 6 --- Email reminders - Make email sending configurable and
fault-tolerant. - Persist reminder records. - Prevent duplicate
notifications and recover pending reminders after restart.
Phase 7 --- Testing and documentation - Add pytest tests. - Verify
all acceptance criteria. - Update README with setup, MySQL
configuration, migrations, test commands, and default-account creation
instructions. - Remove insecure demo credentials from production code.
13. Instructions to the coding agent (Antigravity)
Start by inspecting the entire existing repository and database
schema. Do not assume the current code is complete or correct.
Explain the current architecture and list the issues found before
making major changes.
Implement the phases in order, keeping the application runnable
after each phase.
Prefer minimal, understandable changes over unnecessary complexity.
Do not remove existing working features such as countdowns,
dashboards, theme toggle, or email reminders; repair and improve
them.
Do not invent credentials or commit real secrets.
Do not silently replace MySQL with SQLite. MySQL is the primary
requested database.
Do not claim a feature is complete until it has been implemented and
tested.
Run the application and automated tests after each significant
phase. Fix errors before proceeding.
At the end, provide:
Summary of changes.
Final folder structure.
MySQL database setup steps.
`.env` configuration example.
Commands to install dependencies, run migrations, start the app,
and run tests.
Any remaining limitations or manual setup steps.
Final outcome: A secure, fully working Academic Assignment &
Reminder System using Flask and MySQL, with Student, Staff, and HOD
roles, assignment management, student submissions, staff feedback,
dashboards, deadline countdowns, and reliable email reminders.

14. Interactive UI/UX upgrade (high priority)
The interface must feel like a polished, responsive web application rather than a collection of static HTML pages. Improve the existing UI without changing the required Flask/Jinja + Bootstrap 5 architecture. Use vanilla JavaScript for focused interactions; do not introduce React or another frontend framework.
14.1 Visual direction
Use a modern academic SaaS dashboard style: clean layouts, generous spacing, clear typography, consistent cards, subtle borders and restrained shadows.
Create a consistent design system with CSS variables for colors, spacing, radii, shadows, and typography.
Use a cohesive color palette with one primary accent color, neutral backgrounds, and clear semantic colors for success, warning, danger, and information.
Support polished light and dark themes with readable contrast in both modes.
Use a consistent sidebar/top navigation system with the active page clearly highlighted.
Add a compact mobile navigation pattern; the sidebar must not consume the whole screen on mobile.
Keep pages visually consistent while allowing each role dashboard to surface its most relevant actions.
Avoid excessive gradients, glass effects, animations, oversized headings, and decorative elements that reduce readability.
14.2 Shared interactive components
Implement reusable UI patterns across the application:
Collapsible sidebar with an accessible mobile drawer.
Responsive top bar with page title, breadcrumbs where useful, profile menu, and notification indicator.
Theme toggle with preference saved in local storage.
Notification/toast messages for successful actions and errors, while retaining server-side flash messages as a fallback.
Confirmation dialogs for delete, archive, deactivate, and other destructive actions.
Search boxes with clear/reset controls.
Filter chips or dropdowns for status, course, priority, and date range.
Sortable table headers where sorting is useful.
Pagination with current-page indication.
Loading indicators for actions that take time; prevent accidental double submission.
Helpful empty states with a clear next action.
Accessible form labels, inline validation messages, keyboard focus states, and sensible tab order.
Tooltips for icon-only actions; never use an unlabeled icon button.
Consistent status badges for Pending, Submitted, Reviewed, Late, and Overdue.
14.3 Student experience
The student dashboard should include:
A welcome header and a compact summary of total, pending, submitted, and overdue assignments.
Assignment cards or a responsive table with title, subject, staff member, priority, deadline, and status.
Live deadline countdowns that update without refreshing the page.
Clear overdue styling and an overdue label once the deadline passes.
Quick filters such as All, Pending, Submitted, and Overdue.
Search by assignment title or subject.
A detail view or modal showing the full description, deadline, staff information, and submission history.
A submission form with a character counter, client-side convenience validation, and server-side validation.
A clear success state after submission and a visible submitted timestamp.
A prominent upcoming-deadlines section.
A useful empty state when no assignments are available.
14.4 Staff experience
The staff dashboard should include:
Summary cards for assignments created, students assigned, pending submissions, submitted work, and overdue work.
A prominent Create Assignment action.
An interactive assignment list with search, status filters, priority filters, deadline sorting, and pagination.
A create/edit assignment form with clear field grouping and validation.
A student multi-select control with search and select-all/clear-all behavior, while validating recipients on the server.
A live preview of the assignment title, priority, and deadline where practical.
A submission-review view showing each assigned student's status and submission time.
A feedback form with clear save confirmation.
Confirmation before deleting or archiving an assignment.
Restrict all displayed records and all actions to assignments created by the logged-in staff member unless an explicit HOD permission applies.
14.5 HOD experience
The HOD dashboard should include:
KPI cards for students, staff, assignments, pending submissions, submitted submissions, and overdue assignments.
Interactive charts using Chart.js, populated from real SQL query results.
Date-range and status filters that update the displayed analytics.
Recent activity section for relevant account and assignment events.
Searchable, filterable user management tables.
Clear account activation/deactivation controls with confirmation.
Drill-down links from summary cards and chart segments to the corresponding filtered records.
Do not expose sensitive information such as password hashes or secrets in dashboard data.
14.6 Forms and interaction behavior
Use inline validation for immediate feedback, but always repeat validation on the server.
Preserve entered form values when validation fails.
Show password visibility toggle on password fields.
Disable submit buttons and show a loading state while a form is being submitted.
Prevent duplicate submissions caused by repeated clicks.
Use accessible modal dialogs for confirmations and details.
Use date/time controls appropriate to the user's locale, and show the interpreted deadline clearly before saving.
Provide clear success, warning, and error feedback after every important action.
Avoid full-page reloads for small interactions when a safe, maintainable implementation is practical. Use fetch/AJAX only where it meaningfully improves the experience; keep normal form submission as a reliable fallback.
14.7 Motion and micro-interactions
Add subtle hover and focus transitions to cards, buttons, navigation items, and table rows.
Use short, restrained transitions for sidebar collapse, modal opening, dropdowns, and theme switching.
Add skeleton/loading states only for genuinely asynchronous content.
Respect `prefers-reduced-motion`; disable nonessential animation for users who request reduced motion.
Do not animate every element or make the interface distracting.
14.8 Responsive and accessibility requirements
Support common desktop, tablet, and mobile screen sizes.
Tables must remain usable on narrow screens through responsive layouts or horizontal scrolling.
Ensure text/background contrast is readable in both themes.
All interactive elements must be keyboard accessible.
Use semantic HTML, descriptive labels, accessible dialog behavior, and visible focus indicators.
Do not rely on color alone to communicate status.
Ensure charts have text summaries or accessible labels.
Test the main workflows on mobile and desktop.
14.9 UI acceptance criteria
The interface upgrade is complete only when:
Every role has a consistent, responsive dashboard.
Sidebar navigation, mobile navigation, profile menu, and theme toggle work.
Search, filters, sorting, and pagination work on applicable lists.
Assignment countdowns update live and correctly switch to overdue.
Student submission and staff feedback interactions provide clear confirmation.
HOD charts use live database values and respond to supported filters.
Forms show useful validation and loading states.
Destructive actions require confirmation.
Empty, loading, success, and error states are designed and tested.
Light and dark themes remain readable on all major pages.
Keyboard navigation and reduced-motion preferences are respected.
No interactive control is decorative or nonfunctional; every visible button, link, dropdown, and icon action must do what its label implies.
14.10 Additional Antigravity instructions for the UI
Before redesigning, inspect the current templates, CSS, JavaScript, and screenshots if available.
Preserve the existing application identity and working functionality, but improve consistency and usability.
Build shared template partials/components for the sidebar, top bar, flash/toast messages, status badges, and reusable modals.
Keep CSS organized; avoid placing large amounts of inline CSS or JavaScript inside templates.
Keep JavaScript modular and use `data-*` attributes or stable element IDs rather than brittle selectors.
Do not use fake dashboard metrics, fake notifications, or hard-coded chart data.
Do not add controls that look interactive but have no working backend action.
Test all role-specific flows and responsive layouts before declaring the UI complete.