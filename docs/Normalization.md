# Normalization Analysis — ResumeMatch

## 1. Anomalies in an Unnormalized Design

If job profiles, required skills, resumes, and recommendations were stored in a single flat table:
- **Insertion Anomaly:** Cannot add a new technical skill (e.g., `MLflow`) until a job or resume references it.
- **Update Anomaly:** Renaming a skill (e.g., `Scikit-learn`) would require updating every row where that skill text appears; partial updates cause inconsistency.
- **Deletion Anomaly:** Deleting the only job profile that mentions a skill would erase all record of that skill from the system.

## 2. Step-by-Step Normalization

### Unnormalized Form (UNF)
A single unnormalized relation containing repeating groups:
`JobResumeFlat(job_id, title, category, skills_list, resume_id, user_id, extracted_skills_list, match_score)`
- `skills_list` and `extracted_skills_list` are multi-valued attributes (comma-separated strings).

### First Normal Form (1NF)
- Eliminate repeating groups and ensure atomic values per column.
- Split multi-valued skill lists into separate rows or associative tables, and define primary keys.
- Note on `Recommendation`: `matched_skills` and `missing_skills` are intentionally stored as JSON snapshot arrays for historical auditability of past analyses, while all operational skill relationships (`JobSkill`, `ResumeSkill`) strictly satisfy 1NF atomicity.

### Second Normal Form (2NF)
- Every non-key attribute must be **fully functionally dependent** on the entire primary key (no partial dependencies on a composite key).
- In `JobSkill(id, job_id, skill_id)` and `ResumeSkill(id, resume_id, skill_id)`, the composite candidate key `(job_id, skill_id)` has no non-key attributes that depend on only `job_id` or only `skill_id`.
- `Job` attributes (`title`, `category`, `description`, `experience_level`) depend solely on `Job.id`.
- `Skill.name` depends solely on `Skill.id`.

### Third Normal Form (3NF)
- No **transitive dependencies** between non-key attributes (`A -> B -> C` where `A` is PK and `B, C` are non-key).
- In `Resume(id, user_id, file, original_filename, extracted_text, analysis_status, uploaded_at)`: user details (`username`, `email`) remain in `auth_user`, not duplicated in `Resume`.
- In `Recommendation(id, resume_id, job_id, match_score, matched_skills, missing_skills, created_at)`: job title/category remain in `Job` and are not duplicated in `Recommendation`.

### Boyce-Codd Normal Form (BCNF)
- Every determinant is a candidate key.
- In `Skill`: `id -> name` and `name -> id` (both `id` and `name` are candidate keys via `UNIQUE`).
- In `Job`: `id -> title, category, description, experience_level, is_active, created_at, updated_at` and `title -> id, ...` (both `id` and `title` are candidate keys).
- In `JobSkill` and `ResumeSkill`: every determinant (`id` or the composite `(job_id, skill_id)` / `(resume_id, skill_id)`) is a candidate key.

## 3. Functional Dependencies Summary

- `Skill.id -> Skill.name`, `Skill.name -> Skill.id`
- `Job.id -> {title, category, description, experience_level, is_active, created_at, updated_at}`
- `Job.title -> Job.id`
- `Resume.id -> {user_id, file, original_filename, extracted_text, analysis_status, uploaded_at}`
- `(Recommendation.resume_id, Recommendation.job_id) -> {match_score, matched_skills, missing_skills, created_at}`
