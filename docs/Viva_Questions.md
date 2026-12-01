# Viva Preparation Questions & Answers — ResumeMatch

1. **What is ResumeMatch?**
   An academic full-stack web application built with Python, Django 5.2 LTS, SQLite, HTML5, CSS3, and Vanilla JavaScript that extracts technical skills from PDF resumes and recommends the top 5 matching AI/Data Science career profiles.

2. **How does Django's MVT architecture work in this project?**
   - **Model (`portal/models.py`):** Defines SQLite tables and constraints (`Skill`, `Job`, `JobSkill`, `Resume`, `ResumeSkill`, `Recommendation`).
   - **View (`portal/views.py`):** Handles HTTP requests, authentication, business logic (`resume_parser.py`, `job_matcher.py`), and passes context data.
   - **Template (`templates/portal/*.html`):** Renders dynamic HTML5 pages inheriting from `base.html`.

3. **Why did you use both Function-Based Views (FBVs) and Class-Based Views (CBVs)?**
   FBVs (`home`, `analyze`, `results`, `dashboard`) keep multi-step form/session/transaction logic explicit, while CBVs (`ExploreJobsView(ListView)`, `JobDetailView(DetailView)`) leverage Django's built-in pagination and single-object retrieval cleanly.

4. **How does template inheritance work?**
   `templates/base.html` defines the shared header, navigation bar, Django messages block, CSS/JS links, and footer, with `{% block content %}` overridden by child templates using `{% extends "base.html" %}`.

5. **Which semantic HTML5 elements are used?**
   `<header>`, `<nav>`, `<main>`, `<section>`, `<article>`, `<aside>`, `<figure>`, `<figcaption>`, and `<footer>`.

6. **How is responsive design implemented without Bootstrap or Tailwind?**
   `static/css/style.css` uses CSS Grid (`grid-3`, `grid-2`, `layout-with-aside`), Flexbox (`header-inner`, `cta-group`, `skill-list`), and `@media` queries at `900px` and `640px` breakpoints with a mobile menu toggle in `script.js`.

7. **How does the Fetch API feature work?**
   On Explore Jobs, `script.js` intercepts search/filter/sort/pagination events, calls `fetch('/api/jobs/?...')`, receives JSON from `jobs_api`, and updates the table rows, count, and pagination controls without reloading the page.

8. **Why use `JobSkill` and `ResumeSkill` instead of comma-separated skill strings?**
   Storing comma-separated values violates 1NF, causes update/insertion/deletion anomalies, and prevents indexed relational joins. Associative tables normalize the M:N relationships to BCNF.

9. **What integrity constraints are enforced in SQLite?**
   Primary keys (`id`), foreign keys with `ON DELETE CASCADE`, `UNIQUE` on `Skill.name` and `Job.title`, composite `UniqueConstraint`s on `(job, skill)`, `(resume, skill)`, and `(resume, job)`, and `CheckConstraint` (`0.0 <= match_score <= 100.0`).

10. **Why are `matched_skills` and `missing_skills` stored as `JSONField` in `Recommendation`?**
    They act as intentional point-in-time result snapshots so historical recommendations remain accurate even if an administrator later modifies a job's required skills.

11. **Explain 1NF, 2NF, 3NF, and BCNF in ResumeMatch.**
    - **1NF:** Atomic columns, no repeating skill groups in `Job` or `Resume`.
    - **2NF:** No partial dependencies on composite keys in `JobSkill` / `ResumeSkill`.
    - **3NF:** No transitive dependencies (e.g., `User` details stay in `auth_user`, not `Resume`).
    - **BCNF:** Every determinant in `Skill`, `Job`, `JobSkill`, and `ResumeSkill` is a candidate key.

12. **How does `seed_jobs` avoid duplicating data on repeated runs?**
    It uses `Job.objects.get_or_create(title=...)`, `Skill.objects.get_or_create(name=...)`, and `JobSkill.objects.get_or_create(job=..., skill=...)` inside `transaction.atomic()`, leaving unrelated admin-created jobs untouched.

13. **How are ORM N+1 queries avoided?**
    `ExploreJobsView`, `JobDetailView`, and `generate_recommendations_for_resume` use `prefetch_related('skills')`, `select_related('job')`, and `annotate(skill_count=Count('skills', distinct=True))`.

14. **How is authentication implemented?**
    Using Django's built-in `User` model, `UserCreationForm` (extended as `SignUpForm`), `AuthenticationForm`, PBKDF2 password hashing, and POST-only `logout_view`.

15. **How are roles separated between Administrator and Job Seeker?**
    Public registration assigns users to the `Job Seeker` group and forces `is_staff=False` and `is_superuser=False`. Only staff/superusers can access `/admin/`.

16. **How are private resumes protected from unauthorized access?**
    Public `MEDIA_URL` serving is disabled in `config/urls.py`. Downloads and deletions use `get_object_or_404(Resume, pk=pk, user=request.user)`, so another user receives `404`.

17. **What validations are performed on uploaded resumes?**
    Client-side JS checks `.pdf` extension, non-zero size, and `<= 5 MB`. Backend `ResumeUploadForm` verifies size `<= 5 MB`, `.pdf` extension, `%PDF-` magic header bytes, and `pypdf.PdfReader` readability.

18. **Why is the stored filename replaced with a UUID?**
    `resume_upload_path` saves files as `resumes/<uuid4>.pdf` to prevent path traversal, filename collisions, and special-character issues while preserving `original_filename` for display.

19. **How is PDF text extracted?**
    `portal/resume_parser.py` uses `pypdf.PdfReader` to read every page, concatenate text, and normalize whitespace with `re.sub(r'\s+', ' ', raw_text).strip()`.

20. **What happens if a user uploads a scanned image-only PDF?**
    OCR is intentionally not used. `extract_text_from_pdf` detects empty normalized text, marks `analysis_status='FAILED'`, and displays a clear warning without fabricating skills.

21. **How does skill extraction avoid false positives like `R` in `React` or `Java` in `JavaScript`?**
    `_build_skill_pattern` wraps each escaped skill/alias in `(?<![A-Za-z0-9_])...(?![A-Za-z0-9_])` with `re.IGNORECASE`, ensuring matches only occur at non-alphanumeric boundaries.

22. **How are skill aliases handled?**
    `SKILL_ALIASES` maps canonical names (e.g., `Machine Learning` → `ML`, `Scikit-learn` → `sklearn`, `PostgreSQL` → `Postgres`) to their canonical database `Skill` name without creating duplicates.

23. **Explain the recommendation formula.**
    `Match Score = (Matched Required Skills / Total Required Skills) × 100`, computed using Python `set` intersection (`resume_skills & job_skills`) and set difference (`job_skills - resume_skills`).

24. **How does the engine handle a job with zero required skills?**
    `if not required_set: continue` safely skips it to prevent `ZeroDivisionError`.

25. **How are ties broken when ranking recommendations?**
    Candidates with `score > 0` are sorted by `(-score, -matched_count, job.id)` and sliced to `[:5]`, guaranteeing deterministic ordering.

26. **Does a 100% match mean guaranteed employment?**
    No. As clearly noted on the Results page, the score represents technical skill keyword overlap only, not hiring probability.

27. **What is stored in Django sessions vs cookies?**
    - **Sessions (server-side):** `last_searched_keyword`, `last_selected_category`, `jobs_browse_count`, `last_analyzed_resume_id`, `session_analysis_count`.
    - **Cookies (client-side):** `theme` (`light`/`dark`) and `preferred_category`. Neither stores passwords or resume text.

28. **How is pagination implemented?**
    `ExploreJobsView` uses `paginate_by = 10` and `history` uses `Paginator(..., 5)`, preserving active search/filter query parameters across pages.

29. **How does ResumeMatch prevent CSRF, XSS, and SQL Injection?**
    - **CSRF:** `CsrfViewMiddleware` + `{% csrf_token %}` on all POST forms.
    - **XSS:** Django templates auto-escape variables; JS uses `textContent` instead of `innerHTML` for user/API data.
    - **SQLi:** Parameterized Django ORM queries (`filter`, `Q`, `annotate`).

30. **Why are some syllabus topics (PL/SQL, `GRANT`/`REVOKE`, MongoDB) documented theoretically?**
    Because SQLite is the sole required application database and does not support Oracle PL/SQL, multi-user SQL `GRANT`/`REVOKE`, or NoSQL document collections.

31. **What SQL set operations and subqueries are demonstrated in `database/`?**
    `database/set_operations.sql` demonstrates `UNION`, `UNION ALL`, `INTERSECT`, and `EXCEPT`; `database/subqueries.sql` demonstrates scalar and `IN` nested subqueries.

32. **How do you initialize and test a fresh database?**
    Run `python manage.py migrate`, `python manage.py seed_jobs`, `python manage.py check`, and `python manage.py test`.
