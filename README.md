# ResumeMatch — Resume Analyzer and Job Recommendation System

## 1. Project Overview

**ResumeMatch** is an academic full-stack web application developed for an MSc Data Science assessment combining **Database Technologies** and **Full Stack Web Development**. It allows job seekers to upload text-based PDF resumes, extract technical skills deterministically, and receive transparent top-5 career profile recommendations from 30 curated Data Science, AI, and Machine Learning roles.

## 2. Problem Statement

Students and early-career professionals in Data Science and AI often struggle to identify which technical skills align with specific industry roles and which skill gaps remain. ResumeMatch addresses this by providing an explainable, deterministic skill-overlap analyzer backed by a normalized relational database.

## 3. Objectives

- Build a clean, responsive multi-page web interface using semantic HTML5, external CSS3, and Vanilla JavaScript.
- Design and normalize a relational SQLite database (1NF through BCNF) with integrity constraints.
- Implement secure Django authentication, role-based access control, sessions, and cookies.
- Extract text from PDF resumes using `pypdf` and identify technical skills with boundary-safe regular expressions.
- Rank the top 5 matching job profiles using content-based set-overlap scoring and display matched/missing skills.

## 4. Technology Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript (Fetch API)
- **Backend:** Python 3.12, Django 5.2 LTS
- **Database:** SQLite (`db.sqlite3`) via Django ORM + SQL demonstration scripts
- **PDF Extraction:** `pypdf`
- **Skill Extraction:** Python `re` (regular expressions) + alias mapping
- **Environment:** Windows 11, VS Code

## 5. Features

- **Three-Role Authentication:** Job Seeker (`/dashboard/`), Employer (`/employer/`), and Administrator (`/admin-portal/`), with pending approval workflow for new employers
- **Job Application & ReportLab PDF:** Apply Now with backend-computed match snapshots, immutable resume copy, multi-page ReportLab PDF generation (`portal/application_pdf.py`), and private document downloads
- **Employer Recruitment Portal:** Assigned jobs, searchable/filterable applications, status transitions (`Submitted → Under Review → Shortlisted → Interview Scheduled → Selected / Rejected`), future-validated interview scheduling & rescheduling, and private notes vs candidate remarks
- **Job Seeker Application Tracking:** My Applications with unread update indicators, chronological status timeline, interview details, and withdrawal before final decision
- **Administrator Governance & Analytics:** Employer approval/rejection/deactivation, job assignment, skill & user management, recruitment conversion rates (`shortlist_rate`, `selection_rate`), and CSV exports (`jobs`, `skills`, `analytics`, `recruitment`)
- **Profile Image Management (WebTech Lab 8):** Authenticated JPG/JPEG/PNG avatar upload, live JS preview, replacement, and removal (`UserProfile` + `ImageField` + Pillow validation) displayed in the navigation bar, dashboards, and profile pages with a default SVG fallback
- Database-driven Explore Jobs catalog (30 profiles, search, category/experience filters, sorting, 10/page pagination, Fetch API live updates)
- Validated PDF resume upload (5 MB max, `.pdf` + `%PDF-` magic-byte + `pypdf` check, UUID storage)
- Authenticated resume download and safe deletion with ownership verification
- Top-5 job recommendation engine with progress bars, recommendation levels, and skill gap analysis
- Paginated Analysis History (5/page) and ORM-aggregated User Dashboard
- Session tracking and cookie-based theme (`light`/`dark`) and preferred category settings

## 6. System Architecture

ResumeMatch follows Django's **Model-View-Template (MVT)** architecture:
- **Models (`portal/models.py`):** `Skill`, `Job`, `JobSkill`, `Resume`, `ResumeSkill`, `Recommendation`
- **Services (`portal/resume_parser.py`, `portal/job_matcher.py`):** PDF text extraction, regex skill matching, and content-based scoring
- **Views (`portal/views.py`):** Function-based views and Class-based views (`ListView`, `DetailView`) + `JsonResponse` API (`jobs_api`)
- **Templates (`templates/`):** Inherited from `base.html` with auto-escaping and CSRF protection

## 7. Database Design & ER Diagram

The schema consists of 6 normalized application tables plus Django's `auth_user` and `auth_group`:
- `User` 1:N `Resume`
- `Resume` M:N `Skill` (through `ResumeSkill`)
- `Job` M:N `Skill` (through `JobSkill`)
- `Resume` 1:N `Recommendation`
- `Job` 1:N `Recommendation`

Full documentation and the Mermaid ER diagram are available in:
- [docs/ER_Diagram.md](file:///c:/Users/nithi/Projects/ResumeMatch/docs/ER_Diagram.md)
- [docs/Database_Design.md](file:///c:/Users/nithi/Projects/ResumeMatch/docs/Database_Design.md)
- [docs/Normalization.md](file:///c:/Users/nithi/Projects/ResumeMatch/docs/Normalization.md)
- [docs/Data_Dictionary.md](file:///c:/Users/nithi/Projects/ResumeMatch/docs/Data_Dictionary.md)

## 8. Recommendation Algorithm

For each active job profile with at least one required skill:

```text
Match Score = (Number of Matched Required Skills / Total Required Job Skills) × 100
```

- Uses set intersection (`resume_skills & job_skills`) and set difference (`job_skills - resume_skills`).
- Filters to positive scores (`score > 0`), ranks by `match_score` descending, `matched_count` descending, and `job.id` ascending, and stores the top 5 results atomically.
- Recommendation levels: `80–100%` Highly recommended, `60–<80%` Recommended, `40–<60%` Moderate match, `>0–<40%` Low match, `0%` No match.

## 9. Job Dataset Description

`database/jobs.json` contains **30 predefined career profiles** across 6 domains:
1. Data Science and Analytics (6 roles)
2. Artificial Intelligence and Machine Learning (6 roles)
3. Computer Vision (5 roles)
4. NLP and Generative AI (5 roles)
5. Data Engineering and MLOps (5 roles)
6. Research and Emerging AI (3 roles)

## 10. Folder Structure

```text
ResumeMatch/
├── .venv/                  # Python 3.12 virtual environment
├── config/                 # Django settings and root URLs
├── portal/                 # Main Django app (models, views, forms, parser, matcher, tests)
├── templates/              # Base and portal HTML5 templates
├── static/                 # External CSS, Vanilla JS, and SVG illustration
├── media/resumes/          # Private uploaded PDF resumes (UUID filenames)
├── database/               # jobs.json and 8 SQLite demonstration scripts
├── docs/                   # ER diagram, Normalization, Data Dictionary, Lab Mapping, Viva Q&A
├── manage.py
├── requirements.txt
└── README.md
```

## 11. Setup & Execution Instructions (Windows PowerShell)

```powershell
# 1. Create and activate Python 3.12 virtual environment
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Apply database migrations
python manage.py migrate

# 4. Import the 30 predefined job profiles
python manage.py seed_jobs

# 5. Create an administrator account (optional, for /admin/)
python manage.py createsuperuser

# 6. Run the development server
python manage.py runserver
```

## 12. Testing Instructions

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

## 13. Lab Exercise Coverage

See [docs/Lab_Mapping.md](file:///c:/Users/nithi/Projects/ResumeMatch/docs/Lab_Mapping.md) for the complete mapping of WebTech Labs 1–7 and Database Technologies SQL labs, and [docs/Viva_Questions.md](file:///c:/Users/nithi/Projects/ResumeMatch/docs/Viva_Questions.md) for viva preparation.

## 14. Production Deployment Configuration Guidance

Before deploying to any production host:
- Set `DEBUG = False` and load `SECRET_KEY` from an environment variable.
- Configure `ALLOWED_HOSTS` with the target domain/IP.
- Run `python manage.py collectstatic` with `STATIC_ROOT` configured.
- Keep `MEDIA_ROOT` outside public web-server static roots so resumes are only served via authenticated `download_resume` views.

## 15. Known Limitations & Future Enhancements

- **Known Limitations:** Scanned image-only PDFs without embedded text are not OCR-processed; SQLite does not support Oracle PL/SQL, SQL `GRANT`/`REVOKE`, or NoSQL collections (documented theoretically in `docs/Database_Design.md`).
- **Future Enhancements:** Optional multi-resume comparison view, skill category grouping on the Explore Jobs page, and CSV export of analysis history.
